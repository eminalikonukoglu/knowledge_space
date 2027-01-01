# -*- coding: utf-8 -*-
"""kova_panel (hafif arayüz) testleri: durum toplama, yükleme güvenliği, HTTP uçları."""
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.request
import zipfile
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

    def test_kitaplik_tum_eserler(self):
        """Kitaplık, manifest'te olmayan (paylaşılamaz) eserleri de kimlik bilgisiyle listeler."""
        mf = self.sp / "manifest.json"
        m = json.loads(mf.read_text(encoding="utf-8"))
        m["books"] = m["books"][:1]
        m["local_counts"] = {"books": 2, "chunks": 77}
        mf.write_text(json.dumps(m), encoding="utf-8")
        (self.sp / "kimlikler.json").write_text(json.dumps({"eserler": {
            "kitap-a": {"baslik": "Kitap A", "yazar": "Yazar", "yil": 1999, "kullanim": "acik"}, "kitap-b": None}}),
            encoding="utf-8")
        d = kp.durum_topla(self.sp)
        self.assertEqual(len(d["ciktilar"]["kitaplar"]), 1)
        a, b = d["kitaplik"]["eserler"]
        self.assertEqual((a["slug"], a["baslik"], a["kullanim"]), ("kitap-a", "Kitap A", "acik"))
        self.assertEqual((b["slug"], b["baslik"]), ("kitap-b", None))
        self.assertEqual(d["kitaplik"]["sayilar"]["chunks"], 77)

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
        for anahtar in ("psutil", "cpu_yuzde", "ram", "sanal", "disk", "gpu", "surecler"):
            self.assertIn(anahtar, r)
        self.assertIsInstance(r["surecler"], list)
        # RAM/sanal bellek kullanım oranı alanları (arayüz yüzdeyi bunlardan okur)
        if r["ram"]:
            for k in ("kullanilan_gb", "toplam_gb", "yuzde"):
                self.assertIn(k, r["ram"])
        if r["sanal"]:
            for k in ("kullanilan_gb", "toplam_gb", "yuzde"):
                self.assertIn(k, r["sanal"])
        if r["gpu"] and r["gpu"].get("var"):
            self.assertIn("vram_yuzde", r["gpu"])
        self.assertIn("gecmis", d)


class GecmisTestleri(unittest.TestCase):
    """Kaynak geçmişi: kaynak_gecmisi.jsonl kaydı + özet (son 60 dk) + süreç CPU % farkı."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.sp = _sentetik_space(Path(self._tmp.name))
        kp._CACHE.clear()

    def tearDown(self):
        self._tmp.cleanup()

    def test_ozet_matematigi(self):
        kayitlar = [
            {"t": 100.0, "zaman": "2026-12-25 10:00:00", "cpu_yuzde": 10.0,
             "ram": {"kullanilan_gb": 6.4, "toplam_gb": 16.0, "yuzde": 40.0},
             "sanal": {"kullanilan_gb": 2.0, "toplam_gb": 10.0, "yuzde": 20.0},
             "gpu": {"kullanim_yuzde": 5.0, "vram_mb": 1000.0, "vram_toplam_mb": 12000.0, "vram_yuzde": 8.3},
             "surecler": [{"pid": 1, "script": "a.py", "ram_mb": 1024.0, "cpu_sn": 10.0}]},
            {"t": 120.0, "zaman": "2026-12-25 10:00:20", "cpu_yuzde": 50.0,
             "ram": {"kullanilan_gb": 8.0, "toplam_gb": 16.0, "yuzde": 50.0},
             "sanal": {"kullanilan_gb": 2.5, "toplam_gb": 10.0, "yuzde": 25.0},
             "gpu": None,
             "surecler": [{"pid": 1, "script": "a.py", "ram_mb": 2048.0, "cpu_sn": 22.0},
                          {"pid": 2, "script": "b.py", "ram_mb": 1024.0, "cpu_sn": 5.0}]},
            {"t": 140.0, "zaman": "2026-12-25 10:00:40", "cpu_yuzde": 30.0,
             "ram": {"kullanilan_gb": 9.6, "toplam_gb": 16.0, "yuzde": 60.0},
             "sanal": {"kullanilan_gb": 3.0, "toplam_gb": 10.0, "yuzde": 30.0},
             "gpu": {"kullanim_yuzde": 15.0, "vram_mb": 2000.0, "vram_toplam_mb": 12000.0, "vram_yuzde": 16.7},
             "surecler": [{"pid": 1, "script": "a.py", "ram_mb": 3072.0, "cpu_sn": 30.0},
                          {"pid": 2, "script": "b.py", "ram_mb": 1536.0, "cpu_sn": 6.0}]},
        ]
        yol = kp.gecmis_yolu(self.sp)
        yol.parent.mkdir(parents=True, exist_ok=True)
        yol.write_text("\n".join(json.dumps(k, ensure_ascii=False) for k in kayitlar) + "\n", encoding="utf-8")
        g = kp.gecmis_ozet(self.sp, 60)
        self.assertTrue(g["var"])
        self.assertEqual(g["toplam_kayit"], 3)
        self.assertEqual(g["ornek_sayisi"], 3)
        self.assertEqual(g["ilk"], "10:00:00")
        self.assertEqual(g["son"], "10:00:40")
        self.assertEqual(g["cpu"], {"ort": 30.0, "max": 50.0})
        self.assertEqual(g["ram"]["ort_yuzde"], 50.0)
        self.assertEqual(g["ram"]["max_yuzde"], 60.0)
        self.assertEqual(g["ram"]["ort_gb"], 8.0)
        self.assertEqual(g["ram"]["max_gb"], 9.6)
        self.assertEqual(g["sanal"]["ort_yuzde"], 25.0)
        self.assertEqual(g["sanal"]["max_yuzde"], 30.0)
        self.assertEqual(g["sanal"]["ort_gb"], 2.5)
        self.assertEqual(g["gpu"]["ort"], 10.0)
        self.assertEqual(g["gpu"]["max"], 15.0)
        s = {x["script"]: x for x in g["surecler"]}
        self.assertEqual(set(s), {"a.py", "b.py"})
        a = s["a.py"]
        self.assertEqual(a["ornek"], 3)
        self.assertEqual(a["ram_ort_gb"], 2.0)
        self.assertEqual(a["ram_max_gb"], 3.0)
        self.assertEqual(a["cpu_ort"], 50.0)   # (60 + 40) / 2
        self.assertEqual(a["cpu_max"], 60.0)
        self.assertEqual(a["cpu_sn"], 20.0)
        self.assertEqual(a["ram_gb_dk"], 1.3)  # 2.0 GB * 40 sn / 60
        b = s["b.py"]
        self.assertEqual(b["ornek"], 2)
        self.assertEqual(b["ram_ort_gb"], 1.25)
        self.assertEqual(b["ram_max_gb"], 1.5)
        self.assertEqual(b["cpu_ort"], 5.0)
        self.assertEqual(b["cpu_sn"], 1.0)
        # pencere filtresi: son 30 sn → yalnız t=120,140
        g2 = kp.gecmis_ozet(self.sp, 0.5)
        self.assertEqual(g2["ornek_sayisi"], 2)
        self.assertEqual(g2["cpu"], {"ort": 40.0, "max": 50.0})
        # dosya yokken boş özet (hata yok)
        kp._GECMIS_CACHE.clear()
        bos_sp = self.sp.parent / "yok-boyle-petek"
        self.assertFalse(kp.gecmis_ozet(bos_sp)["var"])

    def test_ornek_al_kaydeder(self):
        kp._GECMIS_CACHE.clear()
        k = kp.gecmis_ornek_al(self.sp)
        for anahtar in ("t", "zaman", "cpu_yuzde", "ram", "sanal", "gpu", "surecler"):
            self.assertIn(anahtar, k)
        kp.gecmis_ornek_al(self.sp)
        yol = kp.gecmis_yolu(self.sp)
        satirlar = [x for x in yol.read_text(encoding="utf-8").splitlines() if x.strip()]
        self.assertEqual(len(satirlar), 2)
        r = json.loads(satirlar[0])
        self.assertIn("t", r)
        g = kp.gecmis_ozet(self.sp, 60)
        self.assertTrue(g["var"])
        self.assertEqual(g["ornek_sayisi"], 2)

    def test_surec_cpu_yuzde_farki(self):
        kp._SUrec_CPU.clear()
        l1 = [{"pid": 101, "script": "x.py", "ram_mb": 50.0, "cpu_sn": 5.0}]
        kp._surec_cpu_yuzde(l1, 1000.0)
        self.assertIsNone(l1[0]["cpu_yuzde"])
        l2 = [{"pid": 101, "script": "x.py", "ram_mb": 50.0, "cpu_sn": 6.0}]
        kp._surec_cpu_yuzde(l2, 1002.0)
        self.assertEqual(l2[0]["cpu_yuzde"], 50.0)   # 1 sn CPU / 2 sn = %50
        # süreç kaybolunca _SUrec_CPU temizlenir
        kp._surec_cpu_yuzde([], 1004.0)
        self.assertEqual(kp._SUrec_CPU, {})
        kp._SUrec_CPU.clear()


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
        # Sentetik peteğin inbox'ı dolu: sunucunun otonom işleyicisi test sırasında gerçek grind başlatmasın.
        self._otonom_kapali = mock.patch.dict(os.environ, {kp.OTONOM_ENV: "0"})
        self._otonom_kapali.start()
        self.srv = kp.sunucu_kur(self.sp, "127.0.0.1", 0)
        self.anahtar = self.srv.anahtar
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
            self._otonom_kapali.stop()
            self._tmp.cleanup()

    def _url(self, yol):
        return f"http://127.0.0.1:{self.port}{yol}"

    def _istek(self, yol, veri=None, basliklar=None, anahtar=True, yontem=None):
        """(durum, govde baytlari) — HTTPError de yakalanir."""
        h = {}
        if anahtar:
            h[kp.ANAHTAR_BASLIK] = self.anahtar
        if basliklar:
            h.update(basliklar)
        req = urllib.request.Request(self._url(yol), data=veri, headers=h, method=yontem)
        try:
            with urllib.request.urlopen(req, timeout=15) as r:
                return r.status, r.read()
        except urllib.error.HTTPError as e:
            return e.code, e.read()

    def _ham(self, istek: bytes, bekle=8192) -> bytes:
        """Ham TCP: verilen baytları gönderir, yanıtı okur (tek istek)."""
        import socket
        s = socket.create_connection(("127.0.0.1", self.port), timeout=15)
        try:
            s.sendall(istek)
            parcalar = []
            while True:
                try:
                    p = s.recv(bekle)
                except socket.timeout:
                    break
                if not p:
                    break
                parcalar.append(p)
            return b"".join(parcalar)
        finally:
            s.close()

    def _inbox_adlar(self):
        return sorted(p.name for p in (self.sp / "inbox").iterdir())

    def test_sayfa_ve_saglik(self):
        kod, html_b = self._istek("/", anahtar=False)
        html = html_b.decode("utf-8")
        self.assertEqual(kod, 200)
        self.assertIn("<title>UZAY</title>", html)
        self.assertIn("Kuyruğa ekle", html)
        self.assertIn("/api/durum", html)
        self.assertIn("Çıktılar", html)
        # oturum anahtarı HTML'e gömülü (meta + JS) ve API yanıtı anahtarla geliyor
        self.assertIn('<meta name="kovan-anahtar" content="%s">' % self.anahtar, html)
        self.assertIn(self.anahtar, html)
        self.assertEqual(kod, 200)
        kod, govde = self._istek("/api/saglik")
        self.assertEqual(kod, 200)
        self.assertEqual(json.loads(govde)["ok"], True)

    def test_durum_json(self):
        kod, govde = self._istek("/api/durum")
        self.assertEqual(kod, 200)
        d = json.loads(govde.decode("utf-8"))
        self.assertEqual(d["space"]["ad"], "aero-test")
        self.assertEqual(d["kuyruk"]["inbox_bekleyen"], 3)
        self.assertEqual(d["ciktilar"]["counts"]["entities"], 10)

    def test_yukle_post(self):
        veri = b"merhaba kovan panel"
        kod, govde = self._istek("/api/yukle?ad=panel-testi.txt", veri, yontem="POST")
        self.assertEqual(kod, 200)
        y = json.loads(govde.decode("utf-8"))
        self.assertTrue(y["ok"])
        self.assertEqual(y["dosya"], "panel-testi.txt")
        self.assertEqual((self.sp / "inbox" / "panel-testi.txt").read_bytes(), veri)

    def test_bilinmeyen_yol_404(self):
        kod, _ = self._istek("/olmayan", anahtar=False)
        self.assertEqual(kod, 404)
        kod, _ = self._istek("/api/olmayan", yontem="POST", veri=b"x")
        self.assertEqual(kod, 404)

    def _json_post(self, yol, veri):
        return self._istek(yol, json.dumps(veri).encode("utf-8"), {"Content-Type": "application/json"},
                           yontem="POST")

    def test_durum_otonom_isleyici_kapaliyken_none(self):
        kod, govde = self._istek("/api/durum")
        self.assertEqual(kod, 200)
        d = json.loads(govde.decode("utf-8"))
        self.assertIn("otonom_isleyici", d)
        self.assertIsNone(d["otonom_isleyici"])

    def test_toplama_baslat_anahtar_kelimeleri_iletir(self):
        cagri = {}

        class SahteToplama:
            def baslat(self, konu, konular, anahtar_kelimeler=None, hedef=None):
                cagri.update(konu=konu, konular=konular, anahtar_kelimeler=anahtar_kelimeler)
                return {"sirada": False}

            def durum(self):
                return {"aktif": {"id": "is1", "durum": "suruyor"}, "bulunanlar": []}

        self.srv.toplama = SahteToplama()
        kelimeler = ["microplastics", "marine pollution", "sediment"]
        konular = [{"ad": "Mikroplastik", "sorgu": "microplastics review"}]
        kod, govde = self._json_post("/api/toplama", {"islem": "baslat", "konu": "Mikroplastikler",
                                                      "konular": konular, "anahtar_kelimeler": kelimeler})
        self.assertEqual(kod, 200, govde[:300])
        y = json.loads(govde.decode("utf-8"))
        self.assertTrue(y["ok"])
        self.assertEqual(cagri, {"konu": "Mikroplastikler", "konular": konular, "anahtar_kelimeler": kelimeler})
        self.assertEqual(y["toplama"]["aktif"]["id"], "is1")

    def test_toplama_baslat_hedef_ve_bozuk_kelime(self):
        cagri = []

        class SahteToplama:
            def baslat(self, konu, konular, anahtar_kelimeler=None, hedef=None):
                cagri.append((konu, anahtar_kelimeler, hedef))
                return {"sirada": True}

            def durum(self):
                return {}

        self.srv.toplama = SahteToplama()
        konular = [{"ad": "a", "sorgu": "b"}]
        for ek in ({}, {"anahtar_kelimeler": "liste değil"}, {"hedef": "aero", "anahtar_kelimeler": ["x"]}):
            kod, govde = self._json_post("/api/toplama", {"islem": "baslat", "konu": "k", "konular": konular, **ek})
            self.assertEqual(kod, 200, govde[:300])
        # hedef verilmezse araştırma kendi korpusunu açar
        self.assertEqual(cagri, [("k", None, "yeni"), ("k", None, "yeni"), ("k", ["x"], "aero")])


class KaynakToplamaHttpTestleri(unittest.TestCase):
    """S-4 /api/kaynak_toplama: GET kaynaklar|durum, POST ara|topla, güvenlik (Origin 403, bilinmeyen işlem 400)."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.sp = _sentetik_space(Path(self._tmp.name))
        self.kd = Path(self._tmp.name) / "kaynak_toplama"      # KOVAN_KAYNAK_DIR: canlı D:\\kovan'a dokunma
        kp._CACHE.clear()
        self._ortam = mock.patch.dict(os.environ, {kp.OTONOM_ENV: "0", "KOVAN_KAYNAK_DIR": str(self.kd)})
        self._ortam.start()
        self.srv = kp.sunucu_kur(self.sp, "127.0.0.1", 0)
        self.anahtar = self.srv.anahtar
        self.port = self.srv.server_address[1]
        self.thread = threading.Thread(target=self.srv.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        self.thread.start()
        time.sleep(0.1)

    def tearDown(self):
        try:
            th = getattr(self.srv, "kaynak_toplama_thread", None)
            if th is not None:
                th.join(timeout=15)
            self.srv.shutdown()
            self.srv.server_close()
        finally:
            self.thread.join(timeout=2)
            self._ortam.stop()
            self._tmp.cleanup()

    def _istek(self, yol, veri=None, basliklar=None, yontem=None):
        h = {kp.ANAHTAR_BASLIK: self.anahtar}
        if basliklar:
            h.update(basliklar)
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}{yol}", data=veri, headers=h, method=yontem)
        try:
            with urllib.request.urlopen(req, timeout=15) as r:
                return r.status, r.read()
        except urllib.error.HTTPError as e:
            return e.code, e.read()

    def _json_post(self, yol, veri, basliklar=None):
        h = {"Content-Type": "application/json"}
        if basliklar:
            h.update(basliklar)
        return self._istek(yol, json.dumps(veri).encode("utf-8"), h, yontem="POST")

    def _durum(self):
        kod, govde = self._istek("/api/kaynak_toplama?islem=durum")
        self.assertEqual(kod, 200, govde[:300])
        return json.loads(govde.decode("utf-8"))

    def test_kaynaklar_200(self):
        kod, govde = self._istek("/api/kaynak_toplama?islem=kaynaklar")
        self.assertEqual(kod, 200, govde[:300])
        y = json.loads(govde.decode("utf-8"))
        self.assertTrue(y["ok"])
        self.assertEqual(y["islem"], "kaynaklar")
        adlar = [k.get("anahtar") for k in y["kaynaklar"]]
        self.assertGreaterEqual(len(adlar), 16)          # CLI motoru 21 adaptör (panel 18+; anahtarlılar eklenir)
        self.assertIn("crossref", adlar)
        self.assertIn("oapen_doab", adlar)
        self.assertEqual(y["sayi"], len(adlar))
        self.assertIn("ayarlar", y)

    def test_yabanci_origin_403(self):
        kod, _ = self._istek("/api/kaynak_toplama?islem=kaynaklar", basliklar={"Origin": "http://evil.example"})
        self.assertEqual(kod, 403)
        kod, _ = self._json_post("/api/kaynak_toplama", {"islem": "ara", "sorgu": "x"},
                                 basliklar={"Origin": "http://evil.example"})
        self.assertEqual(kod, 403)
        kod, _ = self._json_post("/api/kaynak_toplama", {"islem": "topla", "sorgu": "x"},
                                 basliklar={"Origin": "http://evil.example"})
        self.assertEqual(kod, 403)
        # aynı origin → 200
        ayni = f"http://127.0.0.1:{self.port}"
        kod, _ = self._istek("/api/kaynak_toplama?islem=kaynaklar", basliklar={"Origin": ayni})
        self.assertEqual(kod, 200)

    def test_bilinmeyen_islem_400(self):
        for yol in ("/api/kaynak_toplama?islem=xyz", "/api/kaynak_toplama"):
            kod, govde = self._istek(yol)
            self.assertEqual(kod, 400, yol)
            self.assertFalse(json.loads(govde)["ok"])
        for veri in ({"islem": "xyz"}, {"islem": "ara"}, {"islem": "ara", "sorgu": "   "},
                     {"islem": "ara", "sorgu": "x", "limit": "abc"},
                     {"islem": "ara", "sorgu": "x", "kaynaklar": 5},
                     {"islem": "topla", "sorgu": "x", "indirme_limiti": "cok"}):
            kod, govde = self._json_post("/api/kaynak_toplama", veri)
            self.assertEqual(kod, 400, veri)
            self.assertFalse(json.loads(govde)["ok"], veri)
        # yanlış Content-Type → 415
        kod, _ = self._istek("/api/kaynak_toplama", b'{"islem":"ara","sorgu":"x"}', yontem="POST")
        self.assertEqual(kod, 415)

    def test_durum_bos(self):
        y = self._durum()
        self.assertEqual((y["ok"], y["calisiyor"], y["sonuc"], y["is"], y["isler"]), (True, False, None, None, []))
        self.assertEqual(y["kaynak_dir"], str(self.kd))

    def test_ara_senkron_ozet(self):
        import kaynak_toplama.akis as akis
        from kaynak_toplama.kayit import Kayit
        cagri = {}

        def sahte_ara(sorgu, **kw):
            cagri.update(kw, sorgu=sorgu)
            k = Kayit(baslik="Deneme Makalesi", yil=2024, kaynaklar=["crossref"])
            return {"tamam": True, "sorgu": sorgu,
                    "kaynaklar": [{"anahtar": "crossref", "ad": "Crossref", "tamam": True, "toplam": 1,
                                   "kayitlar": [k], "hata": None}],
                    "kayitlar": [k], "ham_kayit": 1, "tekil_kayit": 1, "zenginlestirilen": 0, "uyarilar": [],
                    "sure_ms": 12}

        with mock.patch.object(akis, "ara", side_effect=sahte_ara):
            kod, govde = self._json_post("/api/kaynak_toplama",
                                         {"islem": "ara", "sorgu": "deneme", "kaynaklar": ["crossref"], "limit": 5})
        self.assertEqual(kod, 200, govde[:300])
        y = json.loads(govde.decode("utf-8"))
        self.assertTrue(y["ok"])
        self.assertEqual((cagri["sorgu"], cagri["kaynaklar"], cagri["limit"]), ("deneme", ["crossref"], 5))
        self.assertEqual(y["kayitlar"][0]["baslik"], "Deneme Makalesi")      # Kayit → to_dict
        self.assertEqual((y["kayit_sayisi"], y["gosterilen"]), (1, 1))
        self.assertEqual(y["sayaclar"]["ham"], 1)
        self.assertEqual(y["sayaclar"]["basarili_kaynak"], 1)
        self.assertEqual(y["kaynaklar"][0]["kayit_sayisi"], 1)
        self.assertNotIn("kayitlar", y["kaynaklar"][0])
        # bilinmeyen kaynak → akis.ara ValueError → 400
        with mock.patch.object(akis, "ara", side_effect=ValueError("Bilinmeyen kaynak: xyz")):
            kod, _ = self._json_post("/api/kaynak_toplama", {"islem": "ara", "sorgu": "x"})
        self.assertEqual(kod, 400)

    def test_topla_arka_plan_sonuc_durumda(self):
        import kaynak_toplama.akis as akis
        serbest = threading.Event()
        cagri = {}

        def sahte_topla(sorgu, **kw):
            cagri.update(kw, sorgu=sorgu)
            serbest.wait(5)
            return {"tamam": True, "job_id": "is-1", "is_dir": str(self.kd / "isler" / "is-1"), "sorgu": sorgu,
                    "sayaclar": {"ham": 0}, "uyarilar": [], "kayitlar": [], "kaynaklar": [],
                    "indirme_sonuclari": []}

        with mock.patch.object(akis, "topla", side_effect=sahte_topla):
            kod, govde = self._json_post("/api/kaynak_toplama", {"islem": "topla", "sorgu": "deneme", "indir": False})
            self.assertEqual(kod, 200, govde[:300])
            y = json.loads(govde.decode("utf-8"))
            self.assertEqual((y["tamam"], y["basladi"]), (True, True))
            # iş sürerken ikinci topla → 409
            kod2, _ = self._json_post("/api/kaynak_toplama", {"islem": "topla", "sorgu": "deneme2"})
            self.assertEqual(kod2, 409)
            serbest.set()
            self.srv.kaynak_toplama_thread.join(timeout=10)
        self.assertEqual((cagri["sorgu"], cagri["indir"], cagri["petek"], cagri["kisisel_dahil"]),
                         ("deneme", False, None, True))
        self.assertNotIn("cikti", cagri)
        d = self._durum()
        self.assertFalse(d["calisiyor"])
        self.assertIsNone(d["hata"])
        self.assertEqual(d["sonuc"]["job_id"], "is-1")
        self.assertEqual(d["job_id"], "is-1")

    def test_topla_hatasi_durumda_hata_alani(self):
        import kaynak_toplama.akis as akis
        with mock.patch.object(akis, "topla", side_effect=RuntimeError("disk dolu")):
            kod, govde = self._json_post("/api/kaynak_toplama", {"islem": "topla", "sorgu": "x"})
            self.assertEqual(kod, 200, govde[:300])
            self.srv.kaynak_toplama_thread.join(timeout=10)
        d = self._durum()
        self.assertFalse(d["calisiyor"])
        self.assertIsNone(d["sonuc"])
        self.assertIn("RuntimeError: disk dolu", d["hata"])

    def test_toplu_ithalat_dinamik(self):
        import kaynak_toplama.toplu as toplu_mod
        from kaynak_toplama.kayit import Kayit
        cagri = {}

        def sahte(icerik, **kw):
            cagri.update(kw, icerik=icerik)
            k = Kayit(baslik="Toplu Kayit")
            return {"tamam": True, "job_id": "toplu-1", "is_dir": str(self.kd / "isler" / "toplu-1"), "girdi": 1,
                    "cozulen": 1, "atlanan": 0, "hatalar": [], "kayitlar": [k], "indirme_sonuclari": [],
                    "sayaclar": None, "uyarilar": []}

        with mock.patch.object(toplu_mod, "toplu_isle", side_effect=sahte):
            kod, govde = self._json_post("/api/kaynak_toplama", {"islem": "toplu", "tur": "doi",
                                                                  "icerik": "10.1000/x", "indir": False})
        self.assertEqual(kod, 200, govde[:300])
        y = json.loads(govde.decode("utf-8"))
        self.assertTrue(y["ok"])
        self.assertEqual(y["islem"], "toplu")
        self.assertEqual(y["kayitlar"][0]["baslik"], "Toplu Kayit")
        self.assertEqual((cagri["tur"], cagri["icerik"], cagri["indir"]), ("doi", "10.1000/x", False))
        # icerik yok → 400; modül işlevi yoksa → 501 (panel düşmez)
        kod, _ = self._json_post("/api/kaynak_toplama", {"islem": "toplu", "icerik": ""})
        self.assertEqual(kod, 400)
        with mock.patch.object(toplu_mod, "toplu_isle", None):
            kod, _ = self._json_post("/api/kaynak_toplama", {"islem": "toplu", "icerik": "x"})
        self.assertEqual(kod, 501)

    def test_petekler_ve_baslat_petek_parametresi(self):
        kod, govde = self._istek("/api/petekler")
        self.assertEqual(kod, 200, govde[:300])
        y = json.loads(govde.decode("utf-8"))
        self.assertIn("aero-test", [p["slug"] for p in y["petekler"]])

        class SahteToplama:
            def __init__(self):
                self.cagri = None

            def baslat(self, konu, konular, anahtar_kelimeler=None, hedef=None):
                self.cagri = (konu, hedef)
                return {"sirada": False}

            def durum(self):
                return {}

        st = SahteToplama()
        self.srv.toplama = st
        konular = [{"ad": "a", "sorgu": "b"}]
        kod, govde = self._json_post("/api/toplama", {"islem": "baslat", "konu": "K", "konular": konular,
                                                      "petek": "aero-test"})
        self.assertEqual(kod, 200, govde[:300])
        self.assertEqual(st.cagri, ("K", "aero-test"))
        kod, _ = self._json_post("/api/toplama", {"islem": "baslat", "konu": "K", "konular": konular,
                                                  "petek": "yok-boyle-petek"})
        self.assertEqual(kod, 409)


class PanelGuvenlikTestleri(unittest.TestCase):
    """H11: Host/Origin denetimi, oturum anahtarı, boyut sınırı, yarım yükleme."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.sp = _sentetik_space(Path(self._tmp.name))
        kp._CACHE.clear()
        # Sentetik peteğin inbox'ı dolu: sunucunun otonom işleyicisi test sırasında gerçek grind başlatmasın.
        self._otonom_kapali = mock.patch.dict(os.environ, {kp.OTONOM_ENV: "0"})
        self._otonom_kapali.start()
        # H11 anahtar denetimi testleri: mekanizmayı açıkça etkinleştir (varsayılan artık KAPALI — araç modu)
        self.srv = kp.sunucu_kur(self.sp, "127.0.0.1", 0, max_boyut=256, sifre_gerekli=True)
        self.anahtar = self.srv.anahtar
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
            self._otonom_kapali.stop()
            self._tmp.cleanup()

    def _url(self, yol):
        return f"http://127.0.0.1:{self.port}{yol}"

    def _istek(self, yol, veri=None, basliklar=None, anahtar=True, yontem=None):
        h = {}
        if anahtar:
            h[kp.ANAHTAR_BASLIK] = self.anahtar
        if basliklar:
            h.update(basliklar)
        req = urllib.request.Request(self._url(yol), data=veri, headers=h, method=yontem)
        try:
            with urllib.request.urlopen(req, timeout=15) as r:
                return r.status, r.read()
        except urllib.error.HTTPError as e:
            return e.code, e.read()

    def _inbox_adlar(self):
        return sorted(p.name for p in (self.sp / "inbox").iterdir())

    def _ham_yanit(self, istek: bytes, kapat=False, port=None) -> bytes:
        import socket
        s = socket.create_connection(("127.0.0.1", port or self.port), timeout=15)
        try:
            s.sendall(istek)
            if kapat:  # istemci gövdeyi kesip yazma yönünü kapatır (yarım yükleme)
                try:
                    s.shutdown(socket.SHUT_WR)
                except OSError:
                    pass
            parcalar = []
            while True:
                try:
                    p = s.recv(8192)
                except socket.timeout:
                    break
                if not p:
                    break
                parcalar.append(p)
            return b"".join(parcalar)
        finally:
            s.close()

    @staticmethod
    def _durum(yanit: bytes) -> int:
        return int(yanit.split(b"\r\n", 1)[0].split()[1])

    @staticmethod
    def _govde(yanit: bytes) -> bytes:
        return yanit.split(b"\r\n\r\n", 1)[1] if b"\r\n\r\n" in yanit else b""

    # ---- (a) Host / Origin ------------------------------------------------
    def test_yabanci_origin_403_ayni_origin_200(self):
        veri = b"yabanci siteden"
        baslik = [("Origin", "http://evil.example")]
        kod, _ = self._istek("/api/yukle?ad=zehir.txt", veri, {"Origin": "http://evil.example"}, yontem="POST")
        self.assertEqual(kod, 403)
        self.assertNotIn("zehir.txt", self._inbox_adlar())
        kod, _ = self._istek("/api/durum", basliklar={"Origin": "http://evil.example"})
        self.assertEqual(kod, 403)
        # aynı origin (http://127.0.0.1:<port>) → 200
        ayni = f"http://127.0.0.1:{self.port}"
        kod, govde = self._istek("/api/yukle?ad=ayni-origin.txt", veri,
                                 {"Origin": ayni}, yontem="POST")
        self.assertEqual(kod, 200)
        self.assertTrue(json.loads(govde)["ok"])
        self.assertIn("ayni-origin.txt", self._inbox_adlar())
        kod, _ = self._istek("/api/durum", basliklar={"Origin": ayni})
        self.assertEqual(kod, 200)
        kod, _ = self._istek("/api/durum", basliklar={"Origin": f"http://localhost:{self.port}"})
        self.assertEqual(kod, 200)
        # null origin / farklı port / şema → 403
        for kotu in ("null", f"http://127.0.0.1:{self.port + 1}", "https://127.0.0.1.evil.example",
                     f"http://127.0.0.1:{self.port}/yol"):
            kod, _ = self._istek("/api/durum", basliklar={"Origin": kotu})
            self.assertEqual(kod, 403, kotu)

    def test_sec_fetch_site_cross_site_403(self):
        kod, _ = self._istek("/api/durum", basliklar={"Sec-Fetch-Site": "cross-site"})
        self.assertEqual(kod, 403)
        kod, _ = self._istek("/api/durum", basliklar={"Sec-Fetch-Site": "same-origin"})
        self.assertEqual(kod, 200)

    def test_yabanci_host_403_izinli_host_200(self):
        anahtar = self.anahtar.encode()
        # ham TCP: Host: evil.example
        yanit = self._ham_yanit(
            b"GET /api/durum HTTP/1.1\r\nHost: evil.example\r\nX-Kovan-Anahtar: " + anahtar +
            b"\r\nConnection: close\r\n\r\n")
        self.assertEqual(self._durum(yanit), 403)
        # Host: 127.0.0.1:<yanlış port> → 403
        yanit = self._ham_yanit(
            b"GET / HTTP/1.1\r\nHost: 127.0.0.1:1\r\nConnection: close\r\n\r\n")
        self.assertEqual(self._durum(yanit), 403)
        # Host: localhost:<port> → 200 (sayfa)
        yanit = self._ham_yanit(
            b"GET / HTTP/1.1\r\nHost: localhost:" + str(self.port).encode() + b"\r\nConnection: close\r\n\r\n")
        self.assertEqual(self._durum(yanit), 200)
        # Host: 127.0.0.1:<port> → 200
        yanit = self._ham_yanit(
            b"GET / HTTP/1.1\r\nHost: 127.0.0.1:" + str(self.port).encode() + b"\r\nConnection: close\r\n\r\n")
        self.assertEqual(self._durum(yanit), 200)
        # urllib ile özel Host başlığı
        kod, _ = self._istek("/api/saglik", basliklar={"Host": f"127.0.0.1:{self.port}"})
        self.assertEqual(kod, 200)
        kod, _ = self._istek("/api/saglik", basliklar={"Host": f"evil.example:{self.port}"})
        self.assertEqual(kod, 403)

    # ---- (b) Oturum anahtarı ---------------------------------------------
    def test_anahtarsiz_401_yanlis_anahtar_401(self):
        kod, _ = self._istek("/api/durum", anahtar=False)
        self.assertEqual(kod, 401)
        kod, _ = self._istek("/api/saglik", anahtar=False)
        self.assertEqual(kod, 401)
        kod, _ = self._istek("/api/durum", basliklar={kp.ANAHTAR_BASLIK: "yanlis-anahtar"}, anahtar=False)
        self.assertEqual(kod, 401)
        # yükleme anahtarsız → 401 ve dosya yazılmaz
        kod, _ = self._istek("/api/yukle?ad=anahtarsiz.txt", b"veri", anahtar=False, yontem="POST")
        self.assertEqual(kod, 401)
        self.assertNotIn("anahtarsiz.txt", self._inbox_adlar())

    def test_anahtar_baslik_sorgu_cerez_ile_kabul(self):
        kod, _ = self._istek("/api/durum", basliklar={kp.ANAHTAR_BASLIK: self.anahtar}, anahtar=False)
        self.assertEqual(kod, 200)
        # ?anahtar= sorgu parametresi
        kod, _ = self._istek(f"/api/durum?anahtar={self.anahtar}", anahtar=False)
        self.assertEqual(kod, 200)
        # çerez
        kod, _ = self._istek("/api/durum", basliklar={"Cookie": f"x=1; {kp.ANAHTAR_CEREZ}={self.anahtar}"},
                             anahtar=False)
        self.assertEqual(kod, 200)
        # yanlış sorgu anahtarı → 401
        kod, _ = self._istek("/api/durum?anahtar=yanlis", anahtar=False)
        self.assertEqual(kod, 401)
        # anahtarlı yükleme → 200
        kod, govde = self._istek("/api/yukle?ad=anahtarli.txt", b"veri", yontem="POST")
        self.assertEqual(kod, 200)
        self.assertTrue(json.loads(govde)["ok"])
        self.assertIn("anahtarli.txt", self._inbox_adlar())

    def test_anahtar_rastgele_ve_env_ile_sabitlenebilir(self):
        a1 = kp.sunucu_kur(self.sp, "127.0.0.1", 0)
        a2 = kp.sunucu_kur(self.sp, "127.0.0.1", 0)
        try:
            self.assertGreaterEqual(len(a1.anahtar), 24)
            self.assertNotEqual(a1.anahtar, a2.anahtar)
            self.assertEqual(a1.max_boyut, kp.MAX_BOYUT_VARSAYILAN)
        finally:
            a1.server_close()
            a2.server_close()
        with mock.patch.dict("os.environ", {kp.ANAHTAR_ENV: "sabit-anahtar-123",
                                             kp.MAX_BOYUT_ENV: "5"}, clear=False):
            a3 = kp.sunucu_kur(self.sp, "127.0.0.1", 0)
            try:
                self.assertEqual(a3.anahtar, "sabit-anahtar-123")
                self.assertEqual(a3.max_boyut, 5 * 1048576)
            finally:
                a3.server_close()
        # açık parametre env'i ezer
        a4 = kp.sunucu_kur(self.sp, "127.0.0.1", 0, anahtar="acik", max_boyut=1234)
        try:
            self.assertEqual(a4.anahtar, "acik")
            self.assertEqual(a4.max_boyut, 1234)
        finally:
            a4.server_close()

    # ---- (b2) Varsayılan: şifre (oturum anahtarı) denetimi KAPALI — araç modu (2026-12-25) ------
    def test_varsayilan_sifre_kapali_anahtarsiz_erisim(self):
        with mock.patch.dict("os.environ", {}, clear=False):
            os.environ.pop(kp.SIFRE_ENV, None)
            self.assertFalse(kp.sifre_denetimi_acik())
            self.assertFalse(kp.SIFRE_DENETIMI_ACIK)
            srv = kp.sunucu_kur(self.sp, "127.0.0.1", 0)
            self.assertFalse(srv.sifre_gerekli)
            th = threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
            th.start()
            port = srv.server_address[1]
            try:
                for yol in ("/api/saglik", "/api/durum", "/api/korpuslar"):
                    with urllib.request.urlopen(f"http://127.0.0.1:{port}{yol}", timeout=15) as r:
                        self.assertEqual(r.status, 200, yol)
                # anahtarsız yükleme de kabul edilir
                req = urllib.request.Request(f"http://127.0.0.1:{port}/api/yukle?ad=serbest.txt",
                                             data=b"veri", method="POST")
                with urllib.request.urlopen(req, timeout=15) as r:
                    self.assertEqual(r.status, 200)
                    self.assertTrue(json.loads(r.read().decode("utf-8"))["ok"])
                self.assertIn("serbest.txt", self._inbox_adlar())
                # sayfa yine anahtarı gömer (ileride SIFRE_DENETIMI_ACIK=True ile uyumlu)
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=15) as r:
                    html = r.read().decode("utf-8")
                self.assertIn('name="kovan-anahtar"', html)
            finally:
                srv.shutdown()
                srv.server_close()
                th.join(timeout=2)

    def test_sifre_env_ile_veya_parametreyle_acilir(self):
        with mock.patch.dict("os.environ", {kp.SIFRE_ENV: "1"}, clear=False):
            self.assertTrue(kp.sifre_denetimi_acik())
            self.assertFalse(kp.sifre_denetimi_acik(False))  # açık parametre env'i ezer
            srv = kp.sunucu_kur(self.sp, "127.0.0.1", 0)
            self.assertTrue(srv.sifre_gerekli)
            th = threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
            th.start()
            port = srv.server_address[1]
            try:
                req = urllib.request.Request(f"http://127.0.0.1:{port}/api/saglik")
                with self.assertRaises(urllib.error.HTTPError) as cm:
                    urllib.request.urlopen(req, timeout=15)
                self.assertEqual(cm.exception.code, 401)
                # anahtarla → 200
                req = urllib.request.Request(f"http://127.0.0.1:{port}/api/saglik",
                                             headers={kp.ANAHTAR_BASLIK: srv.anahtar})
                with urllib.request.urlopen(req, timeout=15) as r:
                    self.assertEqual(r.status, 200)
            finally:
                srv.shutdown()
                srv.server_close()
                th.join(timeout=2)
        with mock.patch.dict("os.environ", {kp.SIFRE_ENV: "0"}, clear=False):
            self.assertFalse(kp.sifre_denetimi_acik())

    def test_izinli_host_yapilandirilabilir(self):
        srv = kp.sunucu_kur(self.sp, "127.0.0.1", 0, izinli_hostlar=["panel.local"])
        th = threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        th.start()
        try:
            self.assertIn("panel.local", srv.izinli_hostlar)
            self.assertIn("127.0.0.1", srv.izinli_hostlar)
            import socket
            s = socket.create_connection(("127.0.0.1", srv.server_address[1]), timeout=10)
            try:
                s.sendall(b"GET / HTTP/1.1\r\nHost: panel.local\r\nConnection: close\r\n\r\n")
                veri = s.recv(4096)
            finally:
                s.close()
            self.assertEqual(self._durum(veri), 200)
        finally:
            srv.shutdown()
            srv.server_close()
            th.join(timeout=2)

    # ---- (c) Boyut sınırı -------------------------------------------------
    def test_boyut_siniri_asimi_413_yazmaz(self):
        # sunucu sınırı 256 bayt; Contents-Length 300 → gövde okunmadan 413
        kod, govde = self._istek("/api/yukle?ad=buyuk.bin", b"x" * 300, yontem="POST")
        self.assertEqual(kod, 413)
        y = json.loads(govde.decode("utf-8"))
        self.assertFalse(y["ok"])
        self.assertIn("boyut", y["hata"])
        self.assertNotIn("buyuk.bin", self._inbox_adlar())
        # sığan yükleme (256 bayt) → 200
        kod, _ = self._istek("/api/yukle?ad=sigar.bin", b"x" * 256, yontem="POST")
        self.assertEqual(kod, 200)
        self.assertIn("sigar.bin", self._inbox_adlar())

    def test_akis_sirasinda_boyut_asimi_keser_ve_siler(self):
        # Content-Length sınıra uygun görünse de kayıt fonksiyonu akışta sınırı aşarsa kes + sil
        inbox_on = self._inbox_adlar()
        with self.assertRaises(kp.BoyutAsimi):
            kp.yukle_kaydet(self.sp, "akim.bin", "", [b"a" * 10, b"b" * 10, b"c" * 10], max_boyut=25)
        self.assertEqual(self._inbox_adlar(), inbox_on)  # ne dosya ne .panel_*.tmp kaldı
        # sınır tam aşılmayan akış başarılı
        s = kp.yukle_kaydet(self.sp, "akim-tam.bin", "", [b"a" * 10, b"b" * 10], max_boyut=20)
        self.assertEqual(s["boyut"], 20)

    # ---- (d) Eksik / yarım yükleme ---------------------------------------
    def test_yarim_yukleme_400_dosya_yok(self):
        # Varsayılan boyut sınırlı (200 MB) ayrı sunucu: Content-Length 1000, yalnız 5 bayt gelir
        srv = kp.sunucu_kur(self.sp, "127.0.0.1", 0)
        th = threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        th.start()
        port = srv.server_address[1]
        try:
            inbox_on = self._inbox_adlar()
            istek = (b"POST /api/yukle?ad=yarim.bin HTTP/1.1\r\n"
                     b"Host: 127.0.0.1:" + str(port).encode() + b"\r\n"
                     b"X-Kovan-Anahtar: " + srv.anahtar.encode() + b"\r\n"
                     b"Content-Length: 1000\r\n"
                     b"\r\n"
                     b"12345")
            yanit = self._ham_yanit(istek, kapat=True, port=port)
            self.assertEqual(self._durum(yanit), 400)
            y = json.loads(self._govde(yanit).decode("utf-8"))
            self.assertFalse(y["ok"])
            self.assertIn("eksik", y["hata"])
            self.assertEqual(self._inbox_adlar(), inbox_on)  # dosya da .panel_*.tmp de yok
        finally:
            srv.shutdown()
            srv.server_close()
            th.join(timeout=2)
        # Sınıf sunucusunda (256 bayt sınır) sınır içindeki yarım gövde de 400
        istek = (b"POST /api/yukle?ad=yarim2.bin HTTP/1.1\r\n"
                 b"Host: 127.0.0.1:" + str(self.port).encode() + b"\r\n"  # _ham_yanit self.port'a bağlanır
                 b"X-Kovan-Anahtar: " + self.anahtar.encode() + b"\r\n"
                 b"Content-Length: 200\r\n"
                 b"\r\n"
                 b"12345")
        yanit = self._ham_yanit(istek, kapat=True)
        self.assertEqual(self._durum(yanit), 400)
        self.assertNotIn("yarim2.bin", self._inbox_adlar())

    def test_content_length_yok_veya_chunked_411(self):
        anahtar = self.anahtar.encode()
        # Content-Length yok
        yanit = self._ham_yanit(
            b"POST /api/yukle?ad=cl-yok.txt HTTP/1.1\r\nHost: 127.0.0.1:" + str(self.port).encode() +
            b"\r\nX-Kovan-Anahtar: " + anahtar + b"\r\nConnection: close\r\n\r\n")
        self.assertEqual(self._durum(yanit), 411)
        # chunked
        yanit = self._ham_yanit(
            b"POST /api/yukle?ad=chunked.txt HTTP/1.1\r\nHost: 127.0.0.1:" + str(self.port).encode() +
            b"\r\nX-Kovan-Anahtar: " + anahtar + b"\r\nTransfer-Encoding: chunked\r\nConnection: close\r\n\r\n"
            b"5\r\nmerha\r\n0\r\n\r\n")
        self.assertEqual(self._durum(yanit), 411)
        # geçersiz Content-Length
        yanit = self._ham_yanit(
            b"POST /api/yukle?ad=cl-gecersiz.txt HTTP/1.1\r\nHost: 127.0.0.1:" + str(self.port).encode() +
            b"\r\nX-Kovan-Anahtar: " + anahtar + b"\r\nContent-Length: abc\r\nConnection: close\r\n\r\n")
        self.assertEqual(self._durum(yanit), 400)
        # sıfır gövde
        kod, _ = self._istek("/api/yukle?ad=bos.txt", b"", yontem="POST")
        self.assertEqual(kod, 400)
        # hiçbiri inbox'a girmedi
        for ad in ("cl-yok.txt", "chunked.txt", "cl-gecersiz.txt", "bos.txt"):
            self.assertNotIn(ad, self._inbox_adlar())

    # ---- (e) Dosya adı güvenliği (regresyon + sertleştirme) ---------------
    def test_dosya_adi_guvenligi(self):
        # mutlak yol / sürücü öneki → yalnız taban ad, inbox içinde
        s = kp.yukle_kaydet(self.sp, "/etc/passwd", "", [b"x"])
        self.assertEqual(s["dosya"], "passwd")
        s = kp.yukle_kaydet(self.sp, "C:\\Windows\\System32\\evil.dll", "", [b"x"])
        self.assertEqual(s["dosya"], "evil.dll")
        self.assertFalse((Path(self._tmp.name) / "evil.dll").exists())
        # .. ve derin gezinme
        s = kp.yukle_kaydet(self.sp, "..\\..\\kacis.txt", "", [b"x"])
        self.assertEqual(s["dosya"], "kacis.txt")
        s = kp.yukle_kaydet(self.sp, "a.txt", "../../../disari/b.txt", [b"x"])
        self.assertEqual(s["dosya"], "disari/b.txt")
        self.assertTrue((self.sp / "inbox" / "disari" / "b.txt").is_file())
        self.assertFalse((Path(self._tmp.name) / "disari").exists())
        # NUL ve kontrol karakterleri temizlenir; Windows ayrılmış adı güvenli olur
        s = kp.yukle_kaydet(self.sp, "a\x00b.txt", "", [b"x"])
        self.assertEqual(s["dosya"], "a_b.txt")
        s = kp.yukle_kaydet(self.sp, "CON.txt", "", [b"x"])
        self.assertEqual(s["dosya"], "_CON.txt")
        s = kp.yukle_kaydet(self.sp, "nul", "", [b"x"])
        self.assertEqual(s["dosya"], "_nul")
        # gizli ad gizli kalır (.env → env DEĞİL; gizlilik_tara yakalayabilir)
        s = kp.yukle_kaydet(self.sp, ".env", "", [b"SECRET=1"])
        self.assertEqual(s["dosya"], ".env")
        self.assertTrue((self.sp / "inbox" / ".env").is_file())
        self.assertFalse((self.sp / "inbox" / "env").exists())
        # tüm dosyalar inbox içinde
        inbox = (self.sp / "inbox").resolve()
        for p in inbox.rglob("*"):
            if p.is_file():
                p.resolve().relative_to(inbox)
        # geçersiz hedef yol (inbox dışına çözümlenirse) reddedilir: ad temizliği zaten engelliyor
        self.assertEqual(kp._yol_temizle("../../x/y/z.txt"), ["x", "y", "z.txt"])
        self.assertEqual(kp._ad_temizle(""), "dosya.bin")
        self.assertEqual(kp._ad_temizle("..."), "dosya.bin")

    def test_host_origin_saf_fonksiyonlar(self):
        izinli = {"127.0.0.1", "localhost"}
        for h in ("127.0.0.1:8090", "localhost:8090", "LOCALHOST:8090", "127.0.0.1", "localhost"):
            self.assertTrue(kp.host_gecerli(h, izinli, 8090), h)
        for h in ("evil.example:8090", "127.0.0.1:8091", "127.0.0.1.evil.example:8090", "", None,
                  "127.0.0.1:abc", "127.0.0.1:8090, evil.example", "localhost.:8090"):
            self.assertFalse(kp.host_gecerli(h, izinli, 8090), h)
        self.assertTrue(kp.origin_gecerli(None, izinli, 8090))
        self.assertTrue(kp.origin_gecerli("http://127.0.0.1:8090", izinli, 8090))
        self.assertTrue(kp.origin_gecerli("http://localhost:8090/", izinli, 8090))
        for o in ("http://evil.example:8090", "null", "http://127.0.0.1:8091", "file://",
                  "http://127.0.0.1:8090/alt", "http://kullanici@127.0.0.1:8090"):
            self.assertFalse(kp.origin_gecerli(o, izinli, 8090), o)
        # sayfa şablonu anahtarı gömer
        h = kp.sayfa_html_uret("a<b>&\"c")
        self.assertIn("X-Kovan-Anahtar", h)
        self.assertNotIn("__KOVAN_ANAHTAR__", h)
        self.assertNotIn("__KOVAN_ANAHTAR_JSON__", h)
        h2 = kp.sayfa_html_uret("normal-anahtar_123")
        self.assertIn('content="normal-anahtar_123"', h2)
        self.assertIn('const ANAHTAR = "normal-anahtar_123";', h2)


class KorpusHttpTestleri(unittest.TestCase):
    """Korpuslar: /api/korpuslar · POST /api/korpus/uret · GET /api/korpus/indir (+ arayüz öğeleri)."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.sp = _sentetik_space(Path(self._tmp.name))
        kp._CACHE.clear()
        # Sentetik peteğin inbox'ı dolu: sunucunun otonom işleyicisi test sırasında gerçek grind başlatmasın.
        self._otonom_kapali = mock.patch.dict(os.environ, {kp.OTONOM_ENV: "0"})
        self._otonom_kapali.start()
        self.srv = kp.sunucu_kur(self.sp, "127.0.0.1", 0)  # varsayılan: şifre denetimi kapalı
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
            self._otonom_kapali.stop()
            self._tmp.cleanup()

    def _istek(self, yol, yontem=None, veri=None):
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}{yol}", data=veri, method=yontem)
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                return r.status, r.headers, r.read()
        except urllib.error.HTTPError as e:
            return e.code, e.headers, e.read()

    def test_korpuslar_listesi_ve_durum(self):
        kod, _h, govde = self._istek("/api/korpuslar")
        self.assertEqual(kod, 200)
        l = json.loads(govde.decode("utf-8"))["korpuslar"]
        adlar = [k["slug"] for k in l]
        self.assertIn("aero-test", adlar)
        k = [x for x in l if x["slug"] == "aero-test"][0]
        self.assertIn(k["durum"], ("yok", "hazir", "eski"))
        self.assertIn("kapsam", k)
        # /api/durum içinde de korpuslar var
        kod, _h, govde = self._istek("/api/durum")
        self.assertEqual(kod, 200)
        d = json.loads(govde.decode("utf-8"))
        self.assertIn("korpuslar", d)
        self.assertTrue(any(x["slug"] == "aero-test" for x in d["korpuslar"]))

    def test_uret_ve_indir(self):
        kod, _h, govde = self._istek("/api/korpus/uret?ad=aero-test", yontem="POST")
        self.assertEqual(kod, 200, govde[:300])
        y = json.loads(govde.decode("utf-8"))
        self.assertTrue(y["ok"])
        self.assertEqual(y["korpus"]["slug"], "aero-test")
        self.assertIn("zip_boyut_mb", y["korpus"])
        k = [x for x in y["korpuslar"] if x["slug"] == "aero-test"][0]
        self.assertEqual(k["durum"], "hazir", k)
        self.assertTrue(k["zip"])
        self.assertTrue((self.sp / "outputs" / "korpus" / "aero-test-korpus.zip").is_file())
        # indir: zip akışı
        kod, h, govde = self._istek("/api/korpus/indir?ad=aero-test")
        self.assertEqual(kod, 200)
        self.assertEqual(h.get("Content-Type"), "application/zip")
        self.assertIn('filename="aero-test-korpus.zip"', h.get("Content-Disposition") or "")
        self.assertEqual(int(h.get("Content-Length")), len(govde))
        self.assertTrue(govde[:2] == b"PK")
        with zipfile.ZipFile(io.BytesIO(govde)) as zf:
            adlar = zf.namelist()
            self.assertIn("SKILL.md", adlar)
            self.assertTrue(any(a.startswith("aero-test-korpus/") for a in adlar))
            skill = zf.read("SKILL.md").decode("utf-8")
            self.assertIn("Korpus Skill", skill)
            self.assertEqual(skill.count("@@"), 0)

    def test_indir_uretilmemisse_uretir_ve_bilinmeyen_404(self):
        # zip yokken indir → otomatik üretir ve indirir
        kod, h, govde = self._istek("/api/korpus/indir?ad=aero-test")
        self.assertEqual(kod, 200, govde[:200])
        self.assertTrue(govde[:2] == b"PK")
        kod, _h, govde = self._istek("/api/korpus/indir?ad=olmayan-petek")
        self.assertEqual(kod, 404)
        self.assertIn("bulunamadı", govde.decode("utf-8"))
        kod, _h, govde = self._istek("/api/korpus/uret?ad=olmayan-petek", yontem="POST")
        self.assertEqual(kod, 404)

    def test_yenile_bayatsa_tiklar(self):
        kod, _h, _g = self._istek("/api/korpus/indir?ad=aero-test")
        self.assertEqual(kod, 200)
        zip_p = self.sp / "outputs" / "korpus" / "aero-test-korpus.zip"
        ilk = zip_p.read_bytes()
        # kaynak manifest değişsin → durum "eski"
        m = json.loads((self.sp / "manifest.json").read_text(encoding="utf-8"))
        m["generated_at"] = "2026-12-25T12:00:00"
        (self.sp / "manifest.json").write_text(json.dumps(m, ensure_ascii=False), encoding="utf-8")
        kod, _h, govde = self._istek("/api/korpuslar")
        k = [x for x in json.loads(govde.decode("utf-8"))["korpuslar"] if x["slug"] == "aero-test"][0]
        self.assertEqual(k["durum"], "eski")
        # yenile=1 → yeniden üretir, zip tazelenir, durum hazır
        kod, _h, govde = self._istek("/api/korpus/indir?ad=aero-test&yenile=1")
        self.assertEqual(kod, 200, govde[:200])
        self.assertTrue(govde[:2] == b"PK")
        self.assertNotEqual(zip_p.read_bytes(), ilk)
        kod, _h, govde = self._istek("/api/korpuslar")
        k = [x for x in json.loads(govde.decode("utf-8"))["korpuslar"] if x["slug"] == "aero-test"][0]
        self.assertEqual(k["durum"], "hazir")

    def test_arayuzde_korpus_bolumu(self):
        kod, _h, govde = self._istek("/")
        self.assertEqual(kod, 200)
        html = govde.decode("utf-8")
        for parca in ("Korpuslar", "korpusTbl", "korpuslariCiz", "korpusIndir", "korpusUret", "/api/korpus/indir"):
            self.assertIn(parca, html)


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
        for parca in ("Kuyruk", "Kaynaklar", "Katmanlar", "Eserler", "api/yukle", "klasorSec", "webkitdirectory",
                      "Sanal bellek", "gecmisTbl", "gecmisiCiz", "CPU % (anlık)", "Korpuslar", "korpusTbl"):
            self.assertIn(parca, kp.SAYFA_HTML)


def _js_denge(js: str) -> bool:
    """node yoksa yedek JS denge denetimi: dize/yorumlar ayıklanıp (), {}, [] eşleşmesine bakılır."""
    yigin, kapanis = [], {")": "(", "}": "{", "]": "["}
    i, n = 0, len(js)
    while i < n:
        c = js[i]
        if c == "/" and i + 1 < n and js[i + 1] == "/":
            j = js.find("\n", i)
            i = n if j < 0 else j + 1
            continue
        if c == "/" and i + 1 < n and js[i + 1] == "*":
            j = js.find("*/", i + 2)
            if j < 0:
                return False
            i = j + 2
            continue
        if c in "'\"`":
            i += 1
            while i < n and js[i] != c:
                if js[i] == "\\":
                    i += 1
                i += 1
            if i >= n:
                return False
            i += 1
            continue
        if c in "({[":
            yigin.append(c)
        elif c in ")}]":
            if not yigin or yigin.pop() != kapanis[c]:
                return False
        i += 1
    return not yigin


class ArayuzYeniTestleri(unittest.TestCase):
    """Sor düzenleme alanları, Bulunanlar toplu seçimi, otonom/sağlık görünümü ve JS sözdizimi."""

    @classmethod
    def setUpClass(cls):
        cls.html = kp.sayfa_html_uret("test-anahtar")
        m = re.search(r"<script>([\s\S]*?)</script>", cls.html)
        assert m is not None, "<script> bloğu bulunamadı"
        cls.js = m.group(1)

    def test_sor_duzenleme_ogeleri(self):
        for parca in ('id="ayKelimeGirdi"', 'id="ayKelimeEkle"', 'id="ayKonuAd"', 'id="ayKonuSorgu"',
                      'id="ayKonuEkle"', 'id="aySayac"', 'id="ayKelime"', 'id="ayKonu"', 'id="ayDurum"',
                      'id="btnTopla"', "<b>Anahtar kelimeler</b>", "<b>Araştırma konuları</b>",
                      '<button id="ayKelimeEkle" type="button">Ekle</button>',
                      '<button id="ayKonuEkle" type="button">Ekle</button>',
                      "Kaynak topla", "LLM bağlı değil, konular sorudan alındı", "anahtar kelime", "seçili",
                      "Yeni anahtar kelime", "Konu adı", "microplastics review; microplastics methods"):
            self.assertIn(parca, self.html, parca)
        self.assertIn("anahtar_kelimeler: ayrim.anahtar_kelimeler", self.js)
        self.assertIn("AY_KELIME_EN_COK = 24", self.js)
        self.assertIn("AY_KONU_EN_COK = 20", self.js)
        self.assertIsNone(re.search(r"\.innerHTML\s*=", self.js))   # kullanıcı verisi innerHTML ile basılmaz

    def test_bulunanlar_toplu_secim_ogeleri(self):
        for parca in ('id="tTumunuSec"', 'id="tSecimiTemizle"', "Tümünü seç", "Seçimi temizle"):
            self.assertIn(parca, self.html, parca)
        # otomatik seçim tüm uygun/aday kayıtları alır; seçilebilirlik aday/elle/uygun
        self.assertIn("x.uygun === true || x.durum === 'aday'", self.js)
        self.assertIn("x.durum === 'aday' || x.durum === 'elle' || x.uygun === true", self.js)
        self.assertIn("tSecIs !== a.id", self.js)

    def test_otonom_ve_saglik_ogeleri(self):
        for parca in ('id="tOtonom"', "otonom_isleyici", "otonomCiz(v, so)", "saglik",
                      "disk_bos_gb", "llm_harici", "LLM harici/gateway", "Sağlık:",
                      "Otomatik işleme tamamlandı", "Kitaplığa otomatik işlendi", "Grind", "Pack", "Korpus",
                      "Otomatik işleyici çalışıyor", "aşama: ", "sorgu: "):
            self.assertIn(parca, self.html, parca)
        # Kuyruk: otonom açıkken eski "işleyici kapalı" metni yalnız otonom durumu yokken kullanılır
        self.assertIn("function kuyrukOzetMetni(k, oi)", self.js)
        for parca in ("Otomatik işleniyor", "işleyici otomatik başlatacak", "işleyici hatası",
                      "işleyici kapalı"):
            self.assertIn(parca, self.js, parca)
        self.assertIn("if (!oi) return n + ' öğe bekliyor, işleyici kapalı';", self.js)

    def test_tur_surerken_uretilemeyen_paket_gorunur(self):
        """Paket hatası yalnız tur arası beklemede görünürse yeni tur başlayınca kaybolur; iki gün fark edilmemişti."""
        node = shutil.which("node")
        if not node:
            self.skipTest("node yok")
        ciz = re.search(r"function otonomCiz\(.*?\n}\n", self.js, re.S).group()
        kod = """let son; const k = {append: x => son = x}, $ = () => k, otonomSatir = (i, b, p, not, hata) => [not, hata];
const T_OTONOM_ADIM = [['korpus', 'Korpus']], T_OTONOM_KOD = d => d || '-', O_ASAMA_AD = {}, tKirp = x => x;
""" + ciz + """const dene = (aktif, son_tur) => { otonomCiz(null, {aktif, son_durum: aktif ? 'suruyor' : 'bitti', son_tur}); return son; };
console.log(JSON.stringify([dene(true, {adimlar: {korpus: {durum: 'hata'}}}), dene(true, {adimlar: {korpus: {durum: 'bitti'}}}),
  dene(true, {adimlar: {korpus: null}}), dene(true, null), dene(false, {adimlar: {korpus: {durum: 'bitti'}}})]));"""
        r = subprocess.run([node, "-e", kod], capture_output=True, text=True, encoding="utf-8", timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr[:1000])
        self.assertEqual(json.loads(r.stdout), [["Son paket üretilemedi, tur sonunda yeniden denenecek", True]] + [["", False]] * 4)

    def test_js_sozdizimi(self):
        node = shutil.which("node")
        if node:
            with tempfile.TemporaryDirectory() as t:
                yol = Path(t) / "panel.js"
                yol.write_text(self.js, encoding="utf-8")
                r = subprocess.run([node, "--check", str(yol)], capture_output=True, text=True, timeout=60,
                                   encoding="utf-8", errors="replace")
                self.assertEqual(r.returncode, 0, "node --check hatası:\n" + (r.stderr or r.stdout or "")[:2000])
        else:
            self.assertTrue(_js_denge(self.js), "JS parantez/süslü parantez dengesi bozuk (node yok)")


class PanelOtonomTestleri(unittest.TestCase):
    """Sunucu düzeyindeki otonom işleyici: KOVAN_PANEL_OTONOM, PanelSunucu kurulumu, /api/durum, kapanış."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.sp = Path(self._tmp.name) / "bos-petek"   # inbox yok/boş: gerçek işleyici alt süreç çalıştırmaz
        self.sp.mkdir(parents=True, exist_ok=True)
        kp._CACHE.clear()

    def tearDown(self):
        self._tmp.cleanup()

    @staticmethod
    def _env(deger=None):
        p = mock.patch.dict(os.environ, {}, clear=False)
        p.start()
        os.environ.pop(kp.OTONOM_ENV, None)
        if deger is not None:
            os.environ[kp.OTONOM_ENV] = deger
        return p

    @staticmethod
    def _sahte_siniflar(kayit):
        class SahteToplama:
            def __init__(self, *a, **kw):
                kayit.setdefault("toplama", []).append((a, kw))

            def durum(self):
                return {"aktif": None, "bulunanlar": [], "otonom": None, "saglik": {}}

        class SahteOtonom:
            def __init__(self, space, **kw):
                kayit["otonom_kw"] = kw
                kayit["otonom_space"] = Path(space)

            def basla(self):
                kayit["basla"] = kayit.get("basla", 0) + 1
                return True

            def durum(self):
                return dict(kayit.get("durum", {"aktif": False, "son_durum": "bekliyor", "asama": None,
                                                "bekleyen": 0, "sorgu": None, "son_tur": None}))

            def durdur(self, zaman_asimi=5.0):
                kayit["durdur"] = kayit.get("durdur", 0) + 1

        return SahteToplama, SahteOtonom

    def test_otonom_isle_acik_env_ayristirma(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop(kp.OTONOM_ENV, None)
            self.assertTrue(kp.otonom_isle_acik())
            self.assertTrue(kp.otonom_isle_acik(None))
            for deger in ("0", "false", "FALSE", "off", "Off", "hayir", "kapali"):
                os.environ[kp.OTONOM_ENV] = deger
                self.assertFalse(kp.otonom_isle_acik(), deger)
            for deger in ("1", "true", "on", "evet", ""):
                os.environ[kp.OTONOM_ENV] = deger
                self.assertTrue(kp.otonom_isle_acik(), deger)
        self.assertFalse(kp.otonom_isle_acik(False))
        self.assertTrue(kp.otonom_isle_acik(True))

    def test_varsayilan_acik_otonom_kurulur_toplama_otomatik_isle_almaz_ve_durur(self):
        import toplama
        import otonom_isleyici
        kayit = {}
        SahteToplama, SahteOtonom = self._sahte_siniflar(kayit)
        p = self._env()   # env yok → varsayılan açık
        try:
            with mock.patch.object(toplama, "Toplama", SahteToplama), \
                    mock.patch.object(otonom_isleyici, "OtonomIsleyici", SahteOtonom):
                srv = kp.sunucu_kur(self.sp, "127.0.0.1", 0)
                try:
                    self.assertTrue(srv.otomatik_isle)
                    self.assertIsInstance(srv.otonom, SahteOtonom)
                    self.assertEqual(kayit.get("basla"), 1)
                    self.assertEqual(kayit.get("otonom_space"), self.sp.resolve())
                    self.assertEqual(kayit.get("otonom_kw", {}).get("poll"), kp.OTONOM_POLL)
                    # toplama.Toplama'ya otomatik_isle GÖNDERİLMEZ (iki işleme hattı çakışmasın)
                    self.assertEqual(len(kayit.get("toplama", [])), 1)
                    a, kw = kayit["toplama"][0]
                    self.assertEqual((len(a), list(kw)), (1, ["petek_acildi"]))
                    self.assertEqual(Path(a[0]).resolve(), self.sp.resolve())
                    # panel kapanınca işleyici durdurulur (ikinci kapanışta tekrar çağrılmaz)
                    srv.server_close()
                    srv.server_close()
                    self.assertEqual(kayit.get("durdur"), 1)
                finally:
                    srv.server_close()
                self.assertEqual(kayit.get("durdur"), 1)
        finally:
            p.stop()

    def test_env_ile_kapatilinca_otonom_none_ve_olusturulmaz(self):
        import toplama
        import otonom_isleyici
        for deger in ("0", "false", "off"):
            kayit = {}
            SahteToplama, SahteOtonom = self._sahte_siniflar(kayit)
            p = self._env(deger)
            try:
                with mock.patch.object(toplama, "Toplama", SahteToplama), \
                        mock.patch.object(otonom_isleyici, "OtonomIsleyici", SahteOtonom):
                    srv = kp.sunucu_kur(self.sp, "127.0.0.1", 0)
                    try:
                        self.assertFalse(srv.otomatik_isle, deger)
                        self.assertIsNone(srv.otonom, deger)
                        self.assertNotIn("basla", kayit, deger)
                        self.assertNotIn("otonom_space", kayit, deger)   # işleyici hiç oluşturulmadı
                    finally:
                        srv.server_close()
            finally:
                p.stop()
        # açık parametre env'i ezer
        kayit = {}
        SahteToplama, SahteOtonom = self._sahte_siniflar(kayit)
        p = self._env("1")
        try:
            with mock.patch.object(toplama, "Toplama", SahteToplama), \
                    mock.patch.object(otonom_isleyici, "OtonomIsleyici", SahteOtonom):
                srv = kp.sunucu_kur(self.sp, "127.0.0.1", 0, otomatik_isle=False)
                try:
                    self.assertFalse(srv.otomatik_isle)
                    self.assertIsNone(srv.otonom)
                    self.assertNotIn("basla", kayit)
                finally:
                    srv.server_close()
        finally:
            p.stop()

    def test_gercek_otonom_isleyici_bos_inboxla_baslar_ve_kapanista_durur(self):
        import otonom_isleyici
        p = self._env()
        try:
            srv = kp.sunucu_kur(self.sp, "127.0.0.1", 0)
        finally:
            p.stop()
        try:
            self.assertTrue(srv.otomatik_isle, srv.otonom_hata)
            self.assertIsInstance(srv.otonom, otonom_isleyici.OtonomIsleyici)
            d = srv.otonom.durum()
            self.assertEqual(d["bekleyen"], 0)
            self.assertFalse(d["aktif"])
            self.assertIn(d["son_durum"], ("bekliyor", "bitti", "pasif"))
        finally:
            srv.server_close()
        self.assertFalse(srv.otonom._is.is_alive())

    def test_her_korpusun_isleyicisi_acilir(self):
        import toplama
        import otonom_isleyici
        (self.sp.parent / "ikinci" / "cleaned").mkdir(parents=True)
        SahteToplama, SahteOtonom = self._sahte_siniflar({})
        p = self._env()
        try:
            with mock.patch.object(toplama, "Toplama", SahteToplama), \
                    mock.patch.object(otonom_isleyici, "OtonomIsleyici", SahteOtonom):
                srv = kp.sunucu_kur(self.sp, "127.0.0.1", 0)
                try:
                    self.assertEqual(set(srv.otonomlar), {"bos-petek", "ikinci"})
                    srv._otonom_ekle(self.sp.parent / "ucuncu")
                    self.assertIn("ucuncu", srv.otonomlar)
                    srv.otonomlar["ikinci"].v = {"aktif": True}      # çalışan işleyici gösterilir
                    self.assertIs(srv.otonom, srv.otonomlar["ikinci"])
                finally:
                    srv.server_close()
        finally:
            p.stop()

    def test_durum_ucu_otonom_isleyiciyi_dondurur(self):
        import toplama
        import otonom_isleyici
        otonom_d = {"aktif": True, "son_durum": "suruyor", "asama": "grind", "bekleyen": 3,
                    "sorgu": "Mikroplastikler", "son_tur": None, "son_hata": None, "bekleme_sn": 0,
                    "adimlar": {"grind": None, "pack": None, "korpus": None}}
        kayit = {"durum": otonom_d}
        SahteToplama, SahteOtonom = self._sahte_siniflar(kayit)
        p = self._env()
        try:
            with mock.patch.object(toplama, "Toplama", SahteToplama), \
                    mock.patch.object(otonom_isleyici, "OtonomIsleyici", SahteOtonom):
                srv = kp.sunucu_kur(self.sp, "127.0.0.1", 0)
        finally:
            p.stop()
        th = threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        th.start()
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{srv.server_address[1]}/api/durum", timeout=15) as r:
                d = json.loads(r.read().decode("utf-8"))
            self.assertIn("otonom_isleyici", d)
            self.assertEqual(d["otonom_isleyici"], otonom_d)
        finally:
            srv.shutdown()
            srv.server_close()
            th.join(timeout=2)


class KuyrukGorselTestleri(unittest.TestCase):
    """Kuyruk işlenirken görselleştirme: aşama çipleri, ilerleme, öğe listesi."""

    def _space(self, tmp, calisiyor=True):
        sp = Path(tmp) / "petek"
        logs = sp / "outputs" / "logs"
        glog = "\n".join([
            "2026-12-28 10:00:00 [tur 2] intake: alindi: eski.pdf -> sources/raw/eski.pdf (sha256=eee)",
            "2026-12-28 10:00:01 [tur 3] intake: alindi: alpha.pdf -> sources/raw/alpha.pdf (sha256=aaa)",
            "2026-12-28 10:00:01 [tur 3] intake: alindi: beta.pdf -> sources/raw/beta.pdf (sha256=bbb)",
            "2026-12-28 10:00:01 [tur 3] intake: alindi: gamma.pdf -> sources/raw/gamma.pdf (sha256=ccc)",
        ])
        _yaz(logs / "grind.log", glog)
        st = {"cycle": 3, "current_stage": "convert", "pid": os.getpid() if calisiyor else 99999999,
              "updated_at": "2026-12-28T10:00:05",
              "stages": {"intake": {"ok": True, "note": "alinan=3"}, "verify": {"ok": True, "note": "tamam"}}}
        _yaz(logs / "grind_status.json", json.dumps(st))
        if calisiyor:
            _yaz(logs / "grind.lock", json.dumps({"pid": os.getpid()}))
        _yaz(sp / "cleaned" / "alpha" / "alpha.md", "<!-- s.1 -->\nA")
        return sp

    def test_islenenler_ve_ilerleme_calisirken(self):
        with tempfile.TemporaryDirectory() as t:
            sp = self._space(t, calisiyor=True)
            k = kp._kuyruk(sp)
            self.assertTrue(k["grinder_calisiyor"])
            self.assertEqual([x["slug"] for x in k["islenenler"]], ["alpha", "beta", "gamma"])  # eski tur (2) dışarıda
            self.assertEqual([x["durum"] for x in k["islenenler"]], ["bitti", "isleniyor", "sirada"])
            ip = k["ilerleme"]
            self.assertEqual((ip["toplam"], ip["bitti"], ip["yuzde"], ip["asama"]), (3, 1, 33.3, "convert"))
            self.assertTrue(ip["grinder_calisiyor"])
            self.assertEqual(ip["isleniyor"], "beta")
            self.assertEqual([a["ad"] for a in k["asamalar"]], ["intake", "verify", "convert"])
            self.assertEqual(k["asamalar"][2]["durum"], "calisiyor")
            self.assertIn("alpha", [x["slug"] for x in k["son_islenenler"]])

    def test_calismiyorken_atlandi(self):
        with tempfile.TemporaryDirectory() as t:
            sp = self._space(t, calisiyor=False)
            k = kp._kuyruk(sp)
            self.assertFalse(k["grinder_calisiyor"])
            self.assertEqual([x["durum"] for x in k["islenenler"]], ["bitti", "atlandi", "atlandi"])
            self.assertFalse(k["ilerleme"]["grinder_calisiyor"])
            self.assertIsNone(k["ilerleme"]["isleniyor"])

    def test_devam_turunda_onceki_intake_ogeleri_korunur(self):
        # Yarıda kalan turun devamı: yeni tur (4) intake'siz başlar; 26'lık liste önceki turdan gelmeli.
        with tempfile.TemporaryDirectory() as t:
            sp = self._space(t, calisiyor=True)
            st = {"cycle": 4, "current_stage": "convert", "pid": os.getpid(),
                  "updated_at": "2026-12-28T10:10:00", "stages": {"intake": {"ok": True}, "verify": {"ok": True}}}
            _yaz(sp / "outputs" / "logs" / "grind_status.json", json.dumps(st))
            _yaz(sp / "outputs" / "logs" / "grind.log",
                 (sp / "outputs" / "logs" / "grind.log").read_text(encoding="utf-8")
                 + "\n2026-12-28 10:10:00 [tur 4] verify: basliyor\n")
            k = kp._kuyruk(sp)
            self.assertEqual([x["slug"] for x in k["islenenler"]], ["alpha", "beta", "gamma"])
            self.assertEqual([x["durum"] for x in k["islenenler"]], ["bitti", "isleniyor", "sirada"])
            self.assertEqual(k["ilerleme"]["tur"], 3)
            self.assertEqual(k["ilerleme"]["toplam"], 3)
            self.assertEqual(k["ilerleme"]["yuzde"], 33.3)

    def test_eski_log_yoksa_bos_alanlar(self):
        with tempfile.TemporaryDirectory() as t:
            sp = Path(t) / "bos"
            (sp / "inbox").mkdir(parents=True)
            (sp / "outputs" / "logs").mkdir(parents=True)
            k = kp._kuyruk(sp)
            self.assertEqual(k["islenenler"], [])
            self.assertIsNone(k["ilerleme"])
            self.assertEqual(k["son_islenenler"], [])

    def test_html_ve_js_kuyruk_gorseli(self):
        h = kp.sayfa_html_uret("x")
        for parca in ("kuyrukAsama", "kuyrukIlerleme", "kuyrukBar", "kuyrukBarKutu", "kuyrukIslenenler", "kuyrukSon", "ky-asama", "ky-bar"):
            self.assertIn(parca, h)
        for parca in ("KY_ASAMA", "İşleniyor…", "isleniyor", "işleniyor: ", "Son işlenenler:"):
            self.assertIn(parca, h)


if __name__ == "__main__":
    unittest.main()

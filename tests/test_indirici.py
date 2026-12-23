# -*- coding: utf-8 -*-
"""KOVAN - kaynak indirici testleri (scripts/pdf_bul_ve_indir.py + scripts/kaynak_veri.py).

Yalniz stdlib + pypdf; ag YOK (yerel 127.0.0.1 HTTP sunucusu + elde uretilen kucuk PDF),
GPU/LLM YOK. Testler hedef klasoru KOVAN_GELEN_DIR ile gecici klasore yonlendirir;
D:\\kovan\\gelen'e dokunmaz.

Kosu (worktree kokunden):
  python -m unittest discover -s tests -p "test_indirici.py" -v

Kapsam:
  - kaynak_listesi.csv: 55 planli eser (5 kategori), toplam 16.687 sayfa, 6 elle satir,
    oncelik/kosul degerleri, benzersiz id/url, sema dogrulamasi
  - normal indirme -> gelen/<id>.pdf + CSV dogrulandi (sha256, sayfa, dosya_adi)
  - yanlis sayfa sayisi -> _red/<id>__sayfa-N-beklenen-M.pdf + basarisiz
  - %PDF olmayan govde -> _red + basarisiz; kimlik reddi -> _red + basarisiz
  - 403 -> elle, tek istek (retry yok), sonraki kosu dokunmaz
  - 404 -> basarisiz; 5xx -> sinirli retry (1 + tekrar)
  - .part surdurme: Range -> 206 ekleme; sunucu 200 derse bastan yazma
  - host basina en cok 2 eszamanli istek (ThreadingHTTPServer sayaci)
  - SHA ayni / ilk ~5 sayfa kelime Jaccard >= 0.9 -> kopya + _red
  - --kuru hicbir dosya/CSV/rapor yazmaz; --limit, --yalniz, --rapor, --gelen-dir
  - certifi: create_default_context(cafile=certifi.where()), CERT_REQUIRED, verify=False yok
  - mevcut hedef: sha uyumluysa atla; dogrulanabilir mevcut dosya yeniden indirilmeden kabul
"""
import contextlib
import csv
import hashlib
import http.server
import io
import json
import os
import re
import shutil
import ssl
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.parse
from pathlib import Path
from unittest import mock

RUNTIME = Path(__file__).resolve().parent.parent
SCRIPTS = RUNTIME / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import kaynak_veri as kv          # noqa: E402
import pdf_bul_ve_indir as ind    # noqa: E402
import pypdf                      # noqa: E402

K1 = "Uçuş dinamiği, aerodinamik ve sistem tanılama"
K2 = "Kontrol, optimizasyon ve MPC"
K3 = "Kestirim, navigasyon ve robotik"
K4 = "Döner kanat, İHA ve güdüm"
K5 = "FAA ve sistem mühendisliği"


# --------------------------------------------------------------------------- yardimcilar

def _pdf_kac(s):
    return s.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def pdf_uret(sayfalar, ek_yorum=b""):
    """Elde uretilmis gecerli, kucuk, metin cikarilabilir PDF baytlari (stdlib)."""
    nesneler = []

    def ekle(govde):
        nesneler.append(govde)
        return len(nesneler)

    ekle(b"")  # 1 Catalog
    ekle(b"")  # 2 Pages
    font = ekle(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>")
    cocuk = []
    for metin in sayfalar:
        parcalar = [b"BT", b"/F1 11 Tf", b"14 TL", b"72 730 Td"]
        for satir in str(metin).split("\n"):
            parcalar.append(b"(" + _pdf_kac(satir).encode("ascii", "replace") + b") Tj T*")
        parcalar.append(b"ET")
        akis = b"\n".join(parcalar) + b"\n"
        icerik = ekle(b"<< /Length " + str(len(akis)).encode() + b" >>\nstream\n" + akis + b"endstream")
        sayfa = ekle(("<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
                      "/Resources << /Font << /F1 %d 0 R >> >> /Contents %d 0 R >>" % (font, icerik)).encode())
        cocuk.append(sayfa)
    nesneler[0] = b"<< /Type /Catalog /Pages 2 0 R >>"
    nesneler[1] = ("<< /Type /Pages /Kids [%s] /Count %d >>" % (
        " ".join("%d 0 R" % k for k in cocuk), len(cocuk))).encode()
    cikti = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    if ek_yorum:
        cikti += b"%" + ek_yorum + b"\n"
    konumlar = [0]
    for i, g in enumerate(nesneler, 1):
        konumlar.append(len(cikti))
        cikti += ("%d 0 obj\n" % i).encode() + g + b"\nendobj\n"
    xref = len(cikti)
    cikti += ("xref\n0 %d\n" % (len(nesneler) + 1)).encode()
    cikti += b"0000000000 65535 f \n"
    for k in konumlar[1:]:
        cikti += ("%010d 00000 n \n" % k).encode()
    cikti += ("trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (
        len(nesneler) + 1, xref)).encode()
    return bytes(cikti)


def sha256(bayt):
    return hashlib.sha256(bayt).hexdigest()


def belge(ad):
    """'<ad> Kilavuzu' basligi + 'Ahmet <ad>' yazari tasiyan 3 sayfalik PDF."""
    return pdf_uret(["%s Kilavuzu\nAhmet %s" % (ad, ad), "Ikinci sayfa: %s notlari" % ad,
                     "Ucuncu sayfa: %s ozeti" % ad])


def satir(id_, url="", baslik="Kovan Deney Kilavuzu", yazar="Yilmaz", beklenen=3,
          oncelik="1", kosul="acik", durum="planlandi", kategori=K1, **ek):
    r = {k: "" for k in kv.KOLONLAR}
    r.update({"id": id_, "kategori": kategori, "baslik": baslik, "yazar": yazar, "url": url,
              "beklenen_sayfa": str(beklenen), "oncelik": oncelik, "kosul": kosul, "durum": durum})
    r.update(ek)
    return r


def kuyruk_yaz(yol, satirlar):
    with open(yol, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=kv.KOLONLAR, lineterminator="\n")
        w.writeheader()
        w.writerows(satirlar)


def kuyruk_oku(yol):
    return {r["id"]: r for r in kv.oku(yol)}


class Sunucu:
    """Yerel ThreadingHTTPServer: yol -> govde/durum/range; eszamanli istek sayaci."""

    def __init__(self):
        self.durum = {}         # yol -> http kodu (yoksa govde varsa 200, yoksa 404)
        self.govde = {}         # yol -> bytes
        self.range_destek = {}  # yol -> bool (True: Range'e 206)
        self.esik_bekle = 0.0   # aktif>=2 olunca olayi bekle (sn); 0 = bekleme yok
        self.yanit_bekle = 0.0  # yanit oncesi ek bekleme (sn)
        self.istekler = []      # [{"yol","host","range"}]
        self.aktif = 0
        self.aktif_max = 0
        self.host_aktif = {}
        self.host_max = {}
        self.olay = threading.Event()
        self._kilit = threading.Lock()
        self.httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), self._sinif())
        self.httpd.sahip = self
        self.port = self.httpd.server_address[1]
        self.thread = threading.Thread(target=self.httpd.serve_forever,
                                       kwargs={"poll_interval": 0.02}, daemon=True)
        self.thread.start()

    def url(self, yol, host="127.0.0.1"):
        return "http://%s:%d%s" % (host, self.port, yol)

    def koy(self, yol, govde, range_destek=True):
        self.govde[yol] = govde
        self.range_destek[yol] = range_destek
        self.durum.pop(yol, None)

    def istek_sayisi(self, yol=None):
        with self._kilit:
            return len([x for x in self.istekler if yol is None or x["yol"] == yol])

    def istekler_yol(self, yol):
        with self._kilit:
            return [dict(x) for x in self.istekler if x["yol"] == yol]

    def durdur(self):
        self.httpd.shutdown()
        self.httpd.server_close()

    def _sinif(self):
        sahip = self

        class Isleyici(http.server.BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *a):
                pass

            def do_GET(self):
                yol = urllib.parse.urlsplit(self.path).path
                host = self.headers.get("Host", "").split(":")[0]
                with sahip._kilit:
                    sahip.istekler.append({"yol": yol, "host": host,
                                           "range": self.headers.get("Range")})
                    sahip.aktif += 1
                    sahip.aktif_max = max(sahip.aktif_max, sahip.aktif)
                    sahip.host_aktif[host] = sahip.host_aktif.get(host, 0) + 1
                    sahip.host_max[host] = max(sahip.host_max.get(host, 0), sahip.host_aktif[host])
                    if sahip.aktif >= 2:
                        sahip.olay.set()
                try:
                    if sahip.esik_bekle:
                        sahip.olay.wait(timeout=sahip.esik_bekle)
                    if sahip.yanit_bekle:
                        time.sleep(sahip.yanit_bekle)
                    govde = sahip.govde.get(yol, b"")
                    kod = sahip.durum.get(yol, 200 if yol in sahip.govde else 404)
                    rng = self.headers.get("Range")
                    if kod == 200 and rng and sahip.range_destek.get(yol) and govde.startswith(b"%PDF-"):
                        m = re.match(r"bytes=(\d+)-$", rng.strip())
                        n = int(m.group(1)) if m else -1
                        if 0 < n < len(govde):
                            parca = govde[n:]
                            self.send_response(206)
                            self.send_header("Content-Type", "application/pdf")
                            self.send_header("Content-Range", "bytes %d-%d/%d" % (n, len(govde) - 1, len(govde)))
                            self.send_header("Content-Length", str(len(parca)))
                            self.send_header("Accept-Ranges", "bytes")
                            self.send_header("Connection", "close")
                            self.end_headers()
                            self.wfile.write(parca)
                            self.wfile.flush()
                            return
                    if kod == 200:
                        govde = govde or b""
                    else:
                        govde = govde or b"hata"
                    self.send_response(kod)
                    self.send_header("Content-Type", "application/pdf" if kod == 200 else "text/plain")
                    self.send_header("Content-Length", str(len(govde)))
                    if sahip.range_destek.get(yol):
                        self.send_header("Accept-Ranges", "bytes")
                    self.send_header("Connection", "close")
                    self.end_headers()
                    self.wfile.write(govde)
                    self.wfile.flush()
                except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                    pass
                finally:
                    with sahip._kilit:
                        sahip.aktif -= 1
                        sahip.host_aktif[host] = max(0, sahip.host_aktif.get(host, 1) - 1)

        return Isleyici


# --------------------------------------------------------------------------- kaynak veri

class TestKaynakVeri(unittest.TestCase):

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="kovan_kv_"))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_soyadlar_ve_norm(self):
        self.assertEqual(kv.soyadlar("Maine ve Iliff"), ["maine", "iliff"])
        self.assertEqual(kv.soyadlar("Boyd vd."), ["boyd"])
        self.assertEqual(kv.soyadlar("Åström ve Murray"), ["astrom", "murray"])
        self.assertEqual(kv.soyadlar("Särkkä ve Solin"), ["sarkka", "solin"])
        self.assertEqual(kv.soyadlar("Boyd ve Vandenberghe"), ["boyd", "vandenberghe"])
        self.assertEqual(kv.soyadlar("Heffley ve Mnich"), ["heffley", "mnich"])
        self.assertEqual(kv.soyadlar(""), [])
        # pypdf'in "S¨arkk¨a", "Ba¸sar", "Sol`a" gibi bozuk cikislari da eslesir
        for metin, ara in (("Simo S¨arkk¨a", "sarkka"), ("Tamer Ba¸sar", "basar"), ("Joan Sol`a", "sola")):
            tok = kv.norm_tokenler(metin)
            self.assertIn(ara, kv.norm_birlesik(tok))

    def test_basit_kimlik_karari(self):
        k = kv.basit_kimlik_karari
        metin = "Kovan Deney Kilavuzu\nAhmet Yilmaz\nikinci sayfa"
        self.assertEqual(k("Kovan Deney Kilavuzu", "Yilmaz", metin), "dogrulandi")
        self.assertEqual(k("Kovan Deney Kilavuzu", "Yilmaz", "Baska Bir Belge\nQwerty Zxcv"), "reddedildi")
        # yazar var, baslik zayif -> insan-baksin
        self.assertEqual(k("Kovan Deney Kilavuzu", "Yilmaz", "Yilmaz bir seyler yazmis"), "insan-baksin")
        # ilk 3 sayfada yok, genis pencerede (4-8) var -> dogrulandi
        ilk3 = "Baska bir onsoz\nikinci sayfa\nucuncu sayfa"
        genis = ilk3 + "\nKovan Deney Kilavuzu Ahmet Yilmaz"
        self.assertEqual(k("Kovan Deney Kilavuzu", "Yilmaz", ilk3), "reddedildi")
        self.assertEqual(k("Kovan Deney Kilavuzu", "Yilmaz", ilk3, genis), "dogrulandi")
        # yazarsiz eser: baslik yeter
        self.assertEqual(k("Optimal Learning Robots", "", "Optimal Learning Robots notes"), "dogrulandi")
        self.assertEqual(k("Optimal Learning Robots", "", "tamamen ilgisiz metin"), "reddedildi")

    def test_jaccard(self):
        a = kv.kelime_kumesi("bir iki uc dort bes")
        b = kv.kelime_kumesi("bir iki uc dort bes")
        c = kv.kelime_kumesi("alti yedi sekiz")
        self.assertEqual(kv.jaccard(a, b), 1.0)
        self.assertEqual(kv.jaccard(a, c), 0.0)
        self.assertAlmostEqual(kv.jaccard(a, kv.kelime_kumesi("bir iki uc dort bes alti yedi sekiz")), 5 / 8)

    def test_liste_dogrulama_hatalari(self):
        iyi = satir("a", url="http://ornek.test/a.pdf")
        self.assertEqual(kv.satir_dogrula(iyi), [])
        self.assertEqual(kv.kuyruk_dogrula([iyi]), [])
        # ayni id
        h = kv.kuyruk_dogrula([iyi, satir("a", url="http://ornek.test/b.pdf")])
        self.assertTrue(any("id" in x for x in h), h)
        # ayni url
        h = kv.kuyruk_dogrula([iyi, satir("b", url="http://ornek.test/a.pdf")])
        self.assertTrue(any("url" in x for x in h), h)
        # gecersiz kosul / oncelik / sayfa / id / sema
        kotu_kosul = satir("b", url="http://ornek.test/b.pdf", kosul="serbest")
        self.assertTrue(kv.satir_dogrula(kotu_kosul))
        kotu_oncelik = satir("b", url="http://ornek.test/b.pdf", oncelik="3")
        self.assertTrue(kv.satir_dogrula(kotu_oncelik))
        kotu_sayfa = satir("b", url="http://ornek.test/b.pdf", beklenen="0")
        self.assertTrue(kv.satir_dogrula(kotu_sayfa))
        kotu_id = satir("../kacis", url="http://ornek.test/b.pdf")
        self.assertTrue(kv.satir_dogrula(kotu_id))
        kotu_url = satir("b", url="file:///C:/gizli.pdf")
        self.assertTrue(kv.satir_dogrula(kotu_url))
        # planli satirda url zorunlu; elle satirinda degil
        self.assertTrue(kv.satir_dogrula(satir("b", url="")))
        elle = satir("elle-x", url="", kategori="elle", durum="elle", oncelik="", beklenen="")
        self.assertEqual(kv.satir_dogrula(elle), [])
        # dogrulandi satirinda sha/sayfa/dosya zorunlu
        eksik = satir("b", url="http://ornek.test/b.pdf", durum="dogrulandi")
        hata = kv.satir_dogrula(eksik)
        self.assertEqual(len(hata), 3, hata)

    def test_atomik_yazim_ve_oku(self):
        yol = self.tmp / "k.csv"
        rows = [satir("a", url="http://ornek.test/a.pdf"),
                satir("elle-x", url="", kategori="elle", durum="elle", oncelik="", beklenen="",
                      not_="elle: DTIC 403")]
        rows[1]["not"] = rows[1].pop("not_")
        kv.yaz_atomik(yol, rows)
        geri = kv.oku(yol)
        self.assertEqual(geri, rows)
        self.assertEqual([p.name for p in self.tmp.iterdir()], ["k.csv"])

    def test_atomik_yazim_gecici_kilit_retry(self):
        """Windows: antivirüs/dizinleyici kaynak_listesi.csv'yi kisa sure kilitleyebilir."""
        yol = self.tmp / "k.csv"
        rows = [satir("a", url="http://ornek.test/a.pdf")]
        gercek = os.replace
        cagri = {"n": 0}

        def sahte(src, dst):
            cagri["n"] += 1
            if cagri["n"] <= 2:
                raise PermissionError(13, "geçici kilit", dst)
            return gercek(src, dst)

        with mock.patch.object(kv.os, "replace", side_effect=sahte):
            kv.yaz_atomik(yol, rows, araliklar=(0, 0, 0))
        self.assertEqual(cagri["n"], 3)
        self.assertEqual(kv.oku(yol), rows)
        self.assertEqual(sorted(p.name for p in self.tmp.iterdir()), ["k.csv"])
        # kalici kilit: denemeler bitince hata yukari gider, gecici dosya birakilmaz
        with mock.patch.object(kv.os, "replace", side_effect=PermissionError(13, "hep kilit", "x")) as sahte2:
            with self.assertRaises(PermissionError):
                kv.yaz_atomik(yol, rows, araliklar=(0, 0, 0))
        self.assertEqual(sahte2.call_count, 3)
        self.assertEqual(sorted(p.name for p in self.tmp.iterdir()), ["k.csv"])

    def test_repo_kaynak_listesi_csv(self):
        """Plan tablolari: 55 planli eser (12+14+14+7+8), 16.687 sayfa, 6 elle satir."""
        yol = RUNTIME / "kaynak_listesi.csv"
        self.assertTrue(yol.is_file(), "kaynak_listesi.csv yok: %s" % yol)
        with open(yol, newline="", encoding="utf-8") as f:
            baslik = next(csv.reader(f))
        self.assertEqual(baslik, kv.KOLONLAR)
        rows = kv.oku(yol)
        self.assertEqual(len(rows), 61)
        self.assertEqual(kv.kuyruk_dogrula(rows), [])
        planli = [r for r in rows if r["kategori"] != "elle"]
        elle = [r for r in rows if r["kategori"] == "elle"]
        self.assertEqual(len(planli), 55)
        self.assertEqual(len(elle), 6)
        sayim = {}
        for r in planli:
            sayim[r["kategori"]] = sayim.get(r["kategori"], 0) + 1
        self.assertEqual(sayim, {K1: 12, K2: 14, K3: 14, K4: 7, K5: 8})
        self.assertEqual(sum(int(r["beklenen_sayfa"]) for r in planli), 16687)
        self.assertTrue(all(r["oncelik"] in ("1", "2") for r in planli))
        self.assertTrue(all(r["kosul"] in ("acik", "kisisel", "belirsiz") for r in rows))
        for r in elle:
            self.assertEqual(r["durum"], "elle")
            self.assertTrue(r["not"].startswith("elle:"), r)
        # kosul eslemesi: NASA/FAA/CC BY 4.0/CC BY -> acik; Kisisel -> kisisel; Belirsiz -> belirsiz
        kosul = {r["id"]: r["kosul"] for r in planli}
        self.assertEqual([k for k, v in kosul.items() if v == "acik"].__len__(), 26)
        self.assertEqual([k for k, v in kosul.items() if v == "kisisel"].__len__(), 12)
        self.assertEqual([k for k, v in kosul.items() if v == "belirsiz"].__len__(), 17)
        self.assertEqual(kosul["faa-phak"], "acik")
        self.assertEqual(kosul["talay"], "acik")
        self.assertEqual(kosul["marchman"], "acik")
        self.assertEqual(kosul["ruijgrok"], "acik")
        self.assertEqual(kosul["fbs2e"], "kisisel")
        self.assertEqual(kosul["mdo"], "kisisel")
        self.assertEqual(kosul["caughey"], "belirsiz")
        self.assertEqual(kosul["dft"], "belirsiz")
        # oncelik dagilimi 41 x 1, 14 x 2
        self.assertEqual(sum(r["oncelik"] == "1" for r in planli), 41)
        self.assertEqual(sum(r["oncelik"] == "2" for r in planli), 14)
        # dogrulanmis satirlarda sha/sayfa/dosya tutarli
        for r in planli:
            if r["durum"] == "dogrulandi":
                self.assertEqual(r["sayfa"], r["beklenen_sayfa"], r["id"])
                self.assertRegex(r["sha256"], r"^[0-9a-f]{64}$")
                self.assertEqual(r["dosya_adi"], r["id"] + ".pdf")


# --------------------------------------------------------------------------- indirici

class IndiriciTemel(unittest.TestCase):
    """Gecici gelen klasoru (KOVAN_GELEN_DIR) + yerel sunucu."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="kovan_ind_"))
        self.gelen = self.tmp / "gelen"
        self.kuyruk = self.tmp / "kuyruk.csv"
        self._env = mock.patch.dict(os.environ, {"KOVAN_GELEN_DIR": str(self.gelen)})
        self._env.start()

    def tearDown(self):
        self._env.stop()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def sunucu(self):
        s = Sunucu()
        self.addCleanup(s.durdur)
        return s

    def kos(self, **kw):
        kw.setdefault("isci", 1)
        kw.setdefault("bekleme", 0)
        kw.setdefault("yazdir", False)
        return ind.calistir(kuyruk=self.kuyruk, **kw)

    def oku(self):
        return kuyruk_oku(self.kuyruk)

    def red_dosyalari(self):
        d = self.gelen / "_red"
        return sorted(p.name for p in d.iterdir()) if d.is_dir() else []


class TestTemelAkis(IndiriciTemel):

    def test_normal_indirme_dogrulama(self):
        s = self.sunucu()
        pdf = pdf_uret(["Kovan Deney Kilavuzu\nAhmet Yilmaz", "Ikinci sayfa", "Ucuncu sayfa"])
        s.koy("/a.pdf", pdf)
        kuyruk_yaz(self.kuyruk, [satir("alfa", url=s.url("/a.pdf"))])
        rapor = self.kos()
        hedef = self.gelen / "alfa.pdf"
        self.assertTrue(hedef.is_file())
        self.assertEqual(hedef.read_bytes(), pdf)
        self.assertFalse((self.gelen / "alfa.part").exists())
        r = self.oku()["alfa"]
        self.assertEqual(r["durum"], "dogrulandi")
        self.assertEqual(r["sha256"], sha256(pdf))
        self.assertEqual(r["sayfa"], "3")
        self.assertEqual(r["dosya_adi"], "alfa.pdf")
        self.assertEqual(self.red_dosyalari(), [])
        self.assertEqual(s.istek_sayisi(), 1)
        self.assertIsNone(s.istekler_yol("/a.pdf")[0]["range"])
        self.assertEqual(rapor["ozet"]["indirilen"], 1)
        self.assertEqual(rapor["ozet"]["atlanan"], 0)

    def test_mevcut_hedef_sha_uyumluysa_atlanir(self):
        s = self.sunucu()
        pdf = pdf_uret(["Kovan Deney Kilavuzu\nAhmet Yilmaz", "Ikinci sayfa", "Ucuncu sayfa"])
        s.koy("/a.pdf", pdf)
        self.gelen.mkdir(parents=True)
        (self.gelen / "alfa.pdf").write_bytes(pdf)
        kuyruk_yaz(self.kuyruk, [satir("alfa", url=s.url("/a.pdf"), durum="dogrulandi",
                                       sha256=sha256(pdf), sayfa="3", dosya_adi="alfa.pdf")])
        # normal kosu: planlandi yok -> hicbir sey yapilmaz
        bos = self.kos()
        self.assertEqual(s.istek_sayisi(), 0)
        self.assertEqual(bos["sonuclar"], [])
        # acik istekle (--yalniz): sha uyumlu -> atlanir, istek yok
        rapor = self.kos(yalniz="alfa")
        self.assertEqual(s.istek_sayisi(), 0)
        r = self.oku()["alfa"]
        self.assertEqual(r["durum"], "dogrulandi")
        self.assertEqual(r["sha256"], sha256(pdf))
        self.assertEqual(rapor["ozet"]["atlanan"], 1)
        self.assertEqual(rapor["sonuclar"][0]["islem"], "atlandi")

    def test_mevcut_dosya_yeniden_indirilmeden_dogrulanir(self):
        s = self.sunucu()
        pdf = pdf_uret(["Kovan Deney Kilavuzu\nAhmet Yilmaz", "Ikinci sayfa", "Ucuncu sayfa"])
        s.koy("/a.pdf", pdf)
        self.gelen.mkdir(parents=True)
        (self.gelen / "alfa.pdf").write_bytes(pdf)
        kuyruk_yaz(self.kuyruk, [satir("alfa", url=s.url("/a.pdf"))])
        rapor = self.kos()
        self.assertEqual(s.istek_sayisi(), 0)
        r = self.oku()["alfa"]
        self.assertEqual(r["durum"], "dogrulandi")
        self.assertEqual(r["sha256"], sha256(pdf))
        self.assertEqual(r["sayfa"], "3")
        self.assertEqual(r["dosya_adi"], "alfa.pdf")
        self.assertEqual(rapor["sonuclar"][0]["islem"], "mevcut-dogrulandi")

    def test_yanlis_sayfa_sayisi_red(self):
        s = self.sunucu()
        pdf = pdf_uret(["Kovan Deney Kilavuzu\nAhmet Yilmaz", "Ikinci sayfa"])  # 2 sayfa
        s.koy("/a.pdf", pdf)
        kuyruk_yaz(self.kuyruk, [satir("alfa", url=s.url("/a.pdf"), beklenen=5)])
        rapor = self.kos()
        self.assertFalse((self.gelen / "alfa.pdf").exists())
        red = self.gelen / "_red" / "alfa__sayfa-2-beklenen-5.pdf"
        self.assertTrue(red.is_file(), self.red_dosyalari())
        self.assertEqual(red.read_bytes(), pdf)
        r = self.oku()["alfa"]
        self.assertEqual(r["durum"], "basarisiz")
        self.assertEqual(r["sha256"], "")
        self.assertEqual(r["sayfa"], "")
        self.assertEqual(r["dosya_adi"], "")
        self.assertIn("2", r["not"])
        self.assertIn("5", r["not"])
        self.assertEqual(rapor["ozet"]["basarisiz"], 1)

    def test_pdf_degil_red(self):
        s = self.sunucu()
        s.koy("/a.pdf", b"<html><body>bu bir PDF degil</body></html>")
        kuyruk_yaz(self.kuyruk, [satir("alfa", url=s.url("/a.pdf"))])
        self.kos()
        self.assertFalse((self.gelen / "alfa.pdf").exists())
        red = self.gelen / "_red" / "alfa__pdf-degil.pdf"
        self.assertTrue(red.is_file(), self.red_dosyalari())
        self.assertEqual(red.read_bytes(), b"<html><body>bu bir PDF degil</body></html>")
        r = self.oku()["alfa"]
        self.assertEqual(r["durum"], "basarisiz")
        self.assertIn("PDF", r["not"])

    def test_kimlik_reddedilir(self):
        s = self.sunucu()
        # 3 sayfa, dogru sayfa sayisi; ama baslik/yazar tamamen baska
        pdf = pdf_uret(["Baska Bir Belge\nQwerty Zxcv", "Ikinci sayfa", "Ucuncu sayfa"])
        s.koy("/a.pdf", pdf)
        kuyruk_yaz(self.kuyruk, [satir("alfa", url=s.url("/a.pdf"))])
        self.kos()
        self.assertFalse((self.gelen / "alfa.pdf").exists())
        red = self.gelen / "_red" / "alfa__kimlik-reddedildi.pdf"
        self.assertTrue(red.is_file(), self.red_dosyalari())
        r = self.oku()["alfa"]
        self.assertEqual(r["durum"], "basarisiz")
        self.assertIn("kimlik", r["not"].lower())
        self.assertIn("reddedildi", r["not"].lower())

    def test_403_elle_tek_istek_ve_sonraki_kosu_dokunmaz(self):
        s = self.sunucu()
        s.durum["/a.pdf"] = 403
        kuyruk_yaz(self.kuyruk, [satir("alfa", url=s.url("/a.pdf"))])
        rapor = self.kos()
        self.assertEqual(s.istek_sayisi("/a.pdf"), 1)  # 403 zorlanmaz, retry yok
        r = self.oku()["alfa"]
        self.assertEqual(r["durum"], "elle")
        self.assertIn("403", r["not"])
        self.assertFalse((self.gelen / "alfa.pdf").exists())
        self.assertEqual(rapor["ozet"]["elle"], 1)
        # ikinci normal kosu: elle satirina dokunmaz (istek 0)
        rapor2 = self.kos()
        self.assertEqual(s.istek_sayisi("/a.pdf"), 1)
        self.assertEqual(rapor2["sonuclar"], [])
        self.assertEqual(self.oku()["alfa"]["durum"], "elle")

    def test_404_basarisiz_ve_410_basarisiz(self):
        s = self.sunucu()
        s.durum["/a.pdf"] = 404
        s.durum["/b.pdf"] = 410
        kuyruk_yaz(self.kuyruk, [satir("alfa", url=s.url("/a.pdf")),
                                 satir("beta", baslik="Beta Kilavuzu", yazar="Ahmet Beta",
                                       url=s.url("/b.pdf"))])
        rapor = self.kos(isci=2)
        self.assertEqual(s.istek_sayisi("/a.pdf"), 1)
        self.assertEqual(s.istek_sayisi("/b.pdf"), 1)
        rows = self.oku()
        self.assertEqual(rows["alfa"]["durum"], "basarisiz")
        self.assertIn("404", rows["alfa"]["not"])
        self.assertEqual(rows["beta"]["durum"], "basarisiz")
        self.assertIn("410", rows["beta"]["not"])
        self.assertEqual(rapor["ozet"]["basarisiz"], 2)
        # normal kosu basarisizlari yeniden denemez
        self.kos()
        self.assertEqual(s.istek_sayisi(), 2)

    def test_5xx_sinirli_retry(self):
        s = self.sunucu()
        pdf = pdf_uret(["Kovan Deney Kilavuzu\nAhmet Yilmaz", "Ikinci sayfa", "Ucuncu sayfa"])
        s.koy("/a.pdf", pdf)
        s.durum["/a.pdf"] = 503  # once 503: kod 503 ise govde yerine hata gonderilir
        kuyruk_yaz(self.kuyruk, [satir("alfa", url=s.url("/a.pdf"))])
        # 1) hep 503 -> 1 + tekrar = 3 deneme, basarisiz
        rapor = self.kos(tekrar=2)
        self.assertEqual(s.istek_sayisi("/a.pdf"), 3)
        self.assertEqual(self.oku()["alfa"]["durum"], "basarisiz")
        self.assertIn("503", self.oku()["alfa"]["not"])
        self.assertEqual(rapor["ozet"]["basarisiz"], 1)
        # 2) ilk istek 503, sonra 200 -> ikinci denemede basarili
        s2 = self.sunucu()
        s2.koy("/b.pdf", pdf)
        s2.durum["/b.pdf"] = 503
        kuyruk_yaz(self.kuyruk, [satir("beta", url=s2.url("/b.pdf"))])
        # sunucu davranisini ilk istekten sonra duzelt
        def duzelt():
            while s2.istek_sayisi("/b.pdf") < 1:
                time.sleep(0.005)
            s2.durum.pop("/b.pdf", None)
        t = threading.Thread(target=duzelt, daemon=True)
        t.start()
        # yaris olmasin: ilk 503'ten sonra durum silinecek; bekleme 0 oldugundan
        # istemci hemen tekrar dener -> durum silinmis olmali; garanti icin bekleme 0.05
        rapor2 = self.kos(tekrar=2, bekleme=0.05)
        t.join(timeout=2)
        self.assertEqual(rapor2["ozet"]["indirilen"], 1, rapor2)
        self.assertEqual(self.oku()["beta"]["durum"], "dogrulandi")

    def test_surdurme_206(self):
        s = self.sunucu()
        pdf = pdf_uret(["Kovan Deney Kilavuzu\nAhmet Yilmaz", "Ikinci sayfa", "Ucuncu sayfa"])
        yarim = len(pdf) // 2
        self.gelen.mkdir(parents=True)
        (self.gelen / "alfa.part").write_bytes(pdf[:yarim])
        s.koy("/a.pdf", pdf, range_destek=True)
        kuyruk_yaz(self.kuyruk, [satir("alfa", url=s.url("/a.pdf"))])
        self.kos()
        hedef = self.gelen / "alfa.pdf"
        self.assertTrue(hedef.is_file())
        self.assertEqual(hedef.read_bytes(), pdf)
        self.assertFalse((self.gelen / "alfa.part").exists())
        istek = s.istekler_yol("/a.pdf")
        self.assertEqual(len(istek), 1)
        self.assertEqual(istek[0]["range"], "bytes=%d-" % yarim)
        r = self.oku()["alfa"]
        self.assertEqual(r["durum"], "dogrulandi")
        self.assertEqual(r["sha256"], sha256(pdf))
        self.assertEqual(r["sayfa"], "3")

    def test_surdurme_sunucu_200_derse_bastan_yazar(self):
        s = self.sunucu()
        pdf = pdf_uret(["Kovan Deney Kilavuzu\nAhmet Yilmaz", "Ikinci sayfa", "Ucuncu sayfa"])
        yarim = len(pdf) // 2
        self.gelen.mkdir(parents=True)
        (self.gelen / "alfa.part").write_bytes(pdf[:yarim])
        s.koy("/a.pdf", pdf, range_destek=False)  # Range'i yok sayar -> 200 tam govde
        kuyruk_yaz(self.kuyruk, [satir("alfa", url=s.url("/a.pdf"))])
        self.kos()
        hedef = self.gelen / "alfa.pdf"
        self.assertTrue(hedef.is_file())
        self.assertEqual(hedef.read_bytes(), pdf)  # yarim + tam DEGIL, bastan yazildi
        self.assertEqual(len(hedef.read_bytes()), len(pdf))
        istek = s.istekler_yol("/a.pdf")
        self.assertEqual(len(istek), 1)
        self.assertEqual(istek[0]["range"], "bytes=%d-" % yarim)
        self.assertEqual(self.oku()["alfa"]["durum"], "dogrulandi")
        self.assertEqual(self.oku()["alfa"]["sha256"], sha256(pdf))

    def test_host_basina_en_cok_iki_eszamanli_istek(self):
        s = self.sunucu()
        s.esik_bekle = 0.5
        s.yanit_bekle = 0.08
        rows = []
        for i in range(5):
            ad = ["Alfa", "Beta", "Gama", "Delta", "Epsilon"][i]
            rid = "h%d" % i
            s.koy("/%s.pdf" % rid, belge(ad))
            rows.append(satir(rid, url=s.url("/%s.pdf" % rid), baslik="%s Kilavuzu" % ad, yazar="Ahmet %s" % ad))
        kuyruk_yaz(self.kuyruk, rows)
        rapor = self.kos(isci=5, zaman_asimi=20)
        self.assertEqual(rapor["ozet"]["indirilen"], 5, rapor)
        self.assertLessEqual(s.aktif_max, 2, "ayni hosta 2'den fazla eszamanli istek: %d" % s.aktif_max)
        self.assertEqual(s.aktif_max, 2, "eszamanli 2 istek bekleniyordu (kapi calismiyor olabilir)")
        self.assertTrue(all(r["durum"] == "dogrulandi" for r in self.oku().values()))

    def test_host_kapisi_farkli_hostlar_bagimsiz(self):
        kapi = ind.HostKapisi(2)
        a = kapi.semafor("a.example")
        self.assertTrue(a.acquire(blocking=False))
        self.assertTrue(a.acquire(blocking=False))
        self.assertFalse(a.acquire(blocking=False))  # 3. istek ayni hostta bekler
        b = kapi.semafor("b.example")
        self.assertTrue(b.acquire(blocking=False))   # farkli host bagimsiz
        self.assertTrue(b.acquire(blocking=False))
        self.assertFalse(b.acquire(blocking=False))
        a.release()
        self.assertTrue(a.acquire(blocking=False))
        a.release()
        a.release()
        b.release()
        b.release()

    def test_sha_kopya(self):
        s = self.sunucu()
        pdf = pdf_uret(["Kovan Deney Kilavuzu\nAhmet Yilmaz", "Ikinci sayfa", "Ucuncu sayfa"])
        s.koy("/a.pdf", pdf)
        s.koy("/b.pdf", pdf)  # ayni baytlar, farkli adres
        kuyruk_yaz(self.kuyruk, [satir("birinci", url=s.url("/a.pdf")),
                                 satir("ikinci", url=s.url("/b.pdf"))])
        rapor = self.kos(isci=1)
        rows = self.oku()
        self.assertEqual(rows["birinci"]["durum"], "dogrulandi")
        self.assertEqual(rows["ikinci"]["durum"], "kopya")
        self.assertIn("birinci", rows["ikinci"]["not"])
        self.assertIn("sha", rows["ikinci"]["not"].lower())
        self.assertFalse((self.gelen / "ikinci.pdf").exists())
        red = self.gelen / "_red" / "ikinci__kopya-birinci.pdf"
        self.assertTrue(red.is_file(), self.red_dosyalari())
        self.assertEqual(red.read_bytes(), pdf)
        self.assertEqual(rapor["ozet"]["kopya"], 1)
        self.assertEqual(rapor["ozet"]["indirilen"], 1)

    def test_metin_jaccard_kopya(self):
        s = self.sunucu()
        sayfalar = ["Kovan Deney Kilavuzu\nAhmet Yilmaz", "Ikinci sayfa", "Ucuncu sayfa", "Dorduncu sayfa"]
        pdf_a = pdf_uret(sayfalar)
        pdf_b = pdf_uret(sayfalar, ek_yorum=b"ikinci kopya farkli sha")  # farkli bayt, ayni metin
        self.assertNotEqual(sha256(pdf_a), sha256(pdf_b))
        s.koy("/a.pdf", pdf_a)
        s.koy("/b.pdf", pdf_b)
        kuyruk_yaz(self.kuyruk, [satir("birinci", url=s.url("/a.pdf"), beklenen=4),
                                 satir("ikinci", url=s.url("/b.pdf"), beklenen=4)])
        rapor = self.kos(isci=1)
        rows = self.oku()
        self.assertEqual(rows["birinci"]["durum"], "dogrulandi")
        self.assertEqual(rows["ikinci"]["durum"], "kopya")
        self.assertIn("birinci", rows["ikinci"]["not"])
        self.assertIn("metin", rows["ikinci"]["not"].lower())
        self.assertFalse((self.gelen / "ikinci.pdf").exists())
        self.assertIn("ikinci__kopya-birinci.pdf", self.red_dosyalari())
        self.assertEqual(rapor["ozet"]["kopya"], 1)


    def test_ayni_onsoz_farkli_govde_kopya_degil(self):
        """Ayni serinin iki cildi (orn. ESA GNSS cilt 1 ve 2) ilk 5 sayfada ayni onsozu
        tasiyabilir; govde sayfalari farkliysa kopya SAYILMAZ (parmak izi govdeden de
        ornek sayfa alir)."""
        s = self.sunucu()
        onsoz = ["Kovan Deney Serisi\nAhmet Yilmaz"] + ["ortak onsoz metni burada yer alir kovan deney serisi"] * 4
        a_pdf = pdf_uret(onsoz + ["alfa%d icerik%d ozel%d not%d veri%d satir%d" % ((p,) * 6) for p in range(5, 12)])
        b_pdf = pdf_uret(onsoz + ["beta%d icerik%d ozel%d not%d veri%d satir%d" % ((p,) * 6) for p in range(5, 12)])
        s.koy("/c1.pdf", a_pdf)
        s.koy("/c2.pdf", b_pdf)
        kuyruk_yaz(self.kuyruk, [
            satir("cilt1", url=s.url("/c1.pdf"), baslik="Kovan Deney Serisi", yazar="Ahmet Yilmaz", beklenen=12),
            satir("cilt2", url=s.url("/c2.pdf"), baslik="Kovan Deney Serisi", yazar="Ahmet Yilmaz", beklenen=12),
        ])
        rapor = self.kos(isci=1)
        rows = self.oku()
        self.assertEqual(rows["cilt1"]["durum"], "dogrulandi")
        self.assertEqual(rows["cilt2"]["durum"], "dogrulandi", rows["cilt2"]["not"])
        self.assertEqual(rapor["ozet"]["kopya"], 0)
        self.assertEqual(self.red_dosyalari(), [])


class TestSecimKuruRapor(IndiriciTemel):

    def _uc_satir(self):
        s = self.sunucu()
        rows = []
        for ad, rid in (("Alfa", "a"), ("Beta", "b"), ("Gama", "c")):
            s.koy("/%s.pdf" % rid, belge(ad))
            rows.append(satir(rid, url=s.url("/%s.pdf" % rid), baslik="%s Kilavuzu" % ad,
                              yazar="Ahmet %s" % ad))
        kuyruk_yaz(self.kuyruk, rows)
        return s, rows

    def test_limit(self):
        s, _ = self._uc_satir()
        rapor = self.kos(limit=1)
        rows = self.oku()
        self.assertEqual(rows["a"]["durum"], "dogrulandi")
        self.assertEqual(rows["b"]["durum"], "planlandi")
        self.assertEqual(rows["c"]["durum"], "planlandi")
        self.assertEqual(s.istek_sayisi(), 1)
        self.assertEqual(rapor["ozet"]["indirilen"], 1)
        # ikinci kosu limit=1 -> siradaki planlandi (b)
        self.kos(limit=1)
        rows = self.oku()
        self.assertEqual(rows["b"]["durum"], "dogrulandi")
        self.assertEqual(rows["c"]["durum"], "planlandi")
        self.assertEqual(s.istek_sayisi(), 2)

    def test_yalniz(self):
        s, _ = self._uc_satir()
        self.kos(yalniz="c")
        rows = self.oku()
        self.assertEqual(rows["c"]["durum"], "dogrulandi")
        self.assertEqual(rows["a"]["durum"], "planlandi")
        self.assertEqual(rows["b"]["durum"], "planlandi")
        self.assertEqual(s.istek_sayisi(), 1)
        self.kos(yalniz="a, b")
        rows = self.oku()
        self.assertEqual(rows["a"]["durum"], "dogrulandi")
        self.assertEqual(rows["b"]["durum"], "dogrulandi")
        self.assertEqual(s.istek_sayisi(), 3)
        with self.assertRaises(kv.ListeHatasi):
            self.kos(yalniz="yok-boyle-id")

    def test_elle_kategorisi_yalnizla_indirilmez(self):
        s = self.sunucu()
        kuyruk_yaz(self.kuyruk, [satir("elle-x", url=s.url("/a.pdf"), kategori="elle", durum="elle",
                                       oncelik="", beklenen="", **{"not": "elle: DTIC 403"})])
        self.kos(yalniz="elle-x")
        self.assertEqual(s.istek_sayisi(), 0)
        self.assertEqual(self.oku()["elle-x"]["durum"], "elle")

    def test_kuru_hicbir_sey_yazmaz(self):
        s, _ = self._uc_satir()
        once = self.kuyruk.read_bytes()
        rapor_yolu = self.tmp / "rapor.json"
        rapor = ind.calistir(kuyruk=self.kuyruk, kuru=True, rapor=str(rapor_yolu), yazdir=False)
        self.assertEqual(self.kuyruk.read_bytes(), once)
        self.assertFalse(self.gelen.exists(), "--kuru gelen klasorunu olusturmamali")
        self.assertFalse(rapor_yolu.exists(), "--kuru rapor dosyasi yazmamali")
        self.assertEqual(s.istek_sayisi(), 0)
        self.assertTrue(rapor["kuru"])
        self.assertEqual(rapor["ozet"]["toplam"], 3)
        self.assertTrue(all(x["islem"] == "kuru" for x in rapor["sonuclar"]))
        # CLI ile de ayni
        r = self.cli("--kuru", "--rapor", str(rapor_yolu), "--limit", "2")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.kuyruk.read_bytes(), once)
        self.assertFalse(self.gelen.exists())
        self.assertFalse(rapor_yolu.exists())
        self.assertIn("a", r.stdout)
        self.assertIn("kuru", r.stdout.lower())
        self.assertEqual(s.istek_sayisi(), 0)

    def test_rapor_json_ve_ozet(self):
        s = self.sunucu()
        pdf = pdf_uret(["Kovan Deney Kilavuzu\nAhmet Yilmaz", "Ikinci sayfa", "Ucuncu sayfa"])
        s.koy("/a.pdf", pdf)
        s.durum["/b.pdf"] = 403
        s.durum["/c.pdf"] = 404
        kuyruk_yaz(self.kuyruk, [
            satir("a", url=s.url("/a.pdf")),
            satir("b", url=s.url("/b.pdf"), baslik="Beta Kilavuzu", yazar="Ahmet Beta"),
            satir("c", url=s.url("/c.pdf"), baslik="Gama Kilavuzu", yazar="Ahmet Gama"),
        ])
        rapor_yolu = self.tmp / "rapor.json"
        rapor = self.kos(isci=3, rapor=str(rapor_yolu))
        self.assertTrue(rapor_yolu.is_file())
        veri = json.loads(rapor_yolu.read_text(encoding="utf-8"))
        ozet = veri["ozet"]
        self.assertEqual(ozet["toplam"], 3)
        self.assertEqual(ozet["indirilen"], 1)
        self.assertEqual(ozet["elle"], 1)
        self.assertEqual(ozet["basarisiz"], 1)
        self.assertEqual(ozet["kopya"], 0)
        self.assertEqual(ozet["atlanan"], 0)
        self.assertEqual({x["id"] for x in veri["sonuclar"]}, {"a", "b", "c"})
        for x in veri["sonuclar"]:
            self.assertIn(x["durum"], kv.DURUMLAR)
            self.assertIn("islem", x)
            self.assertIn("not", x)
        self.assertEqual(rapor["ozet"], ozet)

    def test_cli_normal_kosu_gelen_dir_env(self):
        s, _ = self._uc_satir()
        rapor_yolu = self.tmp / "cli_rapor.json"
        r = self.cli("--isci", "1", "--limit", "1", "--rapor", str(rapor_yolu))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue((self.gelen / "a.pdf").is_file())
        self.assertEqual(self.oku()["a"]["durum"], "dogrulandi")
        self.assertTrue(rapor_yolu.is_file())
        veri = json.loads(rapor_yolu.read_text(encoding="utf-8"))
        self.assertEqual(veri["ozet"]["indirilen"], 1)

    def test_gecersiz_kuyruk_hata_kodu(self):
        kuyruk_yaz(self.kuyruk, [satir("a", url="ftp://ornek.test/a.pdf")])
        with self.assertRaises(kv.ListeHatasi):
            self.kos()
        r = self.cli("--kuru")
        self.assertNotEqual(r.returncode, 0)
        self.assertFalse(self.gelen.exists())

    def test_gelen_dir_secenegi_env_yerine_gecer(self):
        s, _ = self._uc_satir()
        baska = self.tmp / "baska_gelen"
        rapor = ind.calistir(kuyruk=self.kuyruk, gelen_dir=str(baska), limit=1, isci=1,
                             bekleme=0, yazdir=False)
        self.assertTrue((baska / "a.pdf").is_file())
        self.assertFalse((self.gelen / "a.pdf").exists())
        self.assertEqual(rapor["ozet"]["indirilen"], 1)

    def cli(self, *args):
        env = dict(os.environ)
        env["KOVAN_GELEN_DIR"] = str(self.gelen)
        env["PYTHONIOENCODING"] = "utf-8"
        return subprocess.run([sys.executable, str(SCRIPTS / "pdf_bul_ve_indir.py"),
                               "--kuyruk", str(self.kuyruk)] + list(args),
                              env=env, cwd=str(RUNTIME), capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=120)


class TestGuvenlikVeYollar(unittest.TestCase):

    def test_ssl_certifi_baglami(self):
        ctx = ind.ssl_baglami()
        self.assertIsInstance(ctx, ssl.SSLContext)
        self.assertEqual(ctx.verify_mode, ssl.CERT_REQUIRED)
        self.assertTrue(ctx.check_hostname)
        self.assertGreater(ctx.cert_store_stats().get("x509_ca", 0), 0)
        with mock.patch.object(ind.ssl, "create_default_context",
                               wraps=ssl.create_default_context) as cagri:
            ind.ssl_baglami()
        cagri.assert_called_once()
        self.assertEqual(cagri.call_args.args, ())
        self.assertEqual(cagri.call_args.kwargs.get("cafile"), ind.certifi.where())

    def test_kaynakta_dogrulama_kapatilmamis(self):
        src = (SCRIPTS / "pdf_bul_ve_indir.py").read_text(encoding="utf-8")
        self.assertNotIn("verify=False", src)
        self.assertNotIn("CERT_NONE", src)
        self.assertNotIn("check_hostname = False", src)
        self.assertRegex(src, r"create_default_context\(\s*cafile\s*=\s*certifi\.where\(\)\s*\)")
        self.assertIn("kovan_paths", src)  # tasinabilirlik sozlesmesi (test_portability)
        self.assertNotRegex(src, r"D:[\\/]kovan")
        self.assertNotIn("duckduckgo", src.lower())
        self.assertNotIn("google.com", src.lower())
        self.assertNotIn("archive.org", src.lower())

    def test_gelen_dizini_env_ve_varsayilan(self):
        tmp = Path(tempfile.mkdtemp(prefix="kovan_yol_"))
        self.addCleanup(shutil.rmtree, tmp, True)
        with mock.patch.dict(os.environ, {"KOVAN_GELEN_DIR": str(tmp / "ozel")}):
            self.assertEqual(ind.gelen_dizini(), tmp / "ozel")
            self.assertEqual(ind.gelen_dizini(str(tmp / "arg")), tmp / "arg")
        with mock.patch.dict(os.environ, {"KOVAN_SPACES_DIR": str(tmp / "veri" / "spaces")}):
            os.environ.pop("KOVAN_GELEN_DIR", None)
            self.assertEqual(ind.gelen_dizini(), tmp / "veri" / "gelen")


if __name__ == "__main__":
    unittest.main(verbosity=2)

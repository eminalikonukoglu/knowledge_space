# -*- coding: utf-8 -*-
"""Kaynak toplama akış testleri — çevrimdışı, deterministik (yerel HTTP sunucusu; gerçek ağ yok).

Kapsam: ara() (dosya yazmaz, tekilleştirme, filtre, hata izolasyonu, Unpaywall), topla() tam akış
(gelen/ teslimi, tüm çıktı dosyaları, ikinci koşu "mevcut", kisisel_dahil=False), onayla()/rapor(),
indir_job()/devam()/kayit_id/kilit, eski CSV export, petek senkronu + manifest önerisi, sır maskeleme,
temizle(), kaynaklar_bilgisi() ve CLI alt süreç testleri.
"""
import csv
import hashlib
import io
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

KOK = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(KOK / "scripts"))

import kaynak_veri as kv  # noqa: E402
from kaynak_toplama import akis, kara_liste, kuyruk, rapor  # noqa: E402
from kaynak_toplama import indir as indir_mod  # noqa: E402
from kaynak_toplama.adaptorler.temel import Adaptor, AdaptorSonucu  # noqa: E402
from kaynak_toplama.ayarlar import Ayarlar  # noqa: E402
from kaynak_toplama.http import HttpHatasi, HttpIstemci  # noqa: E402
from kaynak_toplama.kayit import Kayit  # noqa: E402

FIX = Path(__file__).resolve().parent / "fixtures" / "kaynak_toplama"

ID_A = "coastal-microplastics-survey-2022"
ID_B = "bronze-open-access-notes-2021"
ID_C = "no-derivatives-license-example-2020"
ID_D = "unclear-licensing-monograph-tarihsiz"


# --------------------------------------------------------------------------- yardımcılar

def _pdf(yol: Path, metin: str, ek: str = "") -> None:
    """Tek sayfalık, metni okunabilen küçük PDF; ek= farklı bayt (SHA) üretmek için yorum."""
    icerik = b"BT /F1 12 Tf 20 700 Td (" + metin.encode("latin-1", "replace") + b") Tj ET"
    nesne = [b"<</Type/Catalog/Pages 2 0 R>>", b"<</Type/Pages/Kids[3 0 R]/Count 1>>",
             b"<</Type/Page/Parent 2 0 R/MediaBox[0 0 3000 800]/Contents 4 0 R/Resources<</Font<</F1 5 0 R>>>>>>",
             b"<</Length %d>>stream\n" % len(icerik) + icerik + b"\nendstream",
             b"<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>"]
    b, yer = (b"%PDF-1.4\n%" + ek.encode("latin-1") + b"\n"), []
    for i, n in enumerate(nesne, 1):
        yer.append(len(b))
        b += b"%d 0 obj" % i + n + b"endobj\n"
    x = len(b)
    b += b"xref\n0 6\n0000000000 65535 f \n" + b"".join(b"%010d 00000 n \n" % y for y in yer)
    yol.write_bytes(b + b"trailer<</Size 6/Root 1 0 R>>\nstartxref\n%d\n%%%%EOF" % x)


def _pdf_bytes(metin: str, ek: str = "") -> bytes:
    with tempfile.TemporaryDirectory() as t:
        y = Path(t) / "x.pdf"
        _pdf(y, metin, ek)
        return y.read_bytes()


def _oku_json(yol):
    return json.loads(Path(yol).read_text(encoding="utf-8"))


def _oku_jsonl(yol):
    p = Path(yol)
    if not p.is_file():
        return []
    return [json.loads(s) for s in p.read_text(encoding="utf-8").splitlines() if s.strip()]


class SahteTasima:
    """URL parçası → (durum, başlıklar, gövde) eşlemesi; çağrıları kaydeder."""

    def __init__(self, rotalar=None):
        self.rotalar = list(rotalar or [])
        self.cagrilar = []

    def __call__(self, url, method, headers, timeout):
        self.cagrilar.append({"url": url, "method": method, "headers": dict(headers)})
        for anahtar, yanit in self.rotalar:
            if anahtar in url:
                if callable(yanit):
                    return yanit(url, headers)
                durum, bas, govde = yanit
                return durum, bas, govde, url
        return 404, {}, b'{"error": "fixture yok"}', url


class SahteAdaptor(Adaptor):
    """Test adaptörü: hazır kayıtları döndürür veya verilen hatayı fırlatır."""

    def __init__(self, ad="sahte", kayitlar=None, hata=None, toplam=None, ad_tr="Sahte Kaynak",
                 oncelik="P0", kaynak_url="https://example.org", aciklama="test adaptörü"):
        self.ad = ad
        self.ad_tr = ad_tr
        self.oncelik = oncelik
        self.kaynak_url = kaynak_url
        self.aciklama = aciklama
        self.kayitlar = list(kayitlar or [])
        self.hata = hata
        self.toplam = toplam
        self.cagri_sayisi = 0

    def arama(self, sorgu, istemci):
        self.cagri_sayisi += 1
        if self.hata is not None:
            raise self.hata
        kayitlar = [k.kopya() for k in self.kayitlar]
        return AdaptorSonucu(kayitlar=kayitlar, toplam=self.toplam if self.toplam is not None else len(kayitlar))


class _Sunucu(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, rotalar):
        super().__init__(("127.0.0.1", 0), _Isleyici)
        self.rotalar = rotalar
        self.kayit = []
        self.kilit = threading.Lock()


class _Isleyici(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):
        pass

    def _gonder(self, durum, govde, content_type="application/octet-stream"):
        self.send_response(durum)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(govde)))
        self.end_headers()
        self.wfile.write(govde)

    def do_GET(self):
        yol = self.path.split("?")[0]
        with self.server.kilit:
            self.server.kayit.append(yol)
        fn = self.server.rotalar.get(yol)
        if fn is None:
            self._gonder(404, b"yok")
            return
        fn(self)


class AkisTemel(unittest.TestCase):
    """Yerel HTTP sunucusu + geçici Ayarlar iskeleti (D:\\kovan yollarına dokunulmaz)."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.gelen = self.tmp / "gelen"
        self.kt = self.tmp / "kt"
        self.pdf_a = _pdf_bytes("Coastal microplastics survey open access full text", ek="a")
        self.pdf_d = _pdf_bytes("Unclear licensing monograph private study copy", ek="d")
        self.rotalar = {
            "/a.pdf": lambda h: h._gonder(200, self.pdf_a, "application/pdf"),
            "/d.pdf": lambda h: h._gonder(200, self.pdf_d, "application/pdf"),
        }
        self.srv = _Sunucu(self.rotalar)
        threading.Thread(target=self.srv.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True).start()
        self.base = f"http://127.0.0.1:{self.srv.server_address[1]}"
        self.ay = Ayarlar(gelen_dir=self.gelen, kaynak_dir=self.kt, eposta="t@example.org",
                          onbellek=False, yerel_test_izin=True)
        self._acici = urllib.request.build_opener(indir_mod._Yonlendirmesiz())
        self.uykular = []

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()
        self._tmp.cleanup()

    def _denetci(self, url):
        if str(url).startswith(self.base + "/"):
            return True, None
        return indir_mod.url_guvenli(url, self.ay)

    def _uyku(self, sn):
        self.uykular.append(sn)

    def _kayitlar(self):
        """a) CC BY + PDF adayı; b) bronze (kisisel) aday yok; c) CC BY-ND (lisans_kisitli, /c.pdf rotası yok);
        d) lisanssız/bilinmiyor (belirsiz) + /d.pdf adayı. D27: varsayılanda c ve d de denenir; d iner."""
        a = Kayit(baslik="Coastal microplastics survey", yil=2022, tur="article", dil="en",
                  yazarlar=["Ayşe Yılmaz", "John Smith"], dergi_yayinci="Marine Pollution Bulletin",
                  acik_erisim=True, acik_erisim_durumu="gold",
                  lisans={"ifade": "CC BY 4.0", "url": "https://creativecommons.org/licenses/by/4.0/"},
                  url=f"{self.base}/a.pdf", kaynaklar=["sahte"], atif_sayisi=12)
        a.dosya_ekle(f"{self.base}/a.pdf", "pdf", True, "sahte")
        b = Kayit(baslik="Bronze open access notes", yil=2021, tur="article", dil="en",
                  acik_erisim=True, acik_erisim_durumu="bronze",
                  url="https://example.org/b", kaynaklar=["sahte"])
        c = Kayit(baslik="No derivatives license example", yil=2020, tur="article", dil="en",
                  lisans={"ifade": "CC BY-ND 4.0"}, url="https://example.org/c", kaynaklar=["sahte"])
        c.dosya_ekle(f"{self.base}/c.pdf", "pdf", True, "sahte")  # rota yok → 404 (D27: lisans engel değil, denenir)
        d = Kayit(baslik="Unclear licensing monograph", yil=None, tur="book", dil="en",
                  url="https://example.org/d", kaynaklar=["sahte"])
        d.dosya_ekle(f"{self.base}/d.pdf", "pdf", True, "sahte")  # D27: belirsiz lisanslı kayıt varsayılanda iner
        return [a, b, c, d]

    def _topla(self, cikti, *, kayitlar=None, ayarlar=None, **kw):
        adaptor = SahteAdaptor(kayitlar=self._kayitlar() if kayitlar is None else kayitlar, toplam=42)
        arg = dict(adaptorler=[adaptor], limit=10, eposta="t@example.org", indir=True, indirme_limiti=5,
                   zenginlestir_et=False, cikti=cikti, ayarlar=ayarlar or self.ay, uyku=self._uyku,
                   onbellek=False, url_denetci=self._denetci, acici=self._acici)
        arg.update(kw)
        return akis.topla("microplastics", **arg), adaptor


class ToplaAkisTest(AkisTemel):
    def test_tam_akis_cikti_ve_teslim(self):
        cikti = self.tmp / "is1"
        res, _ = self._topla(cikti)
        self.assertTrue(res["tamam"])
        self.assertEqual(res["job_id"], "is1")
        is_dir = Path(res["is_dir"])
        self.assertEqual(is_dir, cikti)
        for ad in ("is.json", "sonuclar.jsonl", "sonuclar.csv", "rapor.md", "durum.json",
                   "kaynak_kuyrugu.jsonl", "indirilenler.json", "onay_bekleyen.jsonl"):
            self.assertTrue((is_dir / ad).is_file(), ad)
        self.assertFalse((is_dir / ".kilit").exists())

        # is.json
        st = _oku_json(is_dir / "is.json")
        self.assertEqual(st["job_id"], "is1")
        self.assertEqual(st["durum"], "bitti")
        # D27: lisans kapısı yok — a ve d iner (2 başarılı), b (dosya-yok) ve c (404) denenir ama inmez.
        self.assertEqual(st["asamalar"], {"arama": "tamam", "tekillestirme": "tamam", "zenginlestirme": "atlandi",
                                           "politika": "tamam", "indirme": "bitti (4 deneme, 2 başarılı)",
                                           "rapor": "tamam"})
        self.assertEqual(st["sayaclar"], {"ham": 4, "tekil": 4, "acik": 1, "kisisel": 1, "belirsiz": 2,
                                           "indirilen": 2, "red": 2})
        self.assertEqual(st["parametreler"]["sorgu"], "microplastics")
        self.assertEqual(st["parametreler"]["kaynaklar"], ["sahte"])
        self.assertEqual(set(st["ciktilar"]),
                         {"jsonl", "csv", "rapor", "durum", "kuyruk", "indirilenler", "onay_bekleyen"})
        self.assertEqual(len(st["kaynak_durumlari"]), 1)

        # sonuclar.jsonl
        satirlar = _oku_jsonl(is_dir / "sonuclar.jsonl")
        self.assertEqual(len(satirlar), 4)
        by_id = {r["id"]: r for r in satirlar}
        self.assertEqual(set(by_id), {ID_A, ID_B, ID_C, ID_D})
        for kid, r in by_id.items():
            self.assertRegex(kid, kv.ID_DESENI)
            self.assertEqual(r["job_id"], "is1")
        self.assertEqual((by_id[ID_A]["kosul"], by_id[ID_A]["hukuki_durum"]), ("acik", "acik_erisim"))
        self.assertEqual(by_id[ID_A]["durum"], "dogrulandi")
        self.assertEqual((by_id[ID_B]["kosul"], by_id[ID_B]["hukuki_durum"]), ("kisisel", "acik_erisim_lisanssiz"))
        self.assertEqual(by_id[ID_B]["durum"], "planlandi")  # aday dosya yok
        self.assertEqual((by_id[ID_C]["kosul"], by_id[ID_C]["hukuki_durum"]), ("belirsiz", "lisans_kisitli"))
        self.assertEqual(by_id[ID_C]["durum"], "basarisiz")  # D27: denendi, rota yok (404)
        # D27: lisansı bilinmiyor/belirsiz kayıt da indi ve doğrulandı
        self.assertEqual((by_id[ID_D]["kosul"], by_id[ID_D]["hukuki_durum"]), ("belirsiz", "bilinmiyor"))
        self.assertEqual(by_id[ID_D]["durum"], "dogrulandi")
        self.assertEqual(by_id[ID_D]["dosya"]["ad"], f"{ID_D}.pdf")

        # sonuclar.csv: UTF-8 BOM + başlık + 4 satır
        ham = (is_dir / "sonuclar.csv").read_bytes()
        self.assertTrue(ham.startswith(b"\xef\xbb\xbf"))
        csv_satirlar = list(csv.DictReader(io.StringIO(ham.decode("utf-8-sig"))))
        self.assertEqual(len(csv_satirlar), 4)
        self.assertEqual(list(csv_satirlar[0].keys()), rapor.CSV_KOLONLARI)
        csv_id = {r["id"]: r for r in csv_satirlar}
        self.assertEqual(csv_id[ID_A]["kosul"], "acik")
        self.assertEqual(csv_id[ID_A]["pdf_url"], f"{self.base}/a.pdf")
        self.assertEqual(csv_id[ID_B]["kosul"], "kisisel")

        # rapor.md
        md = (is_dir / "rapor.md").read_text(encoding="utf-8")
        self.assertIn("Sağlayıcı durumu", md)
        self.assertIn("Onay bekleyenler", md)
        for baslik in ("Coastal microplastics survey", "No derivatives license example",
                       "Unclear licensing monograph"):
            self.assertIn(baslik, md)

        # durum.json
        durum = _oku_json(is_dir / "durum.json")
        self.assertEqual(durum["job_id"], "is1")
        self.assertEqual(durum["tekil_kayit"], 4)
        self.assertEqual(durum["ham_kayit"], 4)
        self.assertEqual(durum["kosul_dagilimi"], {"acik": 1, "kisisel": 1, "belirsiz": 2})
        self.assertEqual(durum["indirilen_dosya"], 2)
        self.assertEqual(durum["red_sayilari"], {"404": 1, "dosya-yok": 1})
        self.assertEqual(durum["acik_erisim"], 2)
        self.assertEqual(durum["kaynak_sayisi"], 1)
        k0 = durum["kaynaklar"][0]
        self.assertEqual(k0["anahtar"], "sahte")
        self.assertTrue(k0["tamam"])
        self.assertEqual((k0["getirilen"], k0["ham"], k0["toplam_eslesme"]), (4, 4, 42))
        self.assertIsNone(k0["hata"])

        # kaynak_kuyrugu.jsonl: durumu olan tüm kayıtlar (D27: c basarisiz, d dogrulandi)
        kuyruk_satirlari = _oku_jsonl(is_dir / "kaynak_kuyrugu.jsonl")
        self.assertEqual({r["id"] for r in kuyruk_satirlari}, {ID_A, ID_B, ID_C, ID_D})
        for r in kuyruk_satirlari:
            for alan in kuyruk.KUYRUK_ALANLARI:
                self.assertIn(alan, r, alan)
            self.assertEqual(r["job_id"], "is1")
        ka = next(r for r in kuyruk_satirlari if r["id"] == ID_A)
        kb = next(r for r in kuyruk_satirlari if r["id"] == ID_B)
        kc = next(r for r in kuyruk_satirlari if r["id"] == ID_C)
        kd = next(r for r in kuyruk_satirlari if r["id"] == ID_D)
        self.assertEqual(ka["durum"], "dogrulandi")
        self.assertEqual(ka["sha256"], hashlib.sha256(self.pdf_a).hexdigest())
        self.assertEqual(ka["sayfa"], 1)
        self.assertEqual(ka["dosya_adi"], f"{ID_A}.pdf")
        self.assertEqual(ka["bicim"], "pdf")
        self.assertEqual(ka["boyut"], len(self.pdf_a))
        self.assertEqual(ka["kosul"], "acik")
        self.assertEqual(ka["lisans"], "CC BY")
        self.assertEqual(ka["url_kaynak"], f"{self.base}/a.pdf")
        self.assertEqual(ka["kaynak_saglayici"], "sahte")
        self.assertEqual(kb["durum"], "planlandi")
        self.assertEqual(kb["kosul"], "kisisel")
        self.assertIsNone(kb["dosya_adi"])
        self.assertEqual((kc["durum"], kc["kosul"]), ("basarisiz", "belirsiz"))
        self.assertEqual(kd["durum"], "dogrulandi")
        self.assertEqual(kd["kosul"], "belirsiz")
        self.assertEqual(kd["dosya_adi"], f"{ID_D}.pdf")
        self.assertEqual(kd["sha256"], hashlib.sha256(self.pdf_d).hexdigest())

        # indirilenler.json
        ind = _oku_json(is_dir / "indirilenler.json")
        self.assertEqual({r["id"] for r in ind}, {ID_A, ID_B, ID_C, ID_D})
        ia = next(r for r in ind if r["id"] == ID_A)
        ib = next(r for r in ind if r["id"] == ID_B)
        ic = next(r for r in ind if r["id"] == ID_C)
        id_ = next(r for r in ind if r["id"] == ID_D)
        self.assertEqual((ia["durum"], ia["neden"]), ("dogrulandi", None))
        self.assertEqual(ia["dosya_adi"], f"{ID_A}.pdf")
        self.assertEqual(ia["bicim"], "pdf")
        self.assertEqual(ia["sayfa"], 1)
        self.assertEqual(ia["sha256"], hashlib.sha256(self.pdf_a).hexdigest())
        self.assertEqual((ib["durum"], ib["neden"]), ("planlandi", "dosya-yok"))
        self.assertEqual((ic["durum"], ic["neden"]), ("basarisiz", "404"))
        self.assertEqual((id_["durum"], id_["neden"]), ("dogrulandi", None))
        self.assertEqual(id_["dosya_adi"], f"{ID_D}.pdf")
        self.assertEqual(id_["sha256"], hashlib.sha256(self.pdf_d).hexdigest())
        self.assertIn("baslik", ia)
        self.assertIn("zaman", ia)

        # onay_bekleyen.jsonl: yalnız c ve d
        onay = _oku_jsonl(is_dir / "onay_bekleyen.jsonl")
        self.assertEqual({r["id"] for r in onay}, {ID_C, ID_D})
        for r in onay:
            for alan in ("id", "baslik", "yil", "doi", "url", "kaynaklar", "neden", "oneri", "kanit"):
                self.assertIn(alan, r)
        self.assertEqual({r["id"]: r["neden"] for r in onay}, {ID_C: "lisans_kisitli", ID_D: "bilinmiyor"})

        # gelen/ teslimi ve içerik (D27: a ve belirsiz lisanslı d teslim edildi)
        self.assertEqual(sorted(p.name for p in self.gelen.iterdir()), [f"{ID_A}.pdf", f"{ID_D}.pdf"])
        self.assertEqual((self.gelen / f"{ID_A}.pdf").read_bytes(), self.pdf_a)
        self.assertEqual((self.gelen / f"{ID_D}.pdf").read_bytes(), self.pdf_d)
        # tüm adaylar denendi (a, c, d); uyku yok (404 kalıcı hata)
        self.assertEqual(set(self.srv.kayit), {"/a.pdf", "/c.pdf", "/d.pdf"})
        self.assertEqual(self.uykular, [])

        # dönen özet
        self.assertEqual(res["job_id"], "is1")
        self.assertEqual({r.id: r.durum for r in res["kayitlar"]},
                         {ID_A: "dogrulandi", ID_B: "planlandi", ID_C: "basarisiz", ID_D: "dogrulandi"})

    def test_ikinci_kosu_mevcut_ve_tek_dosya(self):
        r1, _ = self._topla(self.tmp / "is1")
        self.assertEqual(self.srv.kayit.count("/a.pdf"), 1)
        r2, _ = self._topla(self.tmp / "is2")
        self.assertTrue(r2["tamam"])
        is_dir2 = Path(r2["is_dir"])
        by_id = {r["id"]: r for r in _oku_jsonl(is_dir2 / "sonuclar.jsonl")}
        self.assertEqual(by_id[ID_A]["durum"], "mevcut")
        self.assertEqual(by_id[ID_B]["durum"], "planlandi")
        self.assertEqual(by_id[ID_C]["durum"], "basarisiz")
        self.assertEqual(by_id[ID_D]["durum"], "mevcut")
        ind = _oku_json(is_dir2 / "indirilenler.json")
        ia = next(r for r in ind if r["id"] == ID_A)
        id_ = next(r for r in ind if r["id"] == ID_D)
        self.assertEqual((ia["durum"], ia["neden"]), ("mevcut", None))
        self.assertEqual(ia["dosya_adi"], f"{ID_A}.pdf")
        self.assertEqual(ia["sha256"], hashlib.sha256(self.pdf_a).hexdigest())
        self.assertEqual((id_["durum"], id_["neden"]), ("mevcut", None))
        self.assertEqual(sorted(p.name for p in self.gelen.iterdir()), [f"{ID_A}.pdf", f"{ID_D}.pdf"])
        self.assertEqual((self.gelen / f"{ID_A}.pdf").read_bytes(), self.pdf_a)
        self.assertFalse((self.gelen / "_red").exists())
        self.assertEqual(list(self.gelen.glob("*.part")), [])
        self.assertEqual(_oku_json(is_dir2 / "durum.json")["indirilen_dosya"], 2)
        kuyruk2 = _oku_jsonl(is_dir2 / "kaynak_kuyrugu.jsonl")
        self.assertEqual(next(r for r in kuyruk2 if r["id"] == ID_A)["durum"], "mevcut")
        self.assertEqual(next(r for r in kuyruk2 if r["id"] == ID_D)["durum"], "mevcut")
        self.assertEqual(_oku_json(Path(r1["is_dir"]) / "durum.json")["tekil_kayit"], 4)
        self.assertEqual(self.srv.kayit.count("/a.pdf"), 2)

    def test_kisisel_dahil_false_kisisel_inmez(self):
        res, _ = self._topla(self.tmp / "is3", kisisel_dahil=False)
        self.assertTrue(res["tamam"])
        is_dir = Path(res["is_dir"])
        by_id = {r["id"]: r for r in _oku_jsonl(is_dir / "sonuclar.jsonl")}
        self.assertEqual(by_id[ID_A]["durum"], "dogrulandi")
        self.assertIsNone(by_id[ID_B]["durum"])
        self.assertIsNone(by_id[ID_C]["durum"])
        self.assertIsNone(by_id[ID_D]["durum"])
        onay = _oku_jsonl(is_dir / "onay_bekleyen.jsonl")
        self.assertEqual({r["id"] for r in onay}, {ID_C, ID_D})
        ind = _oku_json(is_dir / "indirilenler.json")
        self.assertEqual([r["id"] for r in ind], [ID_A])
        self.assertEqual(sorted(p.name for p in self.gelen.iterdir()), [f"{ID_A}.pdf"])
        st = _oku_json(is_dir / "is.json")
        self.assertFalse(st["parametreler"]["kisisel_dahil"])
        self.assertEqual(st["asamalar"]["indirme"], "bitti (1 deneme, 1 başarılı)")
        durum = _oku_json(is_dir / "durum.json")
        self.assertEqual(durum["kosul_dagilimi"], {"acik": 1, "kisisel": 1, "belirsiz": 2})
        self.assertEqual(durum["indirilen_dosya"], 1)
        self.assertEqual(set(self.srv.kayit), {"/a.pdf"})


class OnayAkisTest(AkisTemel):
    def test_onayla_akisi_ve_rapor_ondayi_korur(self):
        cikti = self.tmp / "onay-job"
        res, _ = self._topla(cikti, indir=False)
        is_dir = Path(res["is_dir"])
        self.assertEqual(self.srv.kayit, [])
        # D27: acik onayında kanıt URL zorunlu değil; verilirse http(s) olmalı ve kara listede olmamalı
        with self.assertRaises(ValueError):
            akis.onayla(is_dir, ID_C, "acik", "kanıt", kanit_url="ftp://example.org/lisans", ayarlar=self.ay)
        with self.assertRaises(ValueError):
            akis.onayla(is_dir, ID_C, "acik", "kanıt",
                        kanit_url=f"https://{kara_liste.YASAK_DESENLER[0].replace('*', 'org')}/lisans", ayarlar=self.ay)
        # belirsiz kayda kişisel onay + indir
        out = akis.onayla(is_dir, ID_D, "kisisel", "yazarın kişisel sayfası; kişisel kullanım", ayarlar=self.ay,
                          indir=True, indir_kw={"url_denetci": self._denetci, "acici": self._acici, "uyku": self._uyku})
        self.assertTrue(out["tamam"])
        self.assertEqual(out["id"], ID_D)
        self.assertEqual((out["kosul"], out["hukuki_durum"]), ("kisisel", "telifli_serbest_erisim"))
        self.assertIsNotNone(out["indirme"])
        self.assertEqual((out["indirme"]["denenen"], out["indirme"]["basarili"]), (1, 1))
        self.assertEqual(self.srv.kayit, ["/d.pdf"])
        self.assertEqual((self.gelen / f"{ID_D}.pdf").read_bytes(), self.pdf_d)
        self.assertEqual(list(self.gelen.glob("*.part")), [])

        # onay_notlari.jsonl
        notlar = _oku_jsonl(is_dir / "onay_notlari.jsonl")
        self.assertEqual(len(notlar), 1)
        self.assertEqual(notlar[0]["id"], ID_D)
        self.assertEqual(notlar[0]["eski_kosul"], "belirsiz")
        self.assertEqual(notlar[0]["yeni_kosul"], "kisisel")
        self.assertEqual(notlar[0]["not"], "yazarın kişisel sayfası; kişisel kullanım")
        self.assertIn("zaman", notlar[0])

        # sonuç kaydı, onay_bekleyen, durum, kuyruk
        by_id = {r["id"]: r for r in _oku_jsonl(is_dir / "sonuclar.jsonl")}
        self.assertEqual((by_id[ID_D]["kosul"], by_id[ID_D]["hukuki_durum"]), ("kisisel", "telifli_serbest_erisim"))
        self.assertEqual(by_id[ID_D]["lisans"]["onay"]["kosul"], "kisisel")
        self.assertEqual(by_id[ID_D]["durum"], "dogrulandi")
        self.assertEqual(by_id[ID_D]["dosya"]["ad"], f"{ID_D}.pdf")
        self.assertEqual({r["id"] for r in _oku_jsonl(is_dir / "onay_bekleyen.jsonl")}, {ID_C})
        durum = _oku_json(is_dir / "durum.json")
        self.assertEqual(durum["kosul_dagilimi"], {"acik": 1, "kisisel": 2, "belirsiz": 1})
        self.assertEqual(durum["indirilen_dosya"], 1)
        kuyruk_satirlari = _oku_jsonl(is_dir / "kaynak_kuyrugu.jsonl")
        self.assertEqual([(r["id"], r["durum"], r["kosul"]) for r in kuyruk_satirlari],
                         [(ID_D, "dogrulandi", "kisisel")])

        # rapor() sonrası onay korunur
        rp = akis.rapor(is_dir, ayarlar=self.ay)
        self.assertTrue(rp["tamam"])
        by_id = {r["id"]: r for r in _oku_jsonl(is_dir / "sonuclar.jsonl")}
        self.assertEqual((by_id[ID_D]["kosul"], by_id[ID_D]["hukuki_durum"]), ("kisisel", "telifli_serbest_erisim"))
        self.assertEqual(by_id[ID_D]["lisans"]["onay"]["kosul"], "kisisel")
        self.assertEqual({r["id"] for r in _oku_jsonl(is_dir / "onay_bekleyen.jsonl")}, {ID_C})
        md = (is_dir / "rapor.md").read_text(encoding="utf-8")
        self.assertIn("## Onay bekleyenler", md)
        onay_bolumu = md.split("## Onay bekleyenler")[1].split("## Kayıtlar")[0]
        self.assertIn("No derivatives license example", onay_bolumu)
        self.assertNotIn("Unclear licensing monograph", onay_bolumu)
        self.assertEqual(len(_oku_jsonl(is_dir / "onay_notlari.jsonl")), 1)

        # c için kanıt URL'siyle açık onayı (indirme yok)
        out2 = akis.onayla(is_dir, ID_C, "acik", "yayıncı lisans sayfası CC BY 4.0",
                           kanit_url="https://creativecommons.org/licenses/by/4.0/", ayarlar=self.ay)
        self.assertEqual((out2["kosul"], out2["hukuki_durum"]), ("acik", "acik_erisim"))
        self.assertEqual(_oku_jsonl(is_dir / "onay_bekleyen.jsonl"), [])
        self.assertEqual(len(_oku_jsonl(is_dir / "onay_notlari.jsonl")), 2)
        self.assertEqual(self.srv.kayit, ["/d.pdf"])  # c indirilmedi
        by_id = {r["id"]: r for r in _oku_jsonl(is_dir / "sonuclar.jsonl")}
        self.assertEqual(by_id[ID_C]["lisans"]["onay"]["kanit_url"], "https://creativecommons.org/licenses/by/4.0/")

    def test_acik_onay_kanitsiz_calisir_ve_indirir(self):
        # D27: acik onayı kanıt URL'si olmadan da yazılır (lisans bilgi etiketi); onay alanı korunur.
        res, _ = self._topla(self.tmp / "onay-acik-kanitsiz", indir=False)
        is_dir = Path(res["is_dir"])
        self.assertEqual(self.srv.kayit, [])
        out = akis.onayla(is_dir, ID_D, "acik", "D27: lisans etiketi açık kabul", ayarlar=self.ay, indir=True,
                          indir_kw={"url_denetci": self._denetci, "acici": self._acici, "uyku": self._uyku})
        self.assertEqual((out["kosul"], out["hukuki_durum"]), ("acik", "acik_erisim"))
        self.assertEqual((out["indirme"]["denenen"], out["indirme"]["basarili"]), (1, 1))
        self.assertEqual(self.srv.kayit, ["/d.pdf"])
        by_id = {r["id"]: r for r in _oku_jsonl(is_dir / "sonuclar.jsonl")}
        self.assertEqual(by_id[ID_D]["lisans"]["onay"]["kosul"], "acik")
        self.assertIsNone(by_id[ID_D]["lisans"]["onay"]["kanit_url"])
        self.assertEqual(by_id[ID_D]["durum"], "dogrulandi")
        self.assertEqual({r["id"] for r in _oku_jsonl(is_dir / "onay_bekleyen.jsonl")}, {ID_C})
        self.assertEqual((self.gelen / f"{ID_D}.pdf").read_bytes(), self.pdf_d)

    def test_onayla_politika_disi_reddedilir(self):
        yasak_host = kara_liste.YASAK_DESENLER[0].replace("*", "org")
        k = Kayit(baslik="Shadow library record", yil=2024, lisans={"ifade": "CC BY 4.0"},
                  url=f"https://{yasak_host}/kitap", kaynaklar=["sahte"])
        k.dosya_ekle(f"https://{yasak_host}/kitap.pdf", "pdf", True, "sahte")
        res, _ = self._topla(self.tmp / "pd-job", kayitlar=[k], indir=True)
        is_dir = Path(res["is_dir"])
        satirlar = _oku_jsonl(is_dir / "sonuclar.jsonl")
        self.assertEqual(len(satirlar), 1)
        rec = satirlar[0]
        self.assertEqual((rec["kosul"], rec["hukuki_durum"]), ("belirsiz", "politika_disi"))
        self.assertIsNone(rec["durum"])
        self.assertEqual(_oku_jsonl(is_dir / "onay_bekleyen.jsonl"), [])
        self.assertEqual(_oku_jsonl(is_dir / "kaynak_kuyrugu.jsonl"), [])
        self.assertEqual(_oku_json(is_dir / "indirilenler.json"), [])
        self.assertEqual(self.srv.kayit, [])
        self.assertFalse(any(self.gelen.glob("*.pdf")) if self.gelen.exists() else False)
        with self.assertRaises(ValueError):
            akis.onayla(is_dir, rec["id"], "kisisel", "olmaz", ayarlar=self.ay)
        with self.assertRaises(ValueError):
            akis.onayla(is_dir, rec["id"], "acik", "olmaz",
                        kanit_url="https://creativecommons.org/licenses/by/4.0/", ayarlar=self.ay)
        self.assertEqual(_oku_jsonl(is_dir / "onay_notlari.jsonl"), [])

    def test_onayla_yalniz_acik_isinde_kisisel_onay_iner(self):
        # İş --yalniz-acik (kisisel_dahil=False) ile başlatılmış olsa bile insan onayı kisisel kaydı indirir.
        res, _ = self._topla(self.tmp / "onay-yalniz-acik", indir=False, kisisel_dahil=False)
        is_dir = Path(res["is_dir"])
        out = akis.onayla(is_dir, ID_D, "kisisel", "insan onayı: kişisel kullanım", ayarlar=self.ay, indir=True,
                          indir_kw={"url_denetci": self._denetci, "acici": self._acici, "uyku": self._uyku})
        self.assertEqual(out["kosul"], "kisisel")
        self.assertEqual((out["indirme"]["denenen"], out["indirme"]["basarili"]), (1, 1))
        self.assertEqual((self.gelen / f"{ID_D}.pdf").read_bytes(), self.pdf_d)
        by_id = {r["id"]: r for r in _oku_jsonl(is_dir / "sonuclar.jsonl")}
        self.assertEqual(by_id[ID_D]["durum"], "dogrulandi")
        self.assertIsNone(by_id[ID_B]["durum"])  # kisisel bronze kayıt onaysız inmez


class IndirJobTest(AkisTemel):
    def test_indir_job_devam_ve_kayit_id(self):
        # 1) indir=False ile başlatılmış iş
        res, adaptor = self._topla(self.tmp / "is_indir", indir=False)
        is_dir = Path(res["is_dir"])
        self.assertEqual(adaptor.cagri_sayisi, 1)
        self.assertEqual(self.srv.kayit, [])
        self.assertFalse(self.gelen.exists() and any(self.gelen.iterdir()))
        st0 = _oku_json(is_dir / "is.json")
        self.assertEqual(st0["asamalar"]["indirme"], "atlandi")
        self.assertEqual(_oku_json(is_dir / "indirilenler.json"), [])

        r1 = akis.indir_job(is_dir, ayarlar=self.ay, uyku=self._uyku, url_denetci=self._denetci, acici=self._acici)
        self.assertTrue(r1["tamam"])
        # D27: 4 kayıt denenir — a ve d iner (2 başarılı), b (dosya-yok) ve c (404) inmez
        self.assertEqual((r1["denenen"], r1["basarili"]), (4, 2))
        by_id = {r["id"]: r for r in _oku_jsonl(is_dir / "sonuclar.jsonl")}
        self.assertEqual(by_id[ID_A]["durum"], "dogrulandi")
        self.assertEqual(by_id[ID_B]["durum"], "planlandi")
        self.assertEqual(by_id[ID_C]["durum"], "basarisiz")
        self.assertEqual(by_id[ID_D]["durum"], "dogrulandi")
        self.assertEqual(self.srv.kayit.count("/a.pdf"), 1)
        self.assertEqual((self.gelen / f"{ID_A}.pdf").read_bytes(), self.pdf_a)
        self.assertEqual((self.gelen / f"{ID_D}.pdf").read_bytes(), self.pdf_d)
        self.assertEqual(_oku_json(is_dir / "durum.json")["indirilen_dosya"], 2)
        st1 = _oku_json(is_dir / "is.json")
        self.assertEqual(st1["asamalar"]["indirme"], "bitti (4 deneme, 2 başarılı)")
        self.assertEqual(st1["durum"], "bitti")
        self.assertEqual({r["id"] for r in _oku_jsonl(is_dir / "kaynak_kuyrugu.jsonl")}, {ID_A, ID_B, ID_C, ID_D})
        self.assertEqual(adaptor.cagri_sayisi, 1)  # arama tekrar API'ye/adaptöre gitmedi

        # 2) devam: yalnız geçici "basarisiz" kalan c yeniden denenir (404 tekrar); a/b/d atlanır
        once_c = self.srv.kayit.count("/c.pdf")
        r2 = akis.devam(is_dir, ayarlar=self.ay, uyku=self._uyku, url_denetci=self._denetci, acici=self._acici)
        self.assertEqual((r2["denenen"], r2["basarili"]), (1, 0))
        self.assertEqual(self.srv.kayit.count("/a.pdf"), 1)
        self.assertEqual(self.srv.kayit.count("/c.pdf"), once_c + 1)
        self.assertEqual({r["id"] for r in _oku_jsonl(is_dir / "kaynak_kuyrugu.jsonl")}, {ID_A, ID_B, ID_C, ID_D})
        ind = _oku_json(is_dir / "indirilenler.json")
        self.assertEqual(next(r for r in ind if r["id"] == ID_A)["durum"], "dogrulandi")
        self.assertEqual(_oku_json(is_dir / "durum.json")["indirilen_dosya"], 2)
        self.assertEqual(adaptor.cagri_sayisi, 1)

        # 3) kayit_id ile tek kayıt
        res_k, _ = self._topla(self.tmp / "is_kid", indir=False)
        kid_dir = Path(res_k["is_dir"])
        rk = akis.indir_job(kid_dir, kayit_id=ID_A, ayarlar=self.ay, uyku=self._uyku,
                            url_denetci=self._denetci, acici=self._acici)
        self.assertEqual((rk["denenen"], rk["basarili"]), (1, 1))
        self.assertEqual(self.srv.kayit.count("/a.pdf"), 2)
        by_id = {r["id"]: r for r in _oku_jsonl(kid_dir / "sonuclar.jsonl")}
        # aynı gelen/ kutusunda aynı id + aynı SHA zaten var → "mevcut" (kopya oluşmaz)
        self.assertEqual(by_id[ID_A]["durum"], "mevcut")
        self.assertIsNone(by_id[ID_B]["durum"])
        self.assertIsNone(by_id[ID_C]["durum"])
        self.assertIsNone(by_id[ID_D]["durum"])
        self.assertEqual([r["id"] for r in _oku_json(kid_dir / "indirilenler.json")], [ID_A])
        self.assertEqual([r["durum"] for r in _oku_json(kid_dir / "indirilenler.json")], ["mevcut"])
        # kayit_id yalnız o kaydı dener; b'nin adayı yok → planlandi/dosya-yok, a tekrar istenmez
        rk2 = akis.indir_job(kid_dir, kayit_id=ID_B, ayarlar=self.ay, uyku=self._uyku,
                             url_denetci=self._denetci, acici=self._acici)
        self.assertEqual((rk2["denenen"], rk2["basarili"]), (1, 0))
        self.assertEqual(self.srv.kayit.count("/a.pdf"), 2)
        self.assertEqual({r["id"]: r["durum"] for r in _oku_json(kid_dir / "indirilenler.json")},
                         {ID_A: "mevcut", ID_B: "planlandi"})
        # ilk iş etkilenmedi
        self.assertEqual(_oku_json(is_dir / "durum.json")["indirilen_dosya"], 2)

    def test_kilitli_is_runtime_error(self):
        res, _ = self._topla(self.tmp / "is_kilit", indir=False)
        is_dir = Path(res["is_dir"])
        kilit = is_dir / ".kilit"
        kilit.write_text(json.dumps({"pid": 999999, "zaman": "2026-01-01T00:00:00+00:00"}), encoding="utf-8")
        with self.assertRaises(RuntimeError):
            akis.indir_job(is_dir, ayarlar=self.ay, uyku=self._uyku, url_denetci=self._denetci, acici=self._acici)
        with self.assertRaises(RuntimeError):
            akis.devam(is_dir, ayarlar=self.ay, uyku=self._uyku, url_denetci=self._denetci, acici=self._acici)
        with self.assertRaises(RuntimeError):
            self._topla(is_dir)
        self.assertTrue(kilit.exists())  # kilitli işin kilidi bizim değil; dokunulmadı
        self.assertEqual(self.srv.kayit, [])
        self.assertFalse((self.gelen / f"{ID_A}.pdf").exists())
        self.assertEqual(_oku_jsonl(is_dir / "kaynak_kuyrugu.jsonl"), [])


class EskiCsvTest(AkisTemel):
    def test_eski_csv_export_gecerli(self):
        hedef = self.tmp / "eski" / "kaynak_listesi.csv"
        res, _ = self._topla(self.tmp / "is_csv", eski_csv=hedef, kategori=kv.KATEGORILER[0])
        self.assertTrue(res["tamam"])
        # D27: doğrulanmış PDF'ler a (acik) ve d (belirsiz) → 2 satır
        self.assertEqual(res["eski_csv"], {"yol": str(hedef), "satir": 2})
        self.assertTrue(hedef.is_file())
        satirlar = kv.oku(hedef)
        self.assertEqual(len(satirlar), 2)
        self.assertEqual(kv.kuyruk_dogrula(satirlar), [])
        d_satir = next(r for r in satirlar if r["id"] == ID_D)
        self.assertEqual(d_satir["kosul"], "belirsiz")
        self.assertEqual(d_satir["dosya_adi"], f"{ID_D}.pdf")
        self.assertEqual(d_satir["url"], f"{self.base}/d.pdf")
        r = satirlar[0]
        self.assertEqual(len(r), 13)
        self.assertEqual(r["id"], ID_A)
        self.assertEqual(r["kategori"], kv.KATEGORILER[0])
        self.assertEqual(r["sayfa"], "1")
        self.assertEqual(r["beklenen_sayfa"], "1")
        self.assertEqual(r["dosya_adi"], f"{ID_A}.pdf")
        self.assertEqual(r["durum"], "dogrulandi")
        self.assertEqual(r["kosul"], "acik")
        self.assertEqual(r["url"], f"{self.base}/a.pdf")
        self.assertEqual(r["sha256"], hashlib.sha256(self.pdf_a).hexdigest())
        self.assertEqual(r["yazar"], "Ayşe Yılmaz, John Smith")
        self.assertEqual(r["oncelik"], "1")
        self.assertEqual(r["baslik"], "Coastal microplastics survey")
        self.assertIn("kaynak toplama", r["not"])
        self.assertIn("lisans: CC BY", r["not"])
        st = _oku_json(Path(res["is_dir"]) / "is.json")
        self.assertEqual(st["eski_csv"]["satir"], 2)

    def test_eski_csv_gecersiz_kategori_cokmez(self):
        hedef = self.tmp / "eski2" / "kaynak_listesi.csv"
        res, _ = self._topla(self.tmp / "is_csv2", eski_csv=hedef, kategori="bilinmeyen-kategori")
        self.assertTrue(res["tamam"])
        self.assertIsNone(res["eski_csv"])
        self.assertFalse(hedef.exists())
        self.assertTrue(any("eski CSV export başarısız" in u for u in res["uyarilar"]), res["uyarilar"])
        durum = _oku_json(Path(res["is_dir"]) / "durum.json")
        self.assertTrue(any("eski CSV export başarısız" in u for u in durum["uyarilar"]))
        md = (Path(res["is_dir"]) / "rapor.md").read_text(encoding="utf-8")
        self.assertIn("eski CSV export başarısız", md)
        # indirme ve raporlar yine tamamlandı
        self.assertEqual((self.gelen / f"{ID_A}.pdf").read_bytes(), self.pdf_a)
        self.assertEqual({r["id"] for r in _oku_jsonl(Path(res["is_dir"]) / "onay_bekleyen.jsonl")}, {ID_C, ID_D})


class EntegrasyonTest(AkisTemel):
    def test_petek_senkron_ve_manifest(self):
        sha_a = hashlib.sha256(self.pdf_a).hexdigest()
        # 1) boş alanlar doldurulur + yedek + manifest önerisi
        petek1 = self.tmp / "petek1"
        petek1.mkdir()
        (petek1 / "kimlikler.json").write_text(json.dumps({"eserler": {"eser-bos": {
            "sha256": sha_a, "kullanim": "", "kaynak_adresi": "", "baslik": "", "yil": None, "durum": "dogrulandi"}}},
            ensure_ascii=False), encoding="utf-8")
        res1, _ = self._topla(self.tmp / "is_p1", petek=petek1, petek_senkron=True, manifest_onerisi_et=True)
        self.assertTrue(res1["tamam"])
        ks1 = res1["kimlik_senkron"]
        self.assertTrue(ks1["tamam"])
        # D27: a (acik) ve d (belirsiz lisans) indi; petekte yalnız a'nın sha'sı var → d eşleşmedi
        self.assertEqual((ks1["guncellenen"], ks1["eslesmeyen"], ks1["atlanan"]), (1, 1, 0))
        e = _oku_json(petek1 / "kimlikler.json")["eserler"]["eser-bos"]
        self.assertEqual(e["kullanim"], "acik")
        self.assertEqual(e["kaynak_adresi"], f"{self.base}/a.pdf")
        self.assertEqual(e["baslik"], "Coastal microplastics survey")
        self.assertEqual(e["yil"], 2022)
        self.assertEqual(e["durum"], "dogrulandi")
        yedekler = sorted(petek1.glob("kimlikler.json.bak-*"))
        self.assertEqual(len(yedekler), 1)
        self.assertEqual(ks1["yedek"], str(yedekler[0]))
        self.assertEqual(_oku_json(yedekler[0])["eserler"]["eser-bos"]["kullanim"], "")
        manifest = Path(res1["is_dir"]) / "manifest_onerisi.yaml"
        self.assertTrue(manifest.is_file())
        mt = manifest.read_text(encoding="utf-8")
        self.assertIn(f'file: "{ID_A}.pdf"', mt)
        self.assertIn('title: "Coastal microplastics survey"', mt)
        self.assertIn('author: "Ayşe Yılmaz, John Smith"', mt)
        self.assertIn("trust: 3", mt)
        self.assertIn("kosul=acik", mt)
        self.assertIn("job=is_p1", mt)
        self.assertNotIn(ID_B, mt)  # adayı olmayan/planlandi satır manifest önerisine girmez

        # 2) mevcut değerler ezilmez; değişiklik yoksa yedek oluşmaz
        petek2 = self.tmp / "petek2"
        petek2.mkdir()
        (petek2 / "kimlikler.json").write_text(json.dumps({"eserler": {"eser-dolu": {
            "sha256": sha_a.upper(), "kullanim": "kisisel", "kaynak_adresi": "https://elle.example/x",
            "baslik": "Elle girilen başlık", "yil": 1999}}}, ensure_ascii=False), encoding="utf-8")
        res2, _ = self._topla(self.tmp / "is_p2", petek=petek2, petek_senkron=True)
        ks2 = res2["kimlik_senkron"]
        self.assertTrue(ks2["tamam"])
        self.assertEqual((ks2["guncellenen"], ks2["atlanan"]), (0, 1))
        self.assertIsNone(ks2["yedek"])
        e2 = _oku_json(petek2 / "kimlikler.json")["eserler"]["eser-dolu"]
        self.assertEqual(e2["kullanim"], "kisisel")
        self.assertEqual(e2["kaynak_adresi"], "https://elle.example/x")
        self.assertEqual(e2["baslik"], "Elle girilen başlık")
        self.assertEqual(e2["yil"], 1999)
        self.assertEqual(list(petek2.glob("kimlikler.json.bak-*")), [])
        self.assertFalse((Path(res2["is_dir"]) / "manifest_onerisi.yaml").exists())

        # 3) kimlikler.json yoksa oluşturulmaz; manifest yine yazılır
        petek3 = self.tmp / "petek3"
        petek3.mkdir()
        res3, _ = self._topla(self.tmp / "is_p3", petek=petek3, petek_senkron=True, manifest_onerisi_et=True)
        ks3 = res3["kimlik_senkron"]
        self.assertFalse(ks3["tamam"])
        self.assertIsNotNone(ks3["neden"])
        self.assertFalse((petek3 / "kimlikler.json").exists())
        self.assertEqual(list(petek3.iterdir()), [])
        self.assertTrue((Path(res3["is_dir"]) / "manifest_onerisi.yaml").is_file())


class SirMaskelemeTest(AkisTemel):
    def test_sir_maskeleme_tum_ciktilarda(self):
        ay = self.ay.ile(openalex_key="GIZLI123")
        url = "https://example.org/x?api_key=GIZLI123"
        k = Kayit(baslik="Secret masking record", yil=2024, lisans={"ifade": "CC BY 4.0"},
                  url=url, url_inis=url + "&token=GIZLI123", kaynaklar=["sahte"])
        k.dosya_ekle(url, "pdf", True, "sahte")
        k.dosya_ekle("https://example.org/x?api_key=GIZLI123", "xml-jats", True, "sahte")
        res, _ = self._topla(self.tmp / "is_sir", kayitlar=[k], ayarlar=ay, indir=False)
        self.assertTrue(res["tamam"])
        is_dir = Path(res["is_dir"])
        dosyalar = sorted(p for p in is_dir.rglob("*") if p.is_file())
        self.assertGreaterEqual(len(dosyalar), 8, [p.name for p in dosyalar])
        for p in dosyalar:
            self.assertNotIn("GIZLI123", p.name)
            self.assertNotIn("GIZLI123", p.read_bytes().decode("utf-8", "replace"), str(p))
        md = (is_dir / "rapor.md").read_text(encoding="utf-8")
        self.assertIn("api_key=***", md)
        self.assertNotIn("GIZLI123", md)
        jsonl_kayit = _oku_jsonl(is_dir / "sonuclar.jsonl")[0]
        self.assertIn("api_key=***", jsonl_kayit["url"])
        self.assertEqual(jsonl_kayit["url_inis"], "https://example.org/x?api_key=***&token=***")
        self.assertEqual({f["url"] for f in jsonl_kayit["dosyalar"]}, {"https://example.org/x?api_key=***"})
        rec = res["kayitlar"][0]
        self.assertNotIn("GIZLI123", rec.url)
        self.assertIn("api_key=***", rec.url)
        self.assertNotIn("GIZLI123", rec.url_inis)
        self.assertIn("token=***", rec.url_inis)
        self.assertEqual(len(rec.dosyalar), 2)
        for f in rec.dosyalar:
            self.assertNotIn("GIZLI123", f["url"])
            self.assertIn("api_key=***", f["url"])
        ozet = json.dumps(res, ensure_ascii=False, default=str)
        self.assertNotIn("GIZLI123", ozet)
        self.assertIn("api_key=***", ozet)
        csv_metin = (is_dir / "sonuclar.csv").read_text(encoding="utf-8-sig")
        self.assertIn("api_key=***", csv_metin)
        self.assertNotIn("GIZLI123", csv_metin)


class TemizleTest(AkisTemel):
    def test_temizle_part_ve_isler(self):
        gelen_t = self.tmp / "gelen_temiz"
        gelen_t.mkdir()
        kt_t = self.tmp / "kt_temiz"
        isler = kt_t / "isler"
        eski_is = isler / "eski-is"
        kilitli_is = isler / "kilitli-is"
        eski_is.mkdir(parents=True)
        kilitli_is.mkdir(parents=True)
        (eski_is / "is.json").write_text("{}", encoding="utf-8")
        (kilitli_is / ".kilit").write_text("{}", encoding="utf-8")
        (kilitli_is / "is.json").write_text("{}", encoding="utf-8")
        eski_part = gelen_t / "eski.part"
        yeni_part = gelen_t / "yeni.part"
        kabul = gelen_t / "kabul-edilen.pdf"
        eski_part.write_bytes(b"eski")
        yeni_part.write_bytes(b"yeni")
        kabul.write_bytes(b"%PDF-1.4 kabul")
        eski_zaman = time.time() - 30 * 86400
        for p in (eski_part, kabul, eski_is, kilitli_is):
            os.utime(p, (eski_zaman, eski_zaman))
        ay_t = Ayarlar(gelen_dir=gelen_t, kaynak_dir=kt_t, onbellek=False)
        res = akis.temizle(gelen_dir=gelen_t, eski_gun=7, ayarlar=ay_t, isleri_sil=True)
        self.assertEqual(res, {"part_silinen": 1, "is_silinen": 1})
        self.assertFalse(eski_part.exists())
        self.assertTrue(yeni_part.exists())
        self.assertTrue(kabul.exists())
        self.assertEqual(kabul.read_bytes(), b"%PDF-1.4 kabul")
        self.assertFalse(eski_is.exists())
        self.assertTrue(kilitli_is.exists())
        self.assertTrue((kilitli_is / ".kilit").exists())
        # isleri_sil=False: iş klasörlerine dokunulmaz
        res2 = akis.temizle(gelen_dir=gelen_t, eski_gun=7, ayarlar=ay_t)
        self.assertEqual(res2, {"part_silinen": 0, "is_silinen": 0})
        self.assertTrue(kilitli_is.exists())


class KaynaklarBilgisiTest(unittest.TestCase):
    def test_yirmi_bir_kaynak_tumu_varsayilan_sir_yok(self):
        with tempfile.TemporaryDirectory() as t:
            tmp = Path(t)
            ay = Ayarlar(gelen_dir=tmp / "gelen", kaynak_dir=tmp / "kt", eposta="t@example.org", onbellek=False,
                         openalex_key="GIZLI123", s2_key="S2GIZLI", core_key="COREGIZLI", googlebooks_key="GBGIZLI",
                         ncbi_key="NCBIGIZLI")
            res = akis.kaynaklar_bilgisi(ayarlar=ay)
            kaynaklar = res["kaynaklar"]
            # D29: 21 adaptör (16 + 5 yeni) ve varsayılan = tümü
            self.assertEqual(len(kaynaklar), 21)
            varsayilan = [k["anahtar"] for k in kaynaklar if k["varsayilan"]]
            self.assertEqual(varsayilan, [k["anahtar"] for k in kaynaklar])
            self.assertEqual(len(varsayilan), 21)
            for yeni in ("oapen_doab", "wikisource", "figshare", "dryad", "osf"):
                self.assertIn(yeni, varsayilan)
            for k in kaynaklar:
                for alan in ("anahtar", "ad", "oncelik", "ozel", "kaynak_url", "aciklama", "varsayilan"):
                    self.assertIn(alan, k)
            self.assertEqual(res["kota"], [])
            gb = res["ayarlar"]
            metin = json.dumps(gb, ensure_ascii=False)
            for sir in ("GIZLI123", "S2GIZLI", "COREGIZLI", "GBGIZLI", "NCBIGIZLI"):
                self.assertNotIn(sir, metin)
            self.assertTrue(gb["openalex_key"] and gb["s2_key"] and gb["core_key"])
            self.assertFalse((tmp / "kt").exists())
            self.assertFalse((tmp / "gelen").exists())


class AraTest(AkisTemel):
    def test_ara_dosya_yazmaz_tekillestirir_siralar(self):
        ay = Ayarlar(gelen_dir=self.tmp / "gelen_ara", kaynak_dir=self.tmp / "kt_ara", eposta="t@example.org",
                     onbellek=False, yerel_test_izin=True)
        a1 = SahteAdaptor(ad="kaynak1", kayitlar=[
            Kayit(baslik="Duplicate open access study", yil=2023, doi="10.1000/dup", ozet="kisa",
                  acik_erisim=True, atif_sayisi=5, lisans={"ifade": "CC BY 4.0"}, url="https://example.org/1",
                  kaynaklar=["kaynak1"]),
            Kayit(baslik="Unique ambiguous preprint", yil=2024, tur="preprint", url="https://example.org/2",
                  kaynaklar=["kaynak1"]),
        ])
        a2 = SahteAdaptor(ad="kaynak2", kayitlar=[
            Kayit(baslik="Duplicate open access study", yil=2023, doi="https://doi.org/10.1000/DUP",
                  ozet="daha uzun ve zengin bir özet metni", acik_erisim=True, atif_sayisi=9,
                  lisans={"ifade": "CC BY 4.0"}, url="https://example.org/1", kaynaklar=["kaynak2"]),
        ])
        tasima = SahteTasima()
        ist = HttpIstemci(ay, transport=tasima, uyku=lambda s: None)
        res = akis.ara("microplastics", adaptorler=[a1, a2], ayarlar=ay, istemci=ist, zenginlestir_et=False,
                       eposta="t@example.org", onbellek=False)
        self.assertTrue(res["tamam"])
        self.assertEqual((res["ham_kayit"], res["tekil_kayit"]), (3, 2))
        self.assertEqual(len(res["kayitlar"]), 2)
        self.assertFalse(res["zenginlestirildi"])
        self.assertEqual(res["zenginlestirilen"], 0)
        self.assertEqual(tasima.cagrilar, [])
        by_title = {k.baslik: k for k in res["kayitlar"]}
        dup = by_title["Duplicate open access study"]
        self.assertEqual(set(dup.kaynaklar), {"kaynak1", "kaynak2"})
        self.assertEqual(dup.ozet, "daha uzun ve zengin bir özet metni")
        self.assertEqual(dup.atif_sayisi, 9)
        self.assertEqual((dup.kosul, dup.hukuki_durum), ("acik", "acik_erisim"))
        self.assertEqual(dup.lisans.get("spdx"), "CC-BY-4.0")
        uniq = by_title["Unique ambiguous preprint"]
        self.assertEqual((uniq.kosul, uniq.hukuki_durum), ("belirsiz", "bilinmiyor"))
        # sıralama: puan azalan, eşitlikte id artan
        puanlar = [k.puan for k in res["kayitlar"]]
        self.assertEqual(puanlar, sorted(puanlar, reverse=True))
        self.assertEqual(res["kayitlar"], sorted(res["kayitlar"], key=lambda k: (-(k.puan or 0.0), k.id)))
        self.assertEqual(res["kayitlar"][0].baslik, "Duplicate open access study")
        for k in res["kayitlar"]:
            self.assertRegex(k.id, kv.ID_DESENI)
        self.assertEqual(len({k.id for k in res["kayitlar"]}), 2)
        # adaptör durumları
        self.assertEqual([r["anahtar"] for r in res["kaynaklar"]], ["kaynak1", "kaynak2"])
        self.assertTrue(all(r["tamam"] for r in res["kaynaklar"]))
        self.assertEqual([len(r["kayitlar"]) for r in res["kaynaklar"]], [2, 1])
        # dosya yazılmadı: ne kaynak_dir ne gelen oluştu
        self.assertFalse((self.tmp / "kt_ara").exists())
        self.assertFalse((self.tmp / "gelen_ara").exists())
        self.assertEqual(self.srv.kayit, [])

    def test_ara_hata_izolasyonu(self):
        bozuk = SahteAdaptor(ad="bozuk", hata=HttpHatasi("HTTP 429: kota doldu", 429, "https://example.org/q"))
        iyi = SahteAdaptor(ad="calisan", kayitlar=[
            Kayit(baslik="Working result", yil=2023, lisans={"ifade": "CC BY 4.0"},
                  url="https://example.org/ok", kaynaklar=["calisan"])])
        ist = HttpIstemci(self.ay, transport=SahteTasima(), uyku=lambda s: None)
        res = akis.ara("microplastics", adaptorler=[bozuk, iyi], ayarlar=self.ay, istemci=ist,
                       zenginlestir_et=False, eposta="t@example.org", onbellek=False)
        self.assertTrue(res["tamam"])
        self.assertEqual(len(res["kaynaklar"]), 2)
        k0, k1 = res["kaynaklar"]
        self.assertEqual(k0["anahtar"], "bozuk")
        self.assertFalse(k0["tamam"])
        self.assertEqual(k0["kayitlar"], [])
        self.assertIn("429", k0["hata"])
        self.assertTrue(k0["ipucu"])
        self.assertIn("429", k0["ipucu"])
        self.assertIsNone(k1["hata"])
        self.assertTrue(k1["tamam"])
        self.assertEqual(len(k1["kayitlar"]), 1)
        self.assertEqual([k.baslik for k in res["kayitlar"]], ["Working result"])
        self.assertEqual(res["kayitlar"][0].kosul, "acik")
        self.assertEqual((bozuk.cagri_sayisi, iyi.cagri_sayisi), (1, 1))
        self.assertFalse(self.kt.exists())
        self.assertFalse(self.gelen.exists())

    def test_ara_unpaywall_zenginlestirme(self):
        kayit = Kayit(baslik="Gold open access article", yil=2024, doi="10.1000/kovan.2024.003",
                      acik_erisim=None, url="https://doi.org/10.1000/kovan.2024.003", kaynaklar=["sahte"])
        govde = (FIX / "unpaywall_doi.json").read_bytes()
        tasima = SahteTasima([("api.unpaywall.org/v2/", (200, {"content-type": "application/json"}, govde))])
        ist = HttpIstemci(self.ay, transport=tasima, uyku=lambda s: None)
        res = akis.ara("microplastics", adaptorler=[SahteAdaptor(kayitlar=[kayit])], ayarlar=self.ay,
                       istemci=ist, zenginlestir_et=True, eposta="t@example.org", onbellek=False)
        self.assertTrue(res["tamam"])
        self.assertTrue(res["zenginlestirildi"])
        self.assertEqual(res["zenginlestirilen"], 1)
        self.assertEqual(len(tasima.cagrilar), 1)
        cagri_url = tasima.cagrilar[0]["url"]
        self.assertIn("api.unpaywall.org/v2/10.1000%2Fkovan.2024.003", cagri_url)
        self.assertIn("email=t%40example.org", cagri_url)
        self.assertEqual(len(res["kayitlar"]), 1)
        k = res["kayitlar"][0]
        self.assertIs(k.acik_erisim, True)
        self.assertEqual(k.acik_erisim_durumu, "gold")
        self.assertEqual(k.dergi_yayinci, "Journal of Synthetic Examples")
        self.assertEqual(k.lisans.get("ifade"), "CC BY")
        self.assertEqual(k.lisans.get("spdx"), "CC-BY-4.0")
        self.assertEqual((k.kosul, k.hukuki_durum), ("acik", "acik_erisim"))
        pdf_adaylari = {f["url"] for f in k.dosyalar if f["bicim"] == "pdf" and f["acik"]}
        self.assertTrue(pdf_adaylari >= {"https://example.org/pdf/1003-gold.pdf",
                                         "https://repository.example.org/1003.pdf"}, pdf_adaylari)

    def test_eposta_parametresi_unpaywalla_ulasir(self):
        """--eposta / eposta= parametresi Ayarlar'a yansımalı: Unpaywall çağrısı yapılır ve uyarı basılmaz."""
        from unittest import mock
        ay = Ayarlar(gelen_dir=self.tmp / "gelen_ep", kaynak_dir=self.tmp / "kt_ep", onbellek=False)
        kayit = Kayit(baslik="Gold open access article", yil=2024, doi="10.1000/kovan.2024.003",
                      acik_erisim=None, url="https://doi.org/10.1000/kovan.2024.003", kaynaklar=["sahte"])
        govde = (FIX / "unpaywall_doi.json").read_bytes()
        tasima = SahteTasima([("api.unpaywall.org/v2/", (200, {"content-type": "application/json"}, govde))])
        ist = HttpIstemci(ay, transport=tasima, uyku=lambda s: None)
        with mock.patch.dict(os.environ, {"ILETISIM_EPOSTASI": "", "CROSSREF_MAILTO": ""}, clear=False):
            res = akis.ara("microplastics", adaptorler=[SahteAdaptor(kayitlar=[kayit])], ayarlar=ay,
                           istemci=ist, zenginlestir_et=True, eposta="t@example.org", onbellek=False)
        self.assertEqual(res["zenginlestirilen"], 1)
        self.assertEqual(len(tasima.cagrilar), 1)
        self.assertIn("email=t%40example.org", tasima.cagrilar[0]["url"])
        self.assertFalse(any("ILETISIM_EPOSTASI" in u for u in res["uyarilar"]), res["uyarilar"])

    def test_ara_filtreler(self):
        r1 = Kayit(baslik="Filter record one", yil=2018, tur="article", dil="en", acik_erisim=True, atif_sayisi=50,
                   lisans={"ifade": "CC BY 4.0"}, url="https://example.org/f1", kaynaklar=["sahte"])
        r2 = Kayit(baslik="Filter record two", yil=2022, tur="book", dil="tr", url="https://example.org/f2",
                   kaynaklar=["sahte"])
        r3 = Kayit(baslik="Filter record three", yil=2024, tur="article", dil="en", acik_erisim=False,
                   atif_sayisi=0, url="https://example.org/f3", kaynaklar=["sahte"])
        tasima = SahteTasima()
        ist = HttpIstemci(self.ay, transport=tasima, uyku=lambda s: None)

        def _ara(**kw):
            adp_ = SahteAdaptor(ad="sahte", kayitlar=[r1, r2, r3])
            res = akis.ara("microplastics", adaptorler=[adp_], ayarlar=self.ay, istemci=ist, zenginlestir_et=False,
                           eposta="t@example.org", onbellek=False, **kw)
            return sorted(k.baslik for k in res["kayitlar"])

        self.assertEqual(_ara(oa_only=True), ["Filter record one"])
        self.assertEqual(_ara(yil_min=2020), ["Filter record three", "Filter record two"])
        self.assertEqual(_ara(yil_min=2020, yil_max=2023), ["Filter record two"])
        self.assertEqual(_ara(yil_max=2020), ["Filter record one"])
        self.assertEqual(_ara(turler=["article"]), ["Filter record one", "Filter record three"])
        self.assertEqual(_ara(turler=["book"]), ["Filter record two"])
        self.assertEqual(_ara(dil="tr"), ["Filter record two"])
        self.assertEqual(_ara(min_atif=10), ["Filter record one"])
        self.assertEqual(_ara(), ["Filter record one", "Filter record three", "Filter record two"])
        self.assertEqual(tasima.cagrilar, [])
        self.assertFalse(self.kt.exists())


class CliTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.env = os.environ.copy()
        self.env["KOVAN_GELEN_DIR"] = str(self.tmp / "gelen")
        self.env["KOVAN_KAYNAK_DIR"] = str(self.tmp / "kt")
        self.env["PYTHONIOENCODING"] = "utf-8"
        self.env["KOVAN_KAYNAK_ONBELLEK"] = "0"
        self.kok = Path(__file__).resolve().parents[1]

    def tearDown(self):
        self._tmp.cleanup()

    def _calistir(self, *argumanlar):
        cp = subprocess.run([sys.executable, "scripts/kaynak_topla.py", *argumanlar], cwd=str(self.kok),
                            env=self.env, capture_output=True, timeout=120)
        return cp.returncode, cp.stdout.decode("utf-8", "replace"), cp.stderr.decode("utf-8", "replace")

    def test_kaynaklar_json(self):
        rc, out, err = self._calistir("kaynaklar", "--json")
        self.assertEqual(rc, 0, err)
        veri = json.loads(out)
        # D29: 21 adaptör; varsayilan=true tümü (21); özel adaptörler (biorxiv, hathitrust) de varsayılanda
        self.assertEqual(len(veri["kaynaklar"]), 21)
        self.assertEqual(sum(1 for k in veri["kaynaklar"] if k["varsayilan"]), 21)
        anahtarlar = [k["anahtar"] for k in veri["kaynaklar"]]
        for yeni in ("oapen_doab", "wikisource", "figshare", "dryad", "osf"):
            self.assertIn(yeni, anahtarlar)
        self.assertIn("biorxiv", anahtarlar)
        self.assertIn("hathitrust", anahtarlar)
        self.assertIn("ayarlar", veri)
        self.assertFalse((self.tmp / "kt").exists())
        self.assertFalse((self.tmp / "gelen").exists())

    def test_ara_konusuz_cikis_2(self):
        rc, out, err = self._calistir("ara")
        self.assertEqual(rc, 2)
        self.assertIn("konu eksik", err)
        self.assertFalse((self.tmp / "kt").exists())
        self.assertFalse((self.tmp / "gelen").exists())

    def test_ara_olmayan_kaynak_cikis_2(self):
        rc, out, err = self._calistir("ara", "microplastics", "--kaynak", "olmayan-kaynak")
        self.assertEqual(rc, 2)
        self.assertIn("Bilinmeyen kaynak", err)
        self.assertFalse((self.tmp / "kt").exists())
        self.assertFalse((self.tmp / "gelen").exists())

    def test_yardim_cikis_0(self):
        rc, out, err = self._calistir("--help")
        self.assertEqual(rc, 0, err)
        for komut in ("ara", "topla", "indir", "devam", "onayla", "rapor", "kaynaklar", "temizle",
                      "toplu", "url", "klasor"):
            self.assertIn(komut, out)
        rc2, out2, _ = self._calistir("topla", "--help")
        self.assertEqual(rc2, 0)
        self.assertIn("--indir", out2)
        self.assertIn("--eski-csv", out2)
        self.assertIn("--yalniz-acik", out2)
        self.assertIn("21", out2)  # varsayılan: tüm yasal adaptörler (21)


if __name__ == "__main__":
    unittest.main()


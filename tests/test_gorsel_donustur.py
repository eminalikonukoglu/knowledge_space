# -*- coding: utf-8 -*-
"""gorsel_donustur testleri: gorsel hazirlama/kucultme, API cagrisi (sahte LLM), md/meta, isle, KovanLLM.files.

8. tur eklemeleri: istem sayi/etiket harfiyen kurali, aciklama_uret_bytes (bellekten gorsel),
GIF/cok kare notu, `--tek` CLI (stdout/stderr/rc).
C3 eklemeleri: HEIC/HEIF/AVIF guvenli gonderim (her zaman JPEG/PNG'ye yeniden kodla + pillow_heif),
GIF/cok kare: KOVAN_GIF_KARE_MAX ile esit aralikli N kare ayri ayri aciklama + kare bazinda hata.
"""
import base64
import contextlib
import io
import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

KOK = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(KOK / "scripts"))
import gorsel_donustur as gd  # noqa: E402
import kovan_llm  # noqa: E402

try:
    from PIL import Image
except Exception:  # pragma: no cover
    Image = None


def _png(w=64, h=48, renk=(200, 30, 30)):
    if Image is None:
        return b"\x89PNG\r\n\x1a\n" + b"\x00" * 32
    im = Image.new("RGB", (w, h), renk)
    b = io.BytesIO()
    im.save(b, format="PNG")
    return b.getvalue()


def _gif(kare=3, w=24, h=16):
    """Çok kareli (animasyonlu) GIF baytları; PIL yoksa None."""
    if Image is None:
        return None
    kareler = [Image.new("RGB", (w, h), (255, 0, 0) if i % 2 == 0 else (0, 0, 255))
               for i in range(kare)]
    b = io.BytesIO()
    kareler[0].save(b, format="GIF", save_all=True, append_images=kareler[1:],
                    duration=80, loop=0)
    return b.getvalue()


def _heif_bayt(fmt="HEIF", mode="RGB", w=64, h=48):
    """pillow_heif ile HEIC/HEIF ya da AVIF baytı; kaydedilemiyorsa None (test skip eder)."""
    if Image is None:
        return None
    renk = (200, 30, 30) if mode == "RGB" else (200, 30, 30, 128)
    im = Image.new(mode, (w, h), renk)
    b = io.BytesIO()
    try:
        im.save(b, format=fmt)
    except Exception:
        return None
    return b.getvalue()


class CokluLLM:
    """Her çağrıya sırayla yanıt veren (ya da seçili çağrılarda hata döndüren) sahte LLM."""

    def __init__(self, cevaplar=None, hata_indeksleri=()):
        self.cevaplar = cevaplar or []
        self.hata_indeksleri = set(hata_indeksleri)
        self.cagrilar = []

    def ask(self, text, session_id=None, directory=None, files=None):
        i = len(self.cagrilar)
        self.cagrilar.append({"text": text, "files": files})
        if i in self.hata_indeksleri:
            return {"text": "", "error": f"kare hatası {i + 1}", "seconds": 0.01}
        cevap = self.cevaplar[i] if i < len(self.cevaplar) else f"Kare açıklaması {i + 1}"
        return {"text": cevap, "seconds": 0.1}


@contextlib.contextmanager
def _gif_env(deger=None):
    """KOVAN_GIF_KARE_MAX'i geçici ayarla (deger=None → değişkeni kaldır: varsayılan 4)."""
    eski = os.environ.pop("KOVAN_GIF_KARE_MAX", None)
    try:
        if deger is not None:
            os.environ["KOVAN_GIF_KARE_MAX"] = str(deger)
        yield
    finally:
        os.environ.pop("KOVAN_GIF_KARE_MAX", None)
        if eski is not None:
            os.environ["KOVAN_GIF_KARE_MAX"] = eski


class FakeLLM:
    def __init__(self, cevap="Görselde kırmızı bir dikdörtgen ve siyah bir yazı var.", hata=None):
        self.cevap = cevap
        self.hata = hata
        self.cagri = None

    def ask(self, text, session_id=None, directory=None, files=None):
        self.cagri = {"text": text, "files": files}
        if self.hata:
            return {"text": "", "error": self.hata, "seconds": 0.1}
        return {"text": self.cevap, "seconds": 0.2}


class AciklamaUretTestleri(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.td = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def test_kucuk_gorsel_ham_bayt_gonderilir_ve_istem_turkce(self):
        p = self.td / "kucuk.png"
        veri = _png(64, 48)
        p.write_bytes(veri)
        llm = FakeLLM()
        r = gd.aciklama_uret(p, llm=llm)
        self.assertIsNone(r["hata"])
        self.assertIn("kırmızı", r["metin"])
        self.assertIn("Türkçe", llm.cagri["text"])
        self.assertIn("AYRINTILI", llm.cagri["text"])
        files = llm.cagri["files"]
        self.assertEqual(len(files), 1)
        uri = files[0]["uri"]
        self.assertTrue(uri.startswith("data:image/png;base64,"))
        cozulen = base64.b64decode(uri.split(",", 1)[1])
        self.assertEqual(cozulen, veri)  # küçük görsel yeniden kodlanmaz
        self.assertFalse(r["meta"]["resized"])
        self.assertEqual((r["meta"]["width"], r["meta"]["height"]), (64, 48))
        self.assertEqual(r["meta"]["format"], "PNG")
        self.assertEqual(r["meta"]["ext"], ".png")

    def test_buyuk_gorsel_kucultulur(self):
        if Image is None:
            self.skipTest("PIL yok")
        p = self.td / "buyuk.png"
        p.write_bytes(_png(2600, 120))
        llm = FakeLLM()
        r = gd.aciklama_uret(p, llm=llm)
        self.assertIsNone(r["hata"])
        self.assertTrue(r["meta"]["resized"])
        uri = llm.cagri["files"][0]["uri"]
        self.assertTrue(uri.startswith("data:image/jpeg;base64,"))
        gonderilen = base64.b64decode(uri.split(",", 1)[1])
        im = Image.open(io.BytesIO(gonderilen))
        self.assertLessEqual(max(im.size), 2000)
        self.assertEqual(r["meta"]["width"], 2600)  # orijinal boyut korunur
        self.assertEqual(r["meta"]["height"], 120)

    def test_bozuk_gorsel_hata_dondurur(self):
        p = self.td / "bozuk.png"
        p.write_text("bu bir resim değil", encoding="utf-8")
        r = gd.aciklama_uret(p, llm=FakeLLM())
        self.assertIsNotNone(r["hata"])
        self.assertEqual(r["metin"], "")
        self.assertIn("görsel açılamadı", r["hata"])

    def test_api_hatasi_hata_dondurur(self):
        p = self.td / "a.png"
        p.write_bytes(_png(16, 16))
        r = gd.aciklama_uret(p, llm=FakeLLM(hata="timeout"))
        self.assertIn("timeout", r["hata"])
        self.assertEqual(r["metin"], "")

    def test_desteklenmeyen_uzanti(self):
        p = self.td / "a.gifx"
        p.write_bytes(_png(8, 8))
        r = gd.aciklama_uret(p, llm=FakeLLM())
        self.assertIn("desteklenmeyen", r["hata"])

    def test_istem_sayi_ve_etiket_harfiyen_kurali_icerir(self):
        # denetçi §5.3: örtülen "88" etiketi için model "~83–84 N" diye tahmin etmişti
        self.assertIn("Sayıları, etiketleri ve yazıları HARFİYEN yaz", gd.ISTEM)
        self.assertIn("okuyamadığın/örtülen değerler için 'okunamıyor' de, tahmin etme", gd.ISTEM)
        self.assertIn("'tahminen ~X' diye açıkça belirt", gd.ISTEM)
        # eski kurallar korunur
        self.assertIn("Türkçe", gd.ISTEM)
        self.assertIn("AYRINTILI", gd.ISTEM)
        self.assertIn("olduğu gibi aktar", gd.ISTEM)
        p = self.td / "sayi.png"
        p.write_bytes(_png(16, 16))
        llm = FakeLLM()
        gd.aciklama_uret(p, llm=llm)
        self.assertIn("HARFİYEN yaz", llm.cagri["text"])
        self.assertIn("tahmin etme", llm.cagri["text"])
        # özel istem verilirse o kullanılır (kural dayatılmaz)
        llm2 = FakeLLM()
        gd.aciklama_uret(p, istem="yalnız başlığı yaz", llm=llm2)
        self.assertEqual(llm2.cagri["text"], "yalnız başlığı yaz")

    def test_gif_limit_1_eski_davranis_ilk_kare_ve_not(self):
        # KOVAN_GIF_KARE_MAX=1 → eski davranış: yalnız ilk kare + "ilk kare işlendi" notu
        veri = _gif(kare=3)
        if veri is None:
            self.skipTest("PIL yok")
        p = self.td / "anim.gif"
        p.write_bytes(veri)
        llm = FakeLLM()
        with _gif_env("1"):
            r = gd.aciklama_uret(p, llm=llm)
        self.assertIsNone(r["hata"])
        self.assertEqual(len(llm.cagrilar) if hasattr(llm, "cagrilar") else 1, 1)
        self.assertEqual(r["meta"]["kare"], 3)
        self.assertEqual(r["meta"]["not"], "GIF: 3 kare (ilk kare işlendi)")
        self.assertNotIn("kare_aciklama", r["meta"])
        self.assertIn("GIF: 3 kare (ilk kare işlendi)", llm.cagri["text"])
        self.assertIn("HARFİYEN yaz", llm.cagri["text"])  # normal istem korunur
        # md + meta: not başlık altında ve _meta.json'da
        md, meta = gd.md_kur("anim", "anim.gif", r["metin"], r["meta"])
        self.assertIn("> Not: GIF: 3 kare (ilk kare işlendi)", md)
        self.assertNotIn("### Kare", md)
        self.assertEqual(meta["kare"], 3)
        self.assertEqual(meta["not"], "GIF: 3 kare (ilk kare işlendi)")
        self.assertNotIn("kare_aciklama", meta)
        # tek kareli görselde not yok
        llm2 = FakeLLM()
        p2 = self.td / "tek.png"
        p2.write_bytes(_png(8, 8))
        r2 = gd.aciklama_uret(p2, llm=llm2)
        self.assertNotIn("not", r2["meta"])
        self.assertNotIn("Not:", llm2.cagri["text"])


class GifCokKareTestleri(unittest.TestCase):
    """KOVAN_GIF_KARE_MAX (varsayılan 4): eşit aralıklı en fazla N kare ayrı ayrı açıklanır."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.td = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def test_varsayilan_uc_kare_hepsi_ayri_sorulur(self):
        veri = _gif(kare=3)
        if veri is None:
            self.skipTest("PIL yok")
        p = self.td / "anim3.gif"
        p.write_bytes(veri)
        llm = CokluLLM()
        with _gif_env(None):  # varsayılan: 4
            self.assertEqual(gd.gif_kare_max(), 4)
            r = gd.aciklama_uret(p, llm=llm)
        self.assertIsNone(r["hata"])
        self.assertEqual(len(llm.cagrilar), 3)  # ilk kare + kare 2 + kare 3
        metin = r["metin"]
        self.assertTrue(metin.startswith("Kare açıklaması 1\n\n### Kare 2/3\n"))
        self.assertIn("### Kare 3/3\nKare açıklaması 3", metin)
        self.assertNotIn("<!-- s.", metin)  # md_kur bloğu ayırır, metne işaret konmaz
        self.assertEqual(r["meta"]["kare"], 3)
        self.assertEqual(r["meta"]["kare_aciklama"], 3)
        self.assertEqual(r["meta"]["kare_indeksleri"], [0, 1, 2])
        self.assertEqual(r["meta"]["not"], "GIF: 3 kare (3 kare işlendi)")
        self.assertNotIn("ilk kare işlendi", r["meta"]["not"])
        # ilk çağrı normal istem + not; sonraki çağrılar kare istemi + tek kare PNG/JPEG baytı
        self.assertIn("GIF: 3 kare (3 kare işlendi)", llm.cagrilar[0]["text"])
        self.assertIn("HARFİYEN yaz", llm.cagrilar[0]["text"])
        for sira, cagri in enumerate(llm.cagrilar[1:], 2):
            self.assertIn(f"{sira}/3. işlenen karesidir", cagri["text"])
            self.assertIn("HARFİYEN yaz", cagri["text"])
            uri = cagri["files"][0]["uri"]
            self.assertTrue(uri.startswith("data:image/png;base64,") or
                            uri.startswith("data:image/jpeg;base64,"), uri[:30])
            im = Image.open(io.BytesIO(base64.b64decode(uri.split(",", 1)[1])))
            self.assertEqual(im.size, (24, 16))
        # md + meta: Not satırı ve kare başlıkları md'de; _meta.json alanları
        md, meta = gd.md_kur("anim3", "anim3.gif", r["metin"], r["meta"])
        self.assertIn("> Not: GIF: 3 kare (3 kare işlendi)", md)
        self.assertIn("### Kare 2/3", md)
        self.assertIn("### Kare 3/3", md)
        self.assertNotIn("ilk kare işlendi", md)
        import re
        isaretler = [int(x) for x in re.findall(r"<!--\s*s\.(\d+)\s*-->", md)]
        self.assertEqual(isaretler, list(range(1, len(isaretler) + 1)))
        self.assertEqual(meta["kare"], 3)
        self.assertEqual(meta["kare_aciklama"], 3)
        self.assertEqual(meta["not"], "GIF: 3 kare (3 kare işlendi)")
        # kısa cevaplarda hepsi tek blokta; uzun cevaplarda md_kur ≤2400'lük bloklara böler (tekil s.N)
        uzun = [("Kare %d: " % i) + ("kelime " * 500) for i in range(1, 4)]
        llm_uzun = CokluLLM(uzun)
        with _gif_env(None):
            r_uzun = gd.aciklama_uret(p, llm=llm_uzun)
        md_uzun, meta_uzun = gd.md_kur("anim3", "anim3.gif", r_uzun["metin"], r_uzun["meta"])
        isaretler2 = [int(x) for x in re.findall(r"<!--\s*s\.(\d+)\s*-->", md_uzun)]
        self.assertEqual(isaretler2, list(range(1, len(isaretler2) + 1)))
        self.assertGreaterEqual(len(isaretler2), 4)
        self.assertEqual(meta_uzun["sayfa"], len(isaretler2))
        self.assertIn("### Kare 2/3", md_uzun)
        self.assertIn("### Kare 3/3", md_uzun)

    def test_kare_bazinda_hata_diger_kareler_devam_eder(self):
        veri = _gif(kare=3)
        if veri is None:
            self.skipTest("PIL yok")
        p = self.td / "hata.gif"
        p.write_bytes(veri)
        llm = CokluLLM(hata_indeksleri={1})  # 2. çağrı (kare 2) başarısız
        with _gif_env(None):
            r = gd.aciklama_uret(p, llm=llm)
        self.assertIsNone(r["hata"])  # ilk kare başarılı → genel hata yok
        self.assertEqual(len(llm.cagrilar), 3)
        self.assertIn("Kare açıklaması 1", r["metin"])
        self.assertIn("### Kare 2/3 — açıklama alınamadı: RuntimeError: kare hatası 2", r["metin"])
        self.assertIn("### Kare 3/3\nKare açıklaması 3", r["metin"])
        self.assertEqual(r["meta"]["kare_aciklama"], 3)

    def test_ilk_kare_hatasi_genel_hata_eski_davranis(self):
        veri = _gif(kare=3)
        if veri is None:
            self.skipTest("PIL yok")
        p = self.td / "ilk_hata.gif"
        p.write_bytes(veri)
        llm = CokluLLM(hata_indeksleri={0})
        with _gif_env(None):
            r = gd.aciklama_uret(p, llm=llm)
        self.assertEqual(len(llm.cagrilar), 1)  # diğer kareler denenmez
        self.assertIn("kare hatası 1", r["hata"])
        self.assertEqual(r["metin"], "")
        self.assertEqual(r["meta"]["kare"], 3)

    def test_bes_kare_limit_2_esit_aralikli_ilk_ve_son(self):
        veri = _gif(kare=5)
        if veri is None:
            self.skipTest("PIL yok")
        p = self.td / "bes.gif"
        p.write_bytes(veri)
        llm = CokluLLM()
        with _gif_env("2"):
            r = gd.aciklama_uret(p, llm=llm)
        self.assertIsNone(r["hata"])
        self.assertEqual(len(llm.cagrilar), 2)
        self.assertEqual(r["meta"]["kare"], 5)
        self.assertEqual(r["meta"]["kare_aciklama"], 2)
        self.assertEqual(r["meta"]["kare_indeksleri"], [0, 4])
        self.assertEqual(r["meta"]["not"], "GIF: 5 kare (2 kare işlendi)")
        self.assertIn("### Kare 2/2 (özgün kare 5/5)\nKare açıklaması 2", r["metin"])

    def test_dort_kare_limit_uc_ortadan_secim(self):
        self.assertEqual(gd._kare_indeksleri(6, 4), [0, 2, 3, 5])
        self.assertEqual(len(gd._kare_indeksleri(10, 4)), 4)
        self.assertEqual(gd._kare_indeksleri(10, 4)[0], 0)
        self.assertEqual(gd._kare_indeksleri(10, 4)[-1], 9)

    def test_kare_indeksleri_birimi(self):
        self.assertEqual(gd._kare_indeksleri(1, 4), [0])
        self.assertEqual(gd._kare_indeksleri(3, 1), [0])
        self.assertEqual(gd._kare_indeksleri(3, 4), [0, 1, 2])
        self.assertEqual(gd._kare_indeksleri(3, 10), [0, 1, 2])
        self.assertEqual(gd._kare_indeksleri(10, 4), [0, 3, 6, 9])
        self.assertEqual(gd._kare_indeksleri(5, 2), [0, 4])
        self.assertEqual(gd._kare_indeksleri(10, 3), [0, 4, 9])
        # her kare seçimi: artan, tekrarsız, ≤ limit, ilk=0, son=kare-1
        for kare in (2, 3, 4, 7, 12):
            for limit in (2, 3, 4, 5):
                idx = gd._kare_indeksleri(kare, limit)
                self.assertLessEqual(len(idx), limit)
                self.assertEqual(idx, sorted(set(idx)))
                self.assertEqual(idx[0], 0)
                self.assertEqual(idx[-1], kare - 1)

    def test_env_okuma_ve_varsayilan(self):
        self.assertEqual(gd.GIF_KARE_MAX, 4)
        with _gif_env(None):
            self.assertEqual(gd.gif_kare_max(), 4)
        for ham, beklenen in (("1", 1), ("2", 2), ("10", 10), ("0", 1), ("-3", 1),
                              ("abc", 4), ("", 4), (" 3 ", 3)):
            with _gif_env(ham):
                self.assertEqual(gd.gif_kare_max(), beklenen, ham)

    def test_md_kur_meta_yoksa_eski_not_uydurmaz(self):
        # kare>1 ama meta["not"] yoksa md "ilk kare işlendi" notu eklemez (çok kare işlenmiş olabilir)
        md, meta = gd.md_kur("x", "x.gif", "Açıklama", {"ext": ".gif", "kare": 3})
        self.assertNotIn("> Not:", md)
        self.assertNotIn("not", meta)
        self.assertEqual(meta["kare"], 3)

    def test_bytes_ile_cok_kare(self):
        veri = _gif(kare=3)
        if veri is None:
            self.skipTest("PIL yok")
        llm = CokluLLM()
        with _gif_env(None):
            r = gd.aciklama_uret_bytes(veri, ad="anim.gif", uzanti=".gif", llm=llm)
        self.assertIsNone(r["hata"])
        self.assertEqual(len(llm.cagrilar), 3)
        self.assertEqual(r["meta"]["kare_aciklama"], 3)
        self.assertEqual(r["meta"]["ad"], "anim.gif")
        self.assertIn("### Kare 2/3", r["metin"])
        self.assertIn("### Kare 3/3", r["metin"])


class EkFormatTestleri(unittest.TestCase):
    """HEIC/HEIF/AVIF: PIL + pillow_heif ile açılır, modele HER ZAMAN JPEG/PNG olarak yeniden kodlanır."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.td = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def test_pillow_heif_kayitli_ve_uzantilar(self):
        if gd._pillow_heif is None:
            self.skipTest("pillow-heif kurulu değil")
        self.assertIn(".heic", gd.DESTEKLENEN)
        self.assertIn(".heif", gd.DESTEKLENEN)
        self.assertIn(".avif", gd.DESTEKLENEN)
        self.assertEqual(gd._MIME[".heic"], "image/heic")
        self.assertEqual(gd._MIME[".heif"], "image/heif")
        self.assertEqual(gd._MIME[".avif"], "image/avif")
        self.assertIn("HEIF", gd.EK_DONUSTUR)
        self.assertIn("AVIF", gd.EK_DONUSTUR)

    def test_heic_rgb_jpeg_olarak_yeniden_kodlanir(self):
        heic = _heif_bayt("HEIF", "RGB")
        if heic is None:
            self.skipTest("pillow_heif HEIC yazamıyor")
        p = self.td / "foto.heic"
        p.write_bytes(heic)
        h = gd.gorsel_hazirla(p)
        self.assertEqual(h["mime"], "image/jpeg")
        self.assertTrue(h["bytes"].startswith(b"\xff\xd8"))  # JPEG sihri
        self.assertEqual(h["meta"]["format"], "HEIF")
        self.assertEqual((h["meta"]["width"], h["meta"]["height"]), (64, 48))
        self.assertTrue(h["meta"]["resized"])
        self.assertTrue(h["meta"]["encoded"])
        im = Image.open(io.BytesIO(h["bytes"]))
        self.assertEqual(im.format, "JPEG")
        self.assertEqual(im.size, (64, 48))
        # aciklama_uret: uri data:image/jpeg; model görseli JPEG olarak alır
        llm = FakeLLM("Bir HEIC fotoğraf: kırmızı zemin.")
        r = gd.aciklama_uret(p, llm=llm)
        self.assertIsNone(r["hata"])
        self.assertIn("kırmızı", r["metin"])
        uri = llm.cagri["files"][0]["uri"]
        self.assertTrue(uri.startswith("data:image/jpeg;base64,"))
        self.assertNotEqual(base64.b64decode(uri.split(",", 1)[1]), heic)  # ham HEIC gitmez
        self.assertEqual(r["meta"]["format"], "HEIF")
        self.assertEqual(r["meta"]["ext"], ".heic")
        self.assertTrue(r["meta"]["encoded"])
        md, meta = gd.md_kur("foto", "foto.heic", r["metin"], r["meta"])
        self.assertEqual(meta["format"], "HEIF")
        self.assertTrue(meta["encoded"])
        self.assertEqual(meta["kare"], 1)

    def test_heic_alfali_png_olarak_gonderilir(self):
        heic = _heif_bayt("HEIF", "RGBA")
        if heic is None:
            self.skipTest("pillow_heif RGBA HEIC yazamıyor")
        p = self.td / "seffaf.heic"
        p.write_bytes(heic)
        llm = FakeLLM()
        r = gd.aciklama_uret(p, llm=llm)
        self.assertIsNone(r["hata"])
        uri = llm.cagri["files"][0]["uri"]
        self.assertTrue(uri.startswith("data:image/png;base64,"))
        self.assertEqual(r["meta"]["format"], "HEIF")
        self.assertTrue(r["meta"]["encoded"])

    def test_heif_uzantisi_kabul_edilir_ve_bytes(self):
        heic = _heif_bayt("HEIF", "RGB")
        if heic is None:
            self.skipTest("pillow_heif HEIC yazamıyor")
        p = self.td / "taze.heif"
        p.write_bytes(heic)
        llm = FakeLLM()
        r = gd.aciklama_uret(p, llm=llm)
        self.assertIsNone(r["hata"])
        self.assertEqual(r["meta"]["ext"], ".heif")
        self.assertTrue(llm.cagri["files"][0]["uri"].startswith("data:image/jpeg;base64,"))
        llm2 = FakeLLM()
        rb = gd.aciklama_uret_bytes(heic, ad="gomulu.heic", uzanti=".heic", llm=llm2)
        self.assertIsNone(rb["hata"])
        self.assertEqual(rb["meta"]["ad"], "gomulu.heic")
        self.assertEqual(rb["meta"]["format"], "HEIF")
        self.assertTrue(rb["meta"]["encoded"])
        self.assertTrue(llm2.cagri["files"][0]["uri"].startswith("data:image/jpeg;base64,"))

    def test_avif_native_kayit_ile_yeniden_kodlanir(self):
        avif = _heif_bayt("AVIF", "RGB")
        if avif is None:
            self.skipTest("PIL/pillow-heif AVIF kaydedemiyor")
        p = self.td / "foto.avif"
        p.write_bytes(avif)
        h = gd.gorsel_hazirla(p)
        self.assertEqual(h["mime"], "image/jpeg")
        self.assertEqual(h["meta"]["format"], "AVIF")
        self.assertTrue(h["meta"]["encoded"])
        self.assertTrue(h["meta"]["resized"])
        llm = FakeLLM()
        r = gd.aciklama_uret(p, llm=llm)
        self.assertIsNone(r["hata"])
        self.assertTrue(llm.cagri["files"][0]["uri"].startswith("data:image/jpeg;base64,"))
        self.assertEqual(r["meta"]["format"], "AVIF")
        # RGBA AVIF → PNG
        avif_rgba = _heif_bayt("AVIF", "RGBA")
        if avif_rgba is not None:
            llm2 = FakeLLM()
            rb = gd.aciklama_uret_bytes(avif_rgba, uzanti=".avif", llm=llm2)
            self.assertIsNone(rb["hata"])
            self.assertTrue(llm2.cagri["files"][0]["uri"].startswith("data:image/png;base64,"))
            self.assertEqual(rb["meta"]["format"], "AVIF")

    def test_bozuk_heic_goruntu_acilamadi_hatasi(self):
        p = self.td / "bozuk.heic"
        p.write_bytes(b"bu bir heic degil")
        r = gd.aciklama_uret(p, llm=FakeLLM())
        self.assertEqual(r["metin"], "")
        self.assertIn("görsel açılamadı", r["hata"])
        self.assertEqual(r["meta"]["ext"], ".heic")


class AciklamaUretBytesTestleri(unittest.TestCase):
    """Bellekteki görsel baytları (ofis/pdf/ipynb/EPUB/HTML gömülü görselleri) dosyasız açıklanır."""

    def test_png_baytlari_data_uri_ile_gonderilir(self):
        veri = _png(40, 30)
        fake = FakeLLM("Görselde kırmızı bir dikdörtgen var.")
        r = gd.aciklama_uret_bytes(veri, ad="figur1.png", uzanti=".png", llm=fake)
        self.assertIsNone(r["hata"])
        self.assertIn("kırmızı", r["metin"])
        self.assertEqual(len(fake.cagri["files"]), 1)
        uri = fake.cagri["files"][0]["uri"]
        self.assertTrue(uri.startswith("data:image/png;base64,"))
        self.assertEqual(base64.b64decode(uri.split(",", 1)[1]), veri)  # küçük görsel ham gider
        self.assertEqual(r["meta"]["ext"], ".png")
        self.assertEqual(r["meta"]["ad"], "figur1.png")
        self.assertEqual(r["meta"]["format"], "PNG")
        self.assertEqual((r["meta"]["width"], r["meta"]["height"]), (40, 30))
        self.assertEqual(r["meta"]["kare"], 1)
        self.assertFalse(r["meta"]["resized"])
        self.assertIn("HARFİYEN yaz", fake.cagri["text"])

    def test_uzanti_noktasiz_ve_buyuk_bayt_kucultulur(self):
        if Image is None:
            self.skipTest("PIL yok")
        veri = _png(2600, 100)
        fake = FakeLLM()
        r = gd.aciklama_uret_bytes(bytearray(veri), ad="genis", uzanti="png", llm=fake)
        self.assertIsNone(r["hata"])
        self.assertTrue(r["meta"]["resized"])
        self.assertEqual(r["meta"]["ext"], ".png")
        uri = fake.cagri["files"][0]["uri"]
        self.assertTrue(uri.startswith("data:image/jpeg;base64,"))
        im = Image.open(io.BytesIO(base64.b64decode(uri.split(",", 1)[1])))
        self.assertLessEqual(max(im.size), 2000)

    def test_bozuk_bayt_hata_dondurur(self):
        if Image is None:
            self.skipTest("PIL yok")
        r = gd.aciklama_uret_bytes(b"bu bir resim degil", ad="bozuk.png", uzanti=".png", llm=FakeLLM())
        self.assertIsNotNone(r["hata"])
        self.assertEqual(r["metin"], "")
        self.assertIn("görsel açılamadı", r["hata"])
        self.assertEqual(r["meta"]["ext"], ".png")

    def test_bos_bayt_ve_desteklenmeyen_uzanti(self):
        r = gd.aciklama_uret_bytes(b"", uzanti=".png", llm=FakeLLM())
        self.assertIn("boş dosya", r["hata"])
        self.assertEqual(r["metin"], "")
        r2 = gd.aciklama_uret_bytes(_png(8, 8), uzanti=".exe", llm=FakeLLM())
        self.assertIn("desteklenmeyen", r2["hata"])
        self.assertEqual(r2["meta"]["ext"], ".exe")

    def test_api_hatasi_ve_gif_notu(self):
        veri = _gif(kare=2)
        if veri is None:
            self.skipTest("PIL yok")
        fake = FakeLLM()
        with _gif_env("1"):  # eski davranış: yalnız ilk kare + not
            r = gd.aciklama_uret_bytes(veri, ad="anim.gif", uzanti=".gif", llm=fake)
        self.assertIsNone(r["hata"])
        self.assertEqual(r["meta"]["kare"], 2)
        self.assertEqual(r["meta"]["not"], "GIF: 2 kare (ilk kare işlendi)")
        self.assertIn("GIF: 2 kare (ilk kare işlendi)", fake.cagri["text"])
        self.assertNotIn("kare_aciklama", r["meta"])
        r2 = gd.aciklama_uret_bytes(_png(8, 8), uzanti=".png", llm=FakeLLM(hata="API kapalı"))
        self.assertIn("API kapalı", r2["hata"])
        self.assertEqual(r2["metin"], "")


class TekCliTestleri(unittest.TestCase):
    """`--tek <dosya>`: tek görsel API'ye gider, açıklama stdout'a; hata stderr + rc 1."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.td = Path(self._tmp.name)
        self._eski_llm = gd._llm

    def tearDown(self):
        gd._llm = self._eski_llm
        self._tmp.cleanup()

    def _calistir(self, argv):
        cikti, hata = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(cikti), contextlib.redirect_stderr(hata):
            rc = gd.main(argv)
        return rc, cikti.getvalue(), hata.getvalue()

    def test_tek_basarili_stdout_a_yazar(self):
        p = self.td / "grafik.png"
        p.write_bytes(_png(32, 24))
        fake = FakeLLM("Grafikte mavi bir çubuk ve 12 etiketi var.")
        gd._llm = lambda: fake
        rc, cikti, hata = self._calistir(["--tek", str(p)])
        self.assertEqual(rc, 0)
        self.assertEqual(hata, "")
        self.assertIn("mavi bir çubuk ve 12 etiketi var.", cikti)
        # space argümanı gerekmez; geçici .txt vs. yazılmaz
        self.assertEqual(sorted(x.name for x in self.td.iterdir()), ["grafik.png"])
        self.assertIn("HARFİYEN yaz", fake.cagri["text"])

    def test_tek_api_hatasi_stderr_ve_rc1(self):
        p = self.td / "grafik.png"
        p.write_bytes(_png(16, 16))
        gd._llm = lambda: FakeLLM(hata="gateway kapalı")
        rc, cikti, hata = self._calistir(["--tek", str(p)])
        self.assertEqual(rc, 1)
        self.assertEqual(cikti, "")
        self.assertIn("gateway kapalı", hata)

    def test_tek_bozuk_dosya_stderr_ve_rc1(self):
        p = self.td / "bozuk.png"
        p.write_text("resim değil", encoding="utf-8")
        gd._llm = lambda: FakeLLM()
        rc, cikti, hata = self._calistir(["--tek", str(p)])
        self.assertEqual(rc, 1)
        self.assertEqual(cikti, "")
        self.assertIn("HATA:", hata)

    def test_tek_dosya_yok_rc1(self):
        gd._llm = lambda: FakeLLM()
        rc, cikti, hata = self._calistir(["--tek", str(self.td / "yok.png")])
        self.assertEqual(rc, 1)
        self.assertEqual(cikti, "")
        self.assertIn("bulunamadı", hata)

    def test_tek_desteklenmeyen_uzanti_stderr_rc1(self):
        p = self.td / "a.txt"
        p.write_text("x", encoding="utf-8")
        gd._llm = lambda: FakeLLM()
        rc, cikti, hata = self._calistir(["--tek", str(p)])
        self.assertEqual(rc, 1)
        self.assertIn("desteklenmeyen", hata)


class MdKurTestleri(unittest.TestCase):
    def test_uzun_aciklama_bloklara_bolunur(self):
        parcalar = [("Paragraf %d: " % i) + ("kelime " * 80) for i in range(12)]
        aciklama = "\n\n".join(parcalar)
        md, meta = gd.md_kur("gorsel-x", "gorsel-x.png", aciklama, {"ext": ".png", "format": "PNG", "width": 10, "height": 10})
        self.assertTrue(md.startswith("# gorsel-x.png"))
        import re
        isaretler = [int(x) for x in re.findall(r"<!--\s*s\.(\d+)\s*-->", md)]
        self.assertEqual(isaretler, list(range(1, len(isaretler) + 1)))
        self.assertGreaterEqual(len(isaretler), 2)
        self.assertEqual(meta["kind"], "image")
        self.assertEqual(meta["sayfa"], len(isaretler))
        self.assertEqual(meta["ext"], ".png")
        self.assertIn("## Görsel açıklaması", md)
        for b in re.split(r"<!--\s*s\.\d+\s*-->", md)[1:]:
            self.assertLessEqual(len(b.strip()), 2400 + 40)

    def test_uzun_tek_satir_karakterden_bolunur(self):
        bloklar = gd._bloklara_bol("x" * 5000, 2400)
        self.assertGreaterEqual(len(bloklar), 3)
        self.assertTrue(all(len(b) <= 2400 for b in bloklar))
        self.assertEqual(sum(len(b) for b in bloklar), 5000)

    def test_redaksiyon_uygulanir(self):
        sahte = "sk-" + "proj-" + "A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6"
        md, meta = gd.md_kur("g", "g.png", "Görselde bir anahtar var: " + sahte, {"ext": ".png"})
        self.assertNotIn(sahte, md)
        self.assertIn("[REDACTED:", md)
        self.assertGreaterEqual(meta["redacted"], 1)


class IsleTestleri(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.sp = Path(self._tmp.name) / "space"
        (self.sp / "sources" / "raw").mkdir(parents=True)

    def tearDown(self):
        self._tmp.cleanup()

    def test_gorseller_islenir_resume_ve_hata(self):
        raw = self.sp / "sources" / "raw"
        (raw / "a_gorsel.png").write_bytes(_png(32, 32))
        (raw / "b_gorsel.jpg").write_bytes(_png(40, 20, (10, 120, 200)))
        (raw / "notlar.txt").write_text("metin", encoding="utf-8")
        fake = FakeLLM("Görselde mavi bir dikdörtgen ve çizgiler var.")
        n = gd.isle(self.sp, sessiz=True, llm=fake)
        self.assertEqual(n, {"islenen": 2, "atlanan": 0, "hatali": 0})
        md = self.sp / "cleaned" / "a-gorsel" / "a-gorsel.md"
        self.assertTrue(md.is_file())
        meta = json.loads((self.sp / "cleaned" / "a-gorsel" / "_meta.json").read_text(encoding="utf-8"))
        self.assertEqual(meta["kind"], "image")
        self.assertEqual(meta["aciklama"], "ok")
        self.assertTrue((self.sp / "outputs" / "logs" / "gorsel_donustur.csv").is_file())
        self.assertIn("mavi bir dikdörtgen", md.read_text(encoding="utf-8"))
        # resume: ikinci koşu atlar
        n2 = gd.isle(self.sp, sessiz=True, llm=fake)
        self.assertEqual(n2["atlanan"], 2)
        # hata: dosya yine kaybolmaz
        (raw / "c_bozuk.png").write_text("resim değil", encoding="utf-8")
        n3 = gd.isle(self.sp, sessiz=True, llm=FakeLLM(hata="API kapalı"))
        self.assertEqual(n3["hatali"], 1)
        md3 = self.sp / "cleaned" / "c-bozuk" / "c-bozuk.md"
        self.assertTrue(md3.is_file())
        self.assertIn("Açıklama alınamadı", md3.read_text(encoding="utf-8"))
        meta3 = json.loads((self.sp / "cleaned" / "c-bozuk" / "_meta.json").read_text(encoding="utf-8"))
        self.assertEqual(meta3["kind"], "image")
        self.assertEqual(meta3["aciklama"], "hata")


class KovanLLMFilesTestleri(unittest.TestCase):
    def setUp(self):
        # .env'de KOVAN_LLM_API_KEY dolu olsa bile bu testler gateway yolunu (sahte _req) sınar
        yama = mock.patch.dict(os.environ, {"KOVAN_LLM_API_KEY": ""})
        yama.start()
        self.addCleanup(yama.stop)

    def test_ask_files_govdeye_eklenir_ve_yanit_doner(self):
        llm = kovan_llm.KovanLLM(base="http://127.0.0.1:1", poll_interval=0.01, poll_timeout=5)
        gelecek = int((time.time() + 60) * 1000)
        yakalanan = []
        llm.new_session = lambda directory=None: "ses_test"

        def sahte_req(path, body=None, timeout=60):
            if path.endswith("/prompt"):
                yakalanan.append(body)
                return {"data": {"id": "msg_1"}}
            return {"data": [
                {"type": "idle", "time": {"created": gelecek}, "outcome": "succeeded"},
                {"type": "assistant", "time": {"created": gelecek},
                 "content": [{"type": "text", "text": "Görselde kırmızı dikdörtgen var."}]},
            ]}

        llm._req = sahte_req
        r = llm.ask("betimle", files=[{"uri": "data:image/png;base64,AAAA"}])
        self.assertEqual(r["text"], "Görselde kırmızı dikdörtgen var.")
        self.assertEqual(yakalanan[0]["files"], [{"uri": "data:image/png;base64,AAAA"}])
        self.assertEqual(yakalanan[0]["delivery"], "queue")

    def test_ask_files_yoksa_alan_gonderilmez(self):
        llm = kovan_llm.KovanLLM(base="http://127.0.0.1:1", poll_interval=0.01, poll_timeout=5)
        gelecek = int((time.time() + 60) * 1000)
        yakalanan = []
        llm.new_session = lambda directory=None: "ses_test"

        def sahte_req(path, body=None, timeout=60):
            if path.endswith("/prompt"):
                yakalanan.append(body)
                return {"data": {"id": "msg_1"}}
            return {"data": [
                {"type": "idle", "time": {"created": gelecek}, "outcome": "succeeded"},
                {"type": "assistant", "time": {"created": gelecek},
                 "content": [{"type": "text", "text": "OK"}]},
            ]}

        llm._req = sahte_req
        r = llm.ask("selam")
        self.assertEqual(r["text"], "OK")
        self.assertNotIn("files", yakalanan[0])


if __name__ == "__main__":
    unittest.main()

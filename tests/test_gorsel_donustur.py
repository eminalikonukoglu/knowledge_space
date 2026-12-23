# -*- coding: utf-8 -*-
"""gorsel_donustur testleri: gorsel hazirlama/kucultme, API cagrisi (sahte LLM), md/meta, isle, KovanLLM.files."""
import base64
import io
import json
import sys
import tempfile
import time
import unittest
from pathlib import Path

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

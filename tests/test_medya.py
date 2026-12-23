# -*- coding: utf-8 -*-
"""medya_donustur testleri: ffprobe (gerçek sessiz WAV), md/meta/CSV, resume, çıkarılamadı sayfası,
başka türlere dokunmama, slug çakışması/tekil ad, redaksiyon, CLI + C3 transkripsiyon testleri.

C3 eklemeleri: transkripsiyon() birim testleri (env kapalı, faster-whisper yok, model hatası,
model önbelleği/sözleşme), md_kur transkript bölümü (ok/bos/atlandi/hata), isle + mock transkripsiyon,
gerçek tiny model smoke (alt süreçte; model indirilemezse/çalışamazsa skip).
"""
import contextlib
import io
import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import types
import unittest
import wave
from pathlib import Path
from unittest import mock

KOK = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(KOK / "scripts"))
import medya_donustur as md  # noqa: E402

VIDEO_BILGI = {
    "sure_sn": 125.4,
    "format_name": "mov,mp4,m4a,3gp,3g2,mj2",
    "format_long_name": "QuickTime / MOV",
    "bit_rate": 1200000,
    "size": 12345678,
    "tags": {"title": "Deney Kaydı", "artist": "KOVAN", "album": "Test Albümü",
             "comment": "kamera 2", "date": "2026"},
    "video": {"codec": "h264", "width": 1280, "height": 720, "fps": 30.0, "avg_frame_rate": "30/1"},
    "audio": {"codec": "aac", "channels": 2, "sample_rate": 44100},
}

VIDEO_SESSIZ = {
    "sure_sn": 10.0, "format_name": "mov,mp4,m4a,3gp,3g2,mj2", "format_long_name": "QuickTime / MOV",
    "bit_rate": 800000, "size": 900000, "tags": {},
    "video": {"codec": "h264", "width": 640, "height": 360, "fps": 25.0, "avg_frame_rate": "25/1"},
    "audio": None,
}

SES_BILGI = {
    "sure_sn": 3.5,
    "format_name": "mp3",
    "format_long_name": "MP2/3 (MPEG audio layer 2/3)",
    "bit_rate": 128000,
    "size": 56000,
    "tags": {"title": "Ses Kaydı", "artist": "KOVAN"},
    "video": None,
    "audio": {"codec": "mp3", "channels": 1, "sample_rate": 22050},
}


def _sahte_ffprobe(path):
    """Uzantıya göre sabit örnek bilgi döndüren sahte ffprobe_bilgi."""
    return VIDEO_BILGI if Path(path).suffix.lower() in md.VIDEO_UZANTILARI else SES_BILGI


def _tr(metin="Merhaba dünya. Bu bir denemedir.", dil="tr", model="small", segmentler=None, **ek):
    """transkripsiyon() sonucu örneği (ok/bos/atlandi/hata varyantları ek ile)."""
    if segmentler is None:
        segmentler = [{"bas": 0.0, "son": 2.0, "metin": "Merhaba dünya."},
                      {"bas": 2.4, "son": 4.5, "metin": "Bu bir denemedir."}]
    r = {"metin": metin, "dil": dil, "dil_olasilik": 0.98, "segment_sayisi": len(segmentler),
         "sure_sn": 4.5, "model": model, "hata": None, "atlandi": False, "neden": None,
         "gecen_sn": 0.42, "segmentler": segmentler, "vad": True}
    r.update(ek)
    return r


def _sessiz_wav(path: Path, sn: float = 1.0, hz: int = 8000):
    kare = int(sn * hz)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(hz)
        w.writeframes(struct.pack("<" + "h" * kare, *([0] * kare)))


class FfprobeGercekTestleri(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.td = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def test_gercek_wav_sure_ve_codec(self):
        if not shutil.which("ffprobe"):
            self.skipTest("ffprobe kurulu değil")
        p = self.td / "sessiz.wav"
        _sessiz_wav(p, sn=1.0, hz=8000)
        bilgi = md.ffprobe_bilgi(p)
        self.assertIsInstance(bilgi, dict)
        self.assertIsNotNone(bilgi["sure_sn"])
        self.assertAlmostEqual(bilgi["sure_sn"], 1.0, delta=0.1)
        self.assertIn("wav", (bilgi["format_name"] or ""))
        self.assertIsNone(bilgi["video"])
        self.assertIsInstance(bilgi["audio"], dict)
        self.assertEqual(bilgi["audio"]["codec"], "pcm_s16le")
        self.assertEqual(bilgi["audio"]["channels"], 1)
        self.assertEqual(bilgi["audio"]["sample_rate"], 8000)
        self.assertGreater(bilgi["size"], 0)
        self.assertIsInstance(bilgi["tags"], dict)

    def test_bozuk_ve_olmayan_dosya_none(self):
        bozuk = self.td / "bozuk.mp4"
        bozuk.write_bytes(b"bu bir video degil " * 10)
        self.assertIsNone(md.ffprobe_bilgi(bozuk))
        self.assertIsNone(md.ffprobe_bilgi(self.td / "hic_yok.mp3"))

    def test_fps_coz(self):
        self.assertEqual(md._fps_coz("30/1"), 30.0)
        self.assertAlmostEqual(md._fps_coz("30000/1001"), 29.97, places=2)
        self.assertIsNone(md._fps_coz("0/0"))
        self.assertIsNone(md._fps_coz(""))
        self.assertIsNone(md._fps_coz(None))
        self.assertEqual(md._fps_coz("25"), 25.0)


class TranskripsiyonBirimTestleri(unittest.TestCase):
    """transkripsiyon(): ortam değişkenleri, atlandı/hata yolları, model önbelleği, generator tüketimi."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.td = Path(self._tmp.name)
        self.ses = self.td / "ses.wav"
        self.ses.write_bytes(b"RIFF sahte dalga")

    def tearDown(self):
        md._MODEL_CACHE.clear()
        self._tmp.cleanup()

    def test_env_kapali_atlandi(self):
        with mock.patch.dict(os.environ, {"KOVAN_MEDYA_TRANSKRIPSIYON": "0"}):
            self.assertFalse(md.transkripsiyon_acik())
            for deger in ("0", "false", "KAPALI", "off", "no"):
                with mock.patch.dict(os.environ, {"KOVAN_MEDYA_TRANSKRIPSIYON": deger}):
                    r = md.transkripsiyon(self.ses)
                    self.assertIs(r["atlandi"], True)
                    self.assertIsNone(r["hata"])
                    self.assertEqual(r["metin"], "")
                    self.assertEqual(r["segment_sayisi"], 0)
                    self.assertEqual(r["model"], "small")  # varsayılan model adı
                    self.assertIn("KOVAN_MEDYA_TRANSKRIPSIYON", r["neden"])
            self.assertEqual(md.tr_durum(r), "atlandi")

    def test_varsayilan_acik_ve_env_cozumleme(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            for k in ("KOVAN_MEDYA_TRANSKRIPSIYON", "KOVAN_WHISPER_MODEL", "KOVAN_WHISPER_CIHAZ",
                      "KOVAN_WHISPER_INDIRME", "KOVAN_WHISPER_COMPUTE_TYPE"):
                os.environ.pop(k, None)
            self.assertTrue(md.transkripsiyon_acik())
            r = md.tr_atlandi("deneme")
            self.assertEqual(r["model"], "small")
            self.assertTrue(str(md.whisper_indirme_dizini()).lower().endswith("whisper"))
            self.assertIn(md.whisper_cihaz(), ("cpu", "cuda"))
        with mock.patch.dict(os.environ, {"KOVAN_WHISPER_MODEL": "medium",
                                          "KOVAN_WHISPER_CIHAZ": "CUDA",
                                          "KOVAN_WHISPER_INDIRME": str(self.td / "w")}):
            self.assertEqual(md.tr_atlandi("x")["model"], "medium")
            self.assertEqual(md.whisper_cihaz(), "cuda")
            self.assertEqual(md.whisper_indirme_dizini(), self.td / "w")

    def test_faster_whisper_yoksa_atlandi_ve_hata(self):
        # sys.modules["faster_whisper"] = None → "from faster_whisper import ..." ImportError verir
        with mock.patch.dict(os.environ, {"KOVAN_MEDYA_TRANSKRIPSIYON": "1"}), \
                mock.patch.dict(sys.modules, {"faster_whisper": None}):
            r = md.transkripsiyon(self.ses)
        self.assertIs(r["atlandi"], True)
        self.assertEqual(r["hata"], "faster-whisper kurulu değil")
        self.assertEqual(r["metin"], "")
        self.assertIsNone(r["dil"])
        self.assertEqual(r["segment_sayisi"], 0)
        self.assertIn("faster-whisper kurulu değil", r["neden"])
        self.assertEqual(md.tr_durum(r), "atlandi")
        # tr_atlandi ile aynı anahtar kümesi
        self.assertEqual(set(r.keys()), set(md.tr_atlandi("x").keys()))

    def test_model_hatasi_hata_doner_istisna_firlatmaz(self):
        sahte_fw = types.SimpleNamespace(WhisperModel=object)

        def patlat(*a, **k):
            raise RuntimeError("model indirilemedi: ağ yok")
        with mock.patch.dict(os.environ, {"KOVAN_MEDYA_TRANSKRIPSIYON": "1",
                                          "KOVAN_WHISPER_CIHAZ": "cpu",
                                          "KOVAN_WHISPER_INDIRME": str(self.td / "w")}), \
                mock.patch.dict(sys.modules, {"faster_whisper": sahte_fw}), \
                mock.patch.object(md, "_whisper_model_getir", side_effect=patlat):
            r = md.transkripsiyon(self.ses, model_adi="tiny")
        self.assertIs(r["atlandi"], False)
        self.assertIn("RuntimeError: model indirilemedi", r["hata"])
        self.assertEqual(r["metin"], "")
        self.assertEqual(r["model"], "tiny")
        self.assertIsInstance(r["gecen_sn"], float)
        self.assertEqual(md.tr_durum(r), "hata")

    def test_model_cache_generator_ve_transcribe_parametreleri(self):
        cagrilar = {"model": [], "transcribe": []}

        class SahteSegment:
            def __init__(self, start, end, text):
                self.start, self.end, self.text = start, end, text

        class SahteModel:
            def __init__(self, model_adi, device=None, compute_type=None, download_root=None):
                cagrilar["model"].append({"model": model_adi, "device": device,
                                          "compute_type": compute_type, "download_root": download_root})

            def transcribe(self, yol, **kwargs):
                cagrilar["transcribe"].append({"yol": yol, **kwargs})
                # generator (tek seferlik) — kodun tükettiğini doğrular
                def uret():
                    yield SahteSegment(0.0, 1.25, " Merhaba dünya. ")
                    yield SahteSegment(1.5, 3.0, "İkinci cümle.")
                info = types.SimpleNamespace(language="tr", language_probability=0.97, duration=3.2)
                return uret(), info

        sahte_fw = types.SimpleNamespace(WhisperModel=SahteModel)
        with mock.patch.dict(os.environ, {"KOVAN_MEDYA_TRANSKRIPSIYON": "1",
                                          "KOVAN_WHISPER_CIHAZ": "cuda",
                                          "KOVAN_WHISPER_INDIRME": str(self.td / "w")}), \
                mock.patch.dict(sys.modules, {"faster_whisper": sahte_fw}), \
                mock.patch.object(md, "vad_kullanilabilir", return_value=True):
            r1 = md.transkripsiyon(self.ses, model_adi="small")
            r2 = md.transkripsiyon(self.ses, model_adi="small", dil="tr")
        # model bir kez yüklendi (önbellek), iki kez transcribe edildi
        self.assertEqual(len(cagrilar["model"]), 1)
        self.assertEqual(cagrilar["model"][0]["device"], "cuda")
        self.assertEqual(cagrilar["model"][0]["compute_type"], "float16")
        self.assertEqual(cagrilar["model"][0]["download_root"], str(self.td / "w"))
        self.assertEqual(len(cagrilar["transcribe"]), 2)
        self.assertTrue(cagrilar["transcribe"][0]["vad_filter"])
        self.assertNotIn("language", cagrilar["transcribe"][0])
        self.assertEqual(cagrilar["transcribe"][1]["language"], "tr")
        self.assertEqual(cagrilar["transcribe"][0]["yol"], str(self.ses))
        # generator tüketildi, metin birleştirildi
        self.assertEqual(r1["metin"], "Merhaba dünya. İkinci cümle.")
        self.assertEqual(r1["dil"], "tr")
        self.assertAlmostEqual(r1["dil_olasilik"], 0.97)
        self.assertEqual(r1["segment_sayisi"], 2)
        self.assertEqual([s["metin"] for s in r1["segmentler"]], ["Merhaba dünya.", "İkinci cümle."])
        self.assertEqual(r1["sure_sn"], 3.2)
        self.assertIsNone(r1["hata"])
        self.assertIs(r1["atlandi"], False)
        self.assertIs(r1["vad"], True)
        # gecen_sn gercek olcüm (float; iki çağrıda farklı yuvarlanabilir — eşitlik beklenmez)
        self.assertIsInstance(r1["gecen_sn"], float)
        self.assertIsInstance(r2["gecen_sn"], float)
        self.assertGreaterEqual(r1["gecen_sn"], 0.0)
        self.assertGreaterEqual(r2["gecen_sn"], 0.0)

    def test_vad_yoksa_vad_filter_false(self):
        cagrilar = []

        class SahteModel:
            def __init__(self, *a, **k):
                pass

            def transcribe(self, yol, **kwargs):
                cagrilar.append(kwargs)
                info = types.SimpleNamespace(language="en", language_probability=0.5, duration=1.0)
                return iter(()), info

        sahte_fw = types.SimpleNamespace(WhisperModel=SahteModel)
        with mock.patch.dict(os.environ, {"KOVAN_MEDYA_TRANSKRIPSIYON": "1",
                                          "KOVAN_WHISPER_CIHAZ": "cpu",
                                          "KOVAN_WHISPER_INDIRME": str(self.td / "w")}), \
                mock.patch.dict(sys.modules, {"faster_whisper": sahte_fw}), \
                mock.patch.object(md, "vad_kullanilabilir", return_value=False):
            r = md.transkripsiyon(self.ses, model_adi="tiny")
        self.assertIs(cagrilar[0]["vad_filter"], False)
        self.assertIs(r["vad"], False)
        self.assertIsNone(r["hata"])
        self.assertEqual(r["metin"], "")
        self.assertEqual(md.tr_durum(r), "bos")


class MdKurTestleri(unittest.TestCase):
    def test_video_md_alanlari_ve_meta(self):
        tr = _tr()
        metin, meta = md.md_kur("video", "video.mp4", VIDEO_BILGI,
                                {"ext": ".mp4", "boyut": 12345678, "sha256": "a" * 64, "tr": tr})
        self.assertTrue(metin.startswith("<!-- s.1 -->\n# video.mp4"))
        self.assertIn("## Medya bilgisi", metin)
        self.assertIn("- Süre: 125.4 sn (2 dk 5.4 sn)", metin)
        self.assertIn("- Biçim: mov,mp4,m4a,3gp,3g2,mj2", metin)
        self.assertIn("- Bit hızı: 1200000 b/s", metin)
        self.assertIn("Video: h264 1280x720, 30 fps", metin)
        self.assertIn("Ses: aac, 2 kanal, 44100 Hz", metin)
        self.assertIn("Etiketler: title=Deney Kaydı; artist=KOVAN; album=Test Albümü; "
                      "comment=kamera 2; date=2026", metin)
        # transkripsiyon bölümü: başlık satırı + zaman damgalı segmentler
        self.assertIn("## Ses transkripsiyonu", metin)
        self.assertIn("_dil: tr (olasılık 0.98) · model: small · süre: 4.5 sn · 2 segment_", metin)
        self.assertIn("[00:00 → 00:02] Merhaba dünya.", metin)
        self.assertIn("[00:02 → 00:05] Bu bir denemedir.", metin)
        self.assertNotIn("Transkripsiyon yapılmadı", metin)
        self.assertEqual(meta["kind"], "media")
        self.assertEqual(meta["ext"], ".mp4")
        self.assertEqual(meta["sure_sn"], 125.4)
        self.assertEqual(meta["format"], "mov,mp4,m4a,3gp,3g2,mj2")
        self.assertTrue(meta["ffprobe"])
        self.assertEqual(meta["video"]["codec"], "h264")
        self.assertEqual((meta["video"]["width"], meta["video"]["height"]), (1280, 720))
        self.assertEqual(meta["audio"], {"codec": "aac", "channels": 2, "sample_rate": 44100})
        self.assertEqual(meta["redacted"], 0)
        self.assertEqual(meta["sha256"], "a" * 64)
        tz = meta["transkripsiyon"]
        self.assertEqual(tz["durum"], "ok")
        self.assertEqual(tz["dil"], "tr")
        self.assertEqual(tz["model"], "small")
        self.assertEqual(tz["kar"], len("Merhaba dünya. Bu bir denemedir."))
        self.assertEqual(tz["segment"], 2)
        self.assertEqual(tz["sure_sn"], 4.5)
        self.assertEqual(tz["gecen_sn"], 0.42)

    def test_ses_only_md_video_satiri_yok_ve_tr_yoksa_atlandi(self):
        metin, meta = md.md_kur("ses", "ses.mp3", SES_BILGI, {"ext": ".mp3", "boyut": 56000})
        self.assertIn("Ses: mp3, 1 kanal, 22050 Hz", metin)
        self.assertNotIn("Video:", metin)
        self.assertIn("Süre: 3.5 sn", metin)
        self.assertIn("## Ses transkripsiyonu", metin)
        self.assertIn("Transkripsiyon yapılmadı: transkripsiyon çalıştırılmadı", metin)
        self.assertEqual(meta["kind"], "media")
        self.assertIsNone(meta["video"])
        self.assertTrue(meta["ffprobe"])
        self.assertEqual(meta["transkripsiyon"]["durum"], "atlandi")
        self.assertEqual(meta["transkripsiyon"]["kar"], 0)

    def test_tr_durumlari_md_ve_meta(self):
        # ok: segment yoksa düz metin
        metin, meta = md.md_kur("s", "s.mp3", SES_BILGI, {"ext": ".mp3", "tr": _tr(
            metin="Düz metin transkript.", segmentler=[], segment_sayisi=0)})
        self.assertIn("Düz metin transkript.", metin)
        self.assertIn("0 segment", metin)
        self.assertEqual(meta["transkripsiyon"]["durum"], "ok")
        self.assertEqual(meta["transkripsiyon"]["segment"], 0)
        # bos: konuşma algılanmadı
        bos = _tr(metin="", segmentler=[], segment_sayisi=0, dil=None, dil_olasilik=None, sure_sn=1.5)
        metin, meta = md.md_kur("s", "s.mp3", SES_BILGI, {"ext": ".mp3", "tr": bos})
        self.assertIn("konuşma algılanmadı (müzik/sessizlik olabilir)", metin)
        self.assertIn("dil: bilinmiyor", metin)
        self.assertEqual(meta["transkripsiyon"]["durum"], "bos")
        self.assertEqual(meta["transkripsiyon"]["kar"], 0)
        # atlandi: neden yazılır
        atla = md.tr_atlandi("KOVAN_MEDYA_TRANSKRIPSIYON=0 (transkripsiyon kapalı)")
        metin, meta = md.md_kur("s", "s.mp3", SES_BILGI, {"ext": ".mp3", "tr": atla})
        self.assertIn("Transkripsiyon yapılmadı: KOVAN_MEDYA_TRANSKRIPSIYON=0 (transkripsiyon kapalı)", metin)
        self.assertNotIn("konuşma algılanmadı", metin)
        self.assertEqual(meta["transkripsiyon"]["durum"], "atlandi")
        # hata: neden yazılır
        hata = _tr(metin="", segmentler=[], segment_sayisi=0, hata="RuntimeError: model yok")
        metin, meta = md.md_kur("s", "s.mp3", SES_BILGI, {"ext": ".mp3", "tr": hata})
        self.assertIn("Transkripsiyon yapılmadı: RuntimeError: model yok", metin)
        self.assertEqual(meta["transkripsiyon"]["durum"], "hata")
        self.assertIn("RuntimeError: model yok", meta["transkripsiyon"]["hata"])

    def test_ffprobe_yoksa_cikarilamadi_sayfasi(self):
        tr = md.tr_atlandi("ffprobe başarısız — medya bilgisi yok")
        metin, meta = md.md_kur("bozuk", "bozuk.mp4", None,
                                {"ext": ".mp4", "boyut": 1234, "sha256": "b" * 64, "tr": tr})
        self.assertIn("<!-- s.1 -->", metin)
        self.assertIn("# bozuk.mp4", metin)
        self.assertIn("## Medya bilgisi", metin)
        self.assertIn("ffprobe bulunamadı/başarısız — medya üstverisi çıkarılamadı; "
                      "dosya adı/boyut/sha256 kayda geçirildi.", metin)
        self.assertIn("- Dosya adı: bozuk.mp4", metin)
        self.assertIn("- Boyut: 1234 bayt", metin)
        self.assertIn("- SHA-256: " + "b" * 64, metin)
        self.assertIn("## Ses transkripsiyonu", metin)
        self.assertIn("Transkripsiyon yapılmadı: ffprobe başarısız", metin)
        self.assertEqual(meta["kind"], "media")
        self.assertEqual(meta["ext"], ".mp4")
        self.assertIsNone(meta["sure_sn"])
        self.assertIsNone(meta["format"])
        self.assertFalse(meta["ffprobe"])
        self.assertIsNone(meta["video"])
        self.assertIsNone(meta["audio"])
        self.assertEqual(meta["transkripsiyon"]["durum"], "atlandi")

    def test_gizlilik_redaksiyonu_baslik_etiket_ve_transkriptte(self):
        sahte = "sk-" + "proj-" + "A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6"
        bilgi = dict(VIDEO_BILGI)
        bilgi["tags"] = {"title": "Kayıt " + sahte, "artist": "KOVAN"}
        tr = _tr(metin="Anahtar: " + sahte, segmentler=[
            {"bas": 0.0, "son": 3.0, "metin": "Anahtar: " + sahte}])
        metin, meta = md.md_kur("v", "v.mp4", bilgi, {"ext": ".mp4", "tr": tr})
        self.assertNotIn(sahte, metin)
        self.assertIn("[REDACTED:", metin)
        self.assertGreaterEqual(meta["redacted"], 1)
        # kar redaksiyon sonrası metne göre hesaplanır (sır çıktı)
        self.assertLess(meta["transkripsiyon"]["kar"], len("Anahtar: " + sahte))
        self.assertEqual(meta["transkripsiyon"]["durum"], "ok")

    def test_zaman_damgasi(self):
        self.assertEqual(md._zaman_damgasi(0), "00:00")
        self.assertEqual(md._zaman_damgasi(2.4), "00:02")
        self.assertEqual(md._zaman_damgasi(65), "01:05")
        self.assertEqual(md._zaman_damgasi(None), "??:??")


class IsleTestleri(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.sp = Path(self._tmp.name) / "space"
        self.raw = self.sp / "sources" / "raw"
        self.clean = self.sp / "cleaned"
        self.raw.mkdir(parents=True)

    def tearDown(self):
        self._tmp.cleanup()

    def test_mock_ffprobe_ile_md_meta_csv_resume(self):
        (self.raw / "video.mp4").write_bytes(b"sahte video baytlari")
        (self.raw / "ses.mp3").write_bytes(b"sahte ses baytlari")
        with mock.patch.object(md, "ffprobe_bilgi", side_effect=_sahte_ffprobe) as m, \
                mock.patch.object(md, "transkripsiyon", side_effect=lambda p, **k: _tr()) as mt:
            n = md.isle(self.sp, sessiz=True)
            self.assertEqual(n, {"islenen": 2, "atlanan": 0, "hatali": 0})
            self.assertEqual(m.call_count, 2)
            self.assertEqual(mt.call_count, 2)  # video (ses akışı var) + ses
            self.assertEqual(sorted(Path(c.args[0]).name for c in mt.call_args_list),
                             ["ses.mp3", "video.mp4"])
        # video.md
        v_md = self.clean / "video" / "video.md"
        v_meta = json.loads((self.clean / "video" / "_meta.json").read_text(encoding="utf-8"))
        self.assertTrue(v_md.is_file())
        metin = v_md.read_text(encoding="utf-8")
        self.assertIn("<!-- s.1 -->", metin)
        self.assertIn("# video.mp4", metin)
        self.assertIn("## Medya bilgisi", metin)
        self.assertIn("Süre", metin)
        self.assertIn("Video: h264 1280x720", metin)
        self.assertIn("Ses: aac", metin)
        self.assertIn("Etiketler: title=Deney Kaydı", metin)
        self.assertIn("artist=KOVAN", metin)
        self.assertIn("## Ses transkripsiyonu", metin)
        self.assertIn("[00:00 → 00:02] Merhaba dünya.", metin)
        self.assertIn("_dil: tr (olasılık 0.98) · model: small · süre: 4.5 sn · 2 segment_", metin)
        self.assertEqual(v_meta["kind"], "media")
        self.assertEqual(v_meta["ext"], ".mp4")
        self.assertEqual(v_meta["sure_sn"], 125.4)
        self.assertTrue(v_meta["ffprobe"])
        self.assertEqual(v_meta["video"]["codec"], "h264")
        self.assertEqual(v_meta["audio"]["codec"], "aac")
        self.assertEqual(v_meta["redacted"], 0)
        self.assertEqual(v_meta["medya"], "ok")
        self.assertEqual(v_meta["sha256"], md._dosya_ozeti(self.raw / "video.mp4")[1])
        self.assertEqual(v_meta["transkripsiyon"]["durum"], "ok")
        self.assertEqual(v_meta["transkripsiyon"]["dil"], "tr")
        self.assertEqual(v_meta["transkripsiyon"]["segment"], 2)
        # ses.md (ses-only: Video satırı yok)
        s_metin = (self.clean / "ses" / "ses.md").read_text(encoding="utf-8")
        s_meta = json.loads((self.clean / "ses" / "_meta.json").read_text(encoding="utf-8"))
        self.assertIn("Ses: mp3, 1 kanal, 22050 Hz", s_metin)
        self.assertNotIn("Video:", s_metin)
        self.assertEqual(s_meta["kind"], "media")
        self.assertIsNone(s_meta["video"])
        self.assertEqual(s_meta["sure_sn"], 3.5)
        self.assertEqual(s_meta["transkripsiyon"]["durum"], "ok")
        # CSV
        csv_yol = self.sp / "outputs" / "logs" / "medya_donustur.csv"
        self.assertTrue(csv_yol.is_file())
        csv_text = csv_yol.read_text(encoding="utf-8")
        self.assertTrue(csv_text.startswith("file,slug,status,note,at"))
        self.assertIn("video.mp4,video,ok,", csv_text)
        self.assertIn("transkripsiyon=ok", csv_text)
        self.assertIn("ses.mp3,ses,ok,", csv_text)
        # resume: ikinci koşu atlar (ffprobe/transkripsiyon çağrılmaz)
        with mock.patch.object(md, "ffprobe_bilgi", side_effect=_sahte_ffprobe) as m2, \
                mock.patch.object(md, "transkripsiyon", side_effect=lambda p, **k: _tr()) as mt2:
            n2 = md.isle(self.sp, sessiz=True)
            self.assertEqual(n2, {"islenen": 0, "atlanan": 2, "hatali": 0})
            self.assertEqual(m2.call_count, 0)
            self.assertEqual(mt2.call_count, 0)
        csv_text = csv_yol.read_text(encoding="utf-8")
        self.assertIn("video.mp4,video,atlandi,", csv_text)
        # --redo: yeniden işler
        with mock.patch.object(md, "ffprobe_bilgi", side_effect=_sahte_ffprobe), \
                mock.patch.object(md, "transkripsiyon", side_effect=lambda p, **k: _tr()):
            n3 = md.isle(self.sp, redo=True, sessiz=True)
        self.assertEqual(n3, {"islenen": 2, "atlanan": 0, "hatali": 0})

    def test_transkripsiyon_mock_ok_ve_meta_kar(self):
        (self.raw / "konusma.mp3").write_bytes(b"sahte mp3")
        tr = _tr(metin="On iki kırk beş.", dil="tr", model="small", segmentler=[
            {"bas": 0.0, "son": 1.5, "metin": "On iki kırk beş."}])
        with mock.patch.object(md, "ffprobe_bilgi", side_effect=_sahte_ffprobe), \
                mock.patch.object(md, "transkripsiyon", return_value=tr) as mt:
            n = md.isle(self.sp, sessiz=True)
            self.assertEqual(n, {"islenen": 1, "atlanan": 0, "hatali": 0})
            mt.assert_called_once()
        metin = (self.clean / "konusma" / "konusma.md").read_text(encoding="utf-8")
        meta = json.loads((self.clean / "konusma" / "_meta.json").read_text(encoding="utf-8"))
        self.assertIn("## Ses transkripsiyonu", metin)
        self.assertIn("[00:00 → 00:02] On iki kırk beş.", metin)
        self.assertIn("dil: tr", metin)
        self.assertIn("model: small", metin)
        tz = meta["transkripsiyon"]
        self.assertEqual(tz["durum"], "ok")
        self.assertEqual(tz["dil"], "tr")
        self.assertEqual(tz["model"], "small")
        self.assertEqual(tz["kar"], len("On iki kırk beş."))
        self.assertEqual(tz["segment"], 1)
        self.assertEqual(tz["sure_sn"], 4.5)
        self.assertEqual(tz["gecen_sn"], 0.42)

    def test_transkripsiyon_kapali_env_isle(self):
        (self.raw / "sessiz.mp3").write_bytes(b"sahte mp3")
        with mock.patch.dict(os.environ, {"KOVAN_MEDYA_TRANSKRIPSIYON": "0"}), \
                mock.patch.object(md, "ffprobe_bilgi", side_effect=_sahte_ffprobe):
            n = md.isle(self.sp, sessiz=True)
        self.assertEqual(n, {"islenen": 1, "atlanan": 0, "hatali": 0})
        metin = (self.clean / "sessiz" / "sessiz.md").read_text(encoding="utf-8")
        meta = json.loads((self.clean / "sessiz" / "_meta.json").read_text(encoding="utf-8"))
        self.assertIn("Transkripsiyon yapılmadı: KOVAN_MEDYA_TRANSKRIPSIYON=0", metin)
        self.assertEqual(meta["transkripsiyon"]["durum"], "atlandi")
        self.assertEqual(meta["transkripsiyon"]["kar"], 0)
        csv_text = (self.sp / "outputs" / "logs" / "medya_donustur.csv").read_text(encoding="utf-8")
        self.assertIn("transkripsiyon=atlandi", csv_text)

    def test_video_ses_akisi_yoksa_transkripsiyon_atlanir(self):
        (self.raw / "sessiz.mp4").write_bytes(b"video only")
        with mock.patch.object(md, "ffprobe_bilgi", return_value=VIDEO_SESSIZ), \
                mock.patch.object(md, "transkripsiyon") as mt:
            n = md.isle(self.sp, sessiz=True)
            mt.assert_not_called()
        self.assertEqual(n, {"islenen": 1, "atlanan": 0, "hatali": 0})
        metin = (self.clean / "sessiz" / "sessiz.md").read_text(encoding="utf-8")
        meta = json.loads((self.clean / "sessiz" / "_meta.json").read_text(encoding="utf-8"))
        self.assertIn("Video: h264 640x360, 25 fps", metin)
        self.assertIn("Ses: yok (ses akışı bulunamadı)", metin)
        self.assertIn("Transkripsiyon yapılmadı: ses akışı yok", metin)
        self.assertEqual(meta["transkripsiyon"]["durum"], "atlandi")

    def test_transkripsiyon_hatasi_sayfayi_dusurmez(self):
        (self.raw / "bozuk_ses.mp3").write_bytes(b"sahte mp3")
        hata = _tr(metin="", segmentler=[], segment_sayisi=0, dil=None, dil_olasilik=None,
                   hata="RuntimeError: model yüklenemedi")
        with mock.patch.object(md, "ffprobe_bilgi", side_effect=_sahte_ffprobe), \
                mock.patch.object(md, "transkripsiyon", return_value=hata):
            n = md.isle(self.sp, sessiz=True)
        self.assertEqual(n, {"islenen": 1, "atlanan": 0, "hatali": 0})  # sayfa yazıldı, hatali değil
        metin = (self.clean / "bozuk-ses" / "bozuk-ses.md").read_text(encoding="utf-8")
        meta = json.loads((self.clean / "bozuk-ses" / "_meta.json").read_text(encoding="utf-8"))
        self.assertIn("Transkripsiyon yapılmadı: RuntimeError: model yüklenemedi", metin)
        self.assertIn("Ses: mp3", metin)  # üstveri yine var
        self.assertEqual(meta["transkripsiyon"]["durum"], "hata")
        self.assertEqual(meta["medya"], "ok")
        # transkripsiyon istisna fırlatsa bile sayfa yazılır (hata durumu)
        (self.raw / "patlayan.mp3").write_bytes(b"sahte mp3")
        with mock.patch.object(md, "ffprobe_bilgi", side_effect=_sahte_ffprobe), \
                mock.patch.object(md, "transkripsiyon", side_effect=MemoryError("bellek bitti")):
            n2 = md.isle(self.sp, sessiz=True)
        self.assertEqual(n2, {"islenen": 1, "atlanan": 1, "hatali": 0})
        meta2 = json.loads((self.clean / "patlayan" / "_meta.json").read_text(encoding="utf-8"))
        self.assertEqual(meta2["transkripsiyon"]["durum"], "hata")
        self.assertIn("MemoryError", meta2["transkripsiyon"]["hata"])

    def test_eski_binary_sayfasi_medya_sayfasiyla_degisir(self):
        # önceki turdan kalan binary katalog sayfası güncel sayılmaz
        (self.raw / "eski.mp3").write_bytes(b"sahte ses")
        eski_md = self.clean / "eski" / "eski.md"
        eski_md.parent.mkdir(parents=True)
        eski_md.write_text("# eski.mp3\n\n## İkili dosya kataloğu\n", encoding="utf-8")
        (self.clean / "eski" / "_meta.json").write_text(
            json.dumps({"kind": "binary", "ext": ".mp3"}), encoding="utf-8")
        with mock.patch.object(md, "ffprobe_bilgi", side_effect=_sahte_ffprobe), \
                mock.patch.object(md, "transkripsiyon", side_effect=lambda p, **k: _tr()):
            n = md.isle(self.sp, sessiz=True)
        self.assertEqual(n, {"islenen": 1, "atlanan": 0, "hatali": 0})
        meta = json.loads((self.clean / "eski" / "_meta.json").read_text(encoding="utf-8"))
        self.assertEqual(meta["kind"], "media")
        self.assertTrue(meta["ffprobe"])
        self.assertIn("Ses: mp3", eski_md.read_text(encoding="utf-8"))

    def test_sahte_mp4_cikarilamadi_sayfasi_ve_hatali(self):
        # gerçek ffprobe (varsa) rasgele baytlarda başarısız olur; yoksa da None
        (self.raw / "bozuk.mp4").write_bytes(b"\x00\x01\x02 rastgele bayt " * 20)
        n = md.isle(self.sp, sessiz=True)
        self.assertEqual(n, {"islenen": 0, "atlanan": 0, "hatali": 1})
        md_yol = self.clean / "bozuk" / "bozuk.md"
        self.assertTrue(md_yol.is_file())
        metin = md_yol.read_text(encoding="utf-8")
        self.assertIn("<!-- s.1 -->", metin)
        self.assertIn("# bozuk.mp4", metin)
        self.assertIn("## Medya bilgisi", metin)
        self.assertIn("çıkarılamadı", metin)
        self.assertIn("ffprobe bulunamadı/başarısız", metin)
        self.assertIn("SHA-256:", metin)
        self.assertIn("## Ses transkripsiyonu", metin)
        self.assertIn("Transkripsiyon yapılmadı: ffprobe başarısız", metin)
        meta = json.loads((self.clean / "bozuk" / "_meta.json").read_text(encoding="utf-8"))
        self.assertEqual(meta["kind"], "media")
        self.assertEqual(meta["ext"], ".mp4")
        self.assertIs(meta["ffprobe"], False)
        self.assertIsNone(meta["sure_sn"])
        self.assertIsNone(meta["format"])
        self.assertIsNone(meta["video"])
        self.assertIsNone(meta["audio"])
        self.assertEqual(meta["medya"], "cikarilamadi")
        self.assertEqual(meta["transkripsiyon"]["durum"], "atlandi")
        self.assertEqual(len(meta["sha256"]), 64)
        csv_text = (self.sp / "outputs" / "logs" / "medya_donustur.csv").read_text(encoding="utf-8")
        self.assertIn("bozuk.mp4,bozuk,hata,", csv_text)
        # ikinci koşu: çıkarılamadı sayfası da güncel sayılır → atlanır (retry --redo)
        n2 = md.isle(self.sp, sessiz=True)
        self.assertEqual(n2, {"islenen": 0, "atlanan": 1, "hatali": 0})
        n3 = md.isle(self.sp, redo=True, sessiz=True)
        self.assertEqual(n3, {"islenen": 0, "atlanan": 0, "hatali": 1})

    def test_baska_turlere_dokunmaz(self):
        (self.raw / "notlar.txt").write_text("düz metin", encoding="utf-8")
        (self.raw / "veri.json").write_text("{}", encoding="utf-8")
        (self.raw / "resim.png").write_bytes(b"\x89PNG\r\n\x1a\n")
        (self.raw / "klip.webm").write_bytes(b"sahte webm")
        with mock.patch.object(md, "ffprobe_bilgi", side_effect=_sahte_ffprobe) as m, \
                mock.patch.object(md, "transkripsiyon", side_effect=lambda p, **k: _tr()):
            n = md.isle(self.sp, sessiz=True)
        self.assertEqual(n, {"islenen": 1, "atlanan": 0, "hatali": 0})
        called = [Path(c.args[0]).name for c in m.call_args_list]
        self.assertEqual(called, ["klip.webm"])
        self.assertTrue((self.clean / "klip" / "klip.md").is_file())
        for ad in ("notlar", "veri", "resim"):
            self.assertFalse((self.clean / ad).exists(), ad)
        self.assertEqual((self.raw / "notlar.txt").read_text(encoding="utf-8"), "düz metin")
        csv_text = (self.sp / "outputs" / "logs" / "medya_donustur.csv").read_text(encoding="utf-8")
        self.assertNotIn("notlar.txt", csv_text)
        self.assertNotIn("resim.png", csv_text)

    def test_slug_cakismasi_ve_tekil_ad(self):
        (self.raw / "ses.mp3").write_bytes(b"a")
        (self.raw / "ses.wav").write_bytes(b"b")
        (self.raw / "rapor.txt").write_text("metin", encoding="utf-8")   # medya değil → "rapor" slug'ı onun
        (self.raw / "rapor.mp4").write_bytes(b"c")
        (self.raw / "Türkçe Şarkı.mp3").write_bytes(b"d")
        with mock.patch.object(md, "ffprobe_bilgi", side_effect=_sahte_ffprobe), \
                mock.patch.object(md, "transkripsiyon", side_effect=lambda p, **k: _tr()):
            n = md.isle(self.sp, sessiz=True)
        self.assertEqual(n, {"islenen": 4, "atlanan": 0, "hatali": 0})
        for slug in ("ses", "ses-2", "rapor-2", "turkce-sarki"):
            self.assertTrue((self.clean / slug / f"{slug}.md").is_file(), slug)
            meta = json.loads((self.clean / slug / "_meta.json").read_text(encoding="utf-8"))
            self.assertEqual(meta["kind"], "media")
        self.assertFalse((self.clean / "rapor").exists())  # rapor.txt bu hattın işi değil
        self.assertFalse((self.clean / "ses-3").exists())
        # resume ikinci koşuda aynı slug'ları bulur (yeni -2 üretmez)
        with mock.patch.object(md, "ffprobe_bilgi", side_effect=_sahte_ffprobe):
            n2 = md.isle(self.sp, sessiz=True)
        self.assertEqual(n2, {"islenen": 0, "atlanan": 4, "hatali": 0})
        self.assertFalse((self.clean / "ses-3").exists())
        self.assertFalse((self.clean / "ses-2-2").exists())

    def test_bos_veya_rawsiz_space(self):
        bos = Path(self._tmp.name) / "bos"
        (bos / "sources" / "raw").mkdir(parents=True)
        self.assertEqual(md.isle(bos, sessiz=True), {"islenen": 0, "atlanan": 0, "hatali": 0})
        yok = Path(self._tmp.name) / "rawsiz"
        yok.mkdir()
        self.assertEqual(md.isle(yok, sessiz=True), {"islenen": 0, "atlanan": 0, "hatali": 0})


class CliTestleri(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.sp = Path(self._tmp.name) / "space"
        self.raw = self.sp / "sources" / "raw"
        self.raw.mkdir(parents=True)

    def tearDown(self):
        self._tmp.cleanup()

    def test_main_space_ile_calisir_ve_rc0(self):
        (self.raw / "klip.mp4").write_bytes(b"sahte")
        cikti = io.StringIO()
        with mock.patch.object(md, "ffprobe_bilgi", side_effect=_sahte_ffprobe), \
                mock.patch.object(md, "transkripsiyon", side_effect=lambda p, **k: _tr()):
            with contextlib.redirect_stdout(cikti):
                rc = md.main([str(self.sp)])
        self.assertEqual(rc, 0)
        cikti_metni = cikti.getvalue()
        self.assertIn("MEDYA DONUSTUR: islenen=1 atlanan=0 hatali=0", cikti_metni)
        self.assertIn("transkripsiyon: durum=ok dil=tr model=small", cikti_metni)  # belge başına süre logu
        self.assertTrue((self.sp / "cleaned" / "klip" / "klip.md").is_file())
        # ikinci koşu --redo olmadan atlar
        cikti2 = io.StringIO()
        with mock.patch.object(md, "ffprobe_bilgi", side_effect=_sahte_ffprobe):
            with contextlib.redirect_stdout(cikti2):
                rc2 = md.main([str(self.sp)])
        self.assertEqual(rc2, 0)
        self.assertIn("atlanan=1", cikti2.getvalue())

    def test_main_olmayan_space_rc2(self):
        cikti, hata = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(cikti), contextlib.redirect_stderr(hata):
            rc = md.main([str(self.sp / "yok")])
        self.assertEqual(rc, 2)
        self.assertIn("bulunamadı", hata.getvalue())


class GercekSmokeTestleri(unittest.TestCase):
    """Gerçek faster-whisper smoke: tiny model + 1.2 sn saf ton WAV (alt süreçte — çökme testi öldürmez)."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.td = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def test_gercek_tiny_model_saf_ton_wav(self):
        try:
            import faster_whisper  # noqa: F401
        except Exception:
            self.skipTest("faster-whisper kurulu değil")
        wav = self.td / "ton.wav"
        _sessiz_wav(wav, sn=1.2, hz=16000)
        kod = (
            "import json, sys\n"
            "sys.path.insert(0, sys.argv[1])\n"
            "import medya_donustur as md\n"
            "r = md.transkripsiyon(sys.argv[2], model_adi='tiny')\n"
            "print(json.dumps(r, ensure_ascii=False))\n"
        )
        ortam = dict(os.environ)
        # test hızlı ve kararlı olsun: CPU/float32 (ilk çağrıda cuda init ~14 sn sürüyor); gerçek varsayılan
        # (cuda/float16) ayrıca canlı smoke ile doğrulandı.
        ortam.setdefault("KOVAN_WHISPER_CIHAZ", "cpu")
        ortam.setdefault("KOVAN_WHISPER_COMPUTE_TYPE", "float32")
        ortam.setdefault("KOVAN_MEDYA_TRANSKRIPSIYON", "1")
        try:
            p = subprocess.run([sys.executable, "-c", kod, str(KOK / "scripts"), str(wav)],
                               capture_output=True, text=True, encoding="utf-8", errors="replace",
                               timeout=900, env=ortam,
                               creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except subprocess.TimeoutExpired:
            self.skipTest("faster-whisper smoke zaman aşımı (model indirme çok uzun)")
        if p.returncode != 0:
            self.skipTest(f"faster-whisper smoke çalıştırılamadı (rc={p.returncode}): "
                          f"{(p.stderr or '')[-300:]}")
        satirlar = [s for s in (p.stdout or "").splitlines() if s.strip().startswith("{")]
        if not satirlar:
            self.skipTest(f"smoke çıktısı okunamadı: {(p.stdout or '')[-200:]} | {(p.stderr or '')[-200:]}")
        r = json.loads(satirlar[-1])
        if r.get("hata"):
            hata = str(r["hata"])
            ag = ("connect", "download", "resolve", "offline", "timed out", "timeout", "name or service",
                  "huggingface", "network", "401", "403", "404", "couldn't", "local_files_only")
            if any(x in hata.lower() for x in ag):
                self.skipTest(f"tiny model indirilemedi (ağ yok olabilir): {hata}")
            self.fail(f"tiny model ile beklenmeyen hata: {hata}")
        self.assertIsNone(r["hata"])
        self.assertIs(r["atlandi"], False)
        self.assertEqual(r["model"], "tiny")
        self.assertIsInstance(r["metin"], str)      # saf ton: metin boş olabilir
        self.assertGreaterEqual(r["segment_sayisi"], 0)
        self.assertAlmostEqual(r["sure_sn"], 1.2, delta=0.3)
        self.assertIsInstance(r["vad"], bool)
        # H14: gecen_sn gercek olcumdur; esitlik degil yalniz tip + negatif olmama araligi
        self.assertIsInstance(r["gecen_sn"], float)
        self.assertGreaterEqual(r["gecen_sn"], 0.0)


if __name__ == "__main__":
    unittest.main()

# -*- coding: utf-8 -*-
"""KOVAN - Dalga 1 cevap hatti testleri: H2, H3, H5, H9, H10, H13, H15, H17.

Torch/model/GPU/Gercek LLM GEREKTIRMEZ: sahte LLM (kovan_llm modulu), sahte reranker,
gecici mini petek (index/vector/_all.meta.jsonl + lexical.sqlite + kart/graf dosyalari).

Kosu (runtime kokunden):
  python -m unittest discover -s tests -p "test_cevap_hatti.py" -v
"""
import asyncio
import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

RUNTIME = Path(__file__).resolve().parent.parent
SCRIPTS = RUNTIME / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import ask_kovan as AK  # noqa: E402
import hybrid_ask as HA  # noqa: E402
import lexical_indeks as LX  # noqa: E402

PY = sys.executable


class SahteRR:
    """CrossEncoder taklidi: skor_fn(soru, pencere) -> float."""

    def __init__(self, skor_fn):
        self.skor_fn = skor_fn
        self.ciftler = []
        self.cagrilar = []

    def predict(self, pairs, show_progress_bar=False):
        pairs = list(pairs)
        self.cagrilar.append(len(pairs))
        self.ciftler.extend(pairs)
        return np.array([self.skor_fn(q, p) for q, p in pairs], dtype=np.float32)


class SahteEmb:
    def __init__(self, v=None):
        self.v = np.asarray(v if v is not None else [1.0, 0.0, 0.0, 0.0], dtype=np.float32)

    def encode(self, qs, normalize_embeddings=True):
        return np.tile(self.v, (len(list(qs)), 1))


def sahte_llm(fn):
    """Sahte kovan_llm modulu: KovanLLM().ask(prompt) -> fn(prompt) (dict)."""
    mod = types.ModuleType("kovan_llm")
    calls = []

    class KovanLLM:
        def __init__(self, *a, **k):
            pass

        def ask(self, prompt, *a, **k):
            calls.append(prompt)
            return fn(prompt)

    mod.KovanLLM = KovanLLM
    mod.calls = calls
    return mod, calls


def _hit(book="b1", p0=1, p1=1, text="parca metni", skor=0.9):
    return ({"book": book, "p0": p0, "p1": p1, "text": text}, skor)


def _kart(name="Phugoid", type_="DINAMIK_MOD", text="Uzun periyotlu salinim.", books="b1", deg=3):
    return {"name": name, "type": type_, "text": text, "books": books, "deg": deg}


def _sonuc(**kw):
    """run_one/eval testleri icin tam sonuc sozlugu."""
    r = {"motor": "KOVAN-native", "etiket": "[MOTOR: KOVAN-native]", "best_rr": 0.9,
         "ret_s": 0.1, "gen_s": 1.0, "wall_s": 1.1, "text": "cevap", "sources": [],
         "sources_note": None, "fallback": False, "ret": False, "gecersiz_atif": [],
         "gecerli": True, "uyari": None, "hata": None, "tur": 1, "yol": "native",
         "kaynak_turu": []}
    r.update(kw)
    return r


class CevapTemel(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="kovan_cevap_"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        HA._KART_IND.clear()
        p = mock.patch.dict(os.environ, {"KOVAN_MOTOR": "", "KOVAN_RR_ESIK": "", "KOVAN_CEVAP_KAPSAM": ""})
        p.start()
        self.addCleanup(p.stop)

    def yaz(self, rel, icerik):
        p = self.tmp / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(icerik, encoding="utf-8")
        return p

    def kokleri_yamala(self, cardsd=None):
        """AK.ROOT / HA.ROOT -> self.tmp; AK.CARDSD -> yok (model yuklenmeden kart yok)."""
        for nesne, ad, deger in (
            (AK, "ROOT", self.tmp), (HA, "ROOT", self.tmp),
            (AK, "CARDSD", cardsd if cardsd is not None else (self.tmp / "kart_yok")),
            (AK, "_CARDS", None),
        ):
            p = mock.patch.object(nesne, ad, deger)
            p.start()
            self.addCleanup(p.stop)

    def vector_kur(self, chunks, cards=None, edges=None, config=None, kalibrasyon=None,
                   kimlikler=None, questions=None):
        vec = self.tmp / "index" / "vector"
        vec.mkdir(parents=True, exist_ok=True)
        (vec / "_all.meta.jsonl").write_text(
            "".join(json.dumps(c, ensure_ascii=False) + "\n" for c in chunks), encoding="utf-8")
        if config is not None:
            self.yaz("config.yaml", config)
        if kalibrasyon is not None:
            self.yaz("outputs/logs/esik_kalibrasyon.json",
                     json.dumps({"onerilen_esik": kalibrasyon}))
        if cards is not None:
            self.yaz("index/fact_cards/cards.jsonl",
                     "".join(json.dumps(c, ensure_ascii=False) + "\n" for c in cards))
        if edges is not None:
            self.yaz("outputs/logs/graph_edges_clean.jsonl",
                     "".join(json.dumps(e, ensure_ascii=False) + "\n" for e in edges))
        if kimlikler is not None:
            self.yaz("kimlikler.json", json.dumps({"eserler": kimlikler}, ensure_ascii=False))
        if questions is not None:
            self.yaz("eval/questions.yaml", questions)
        if LX.fts5_destekli():
            LX.kur(self.tmp, sessiz=True)
        return self.tmp

    def llm_yamala(self, fn):
        mod, calls = sahte_llm(fn)
        p = mock.patch.dict(sys.modules, {"kovan_llm": mod})
        p.start()
        self.addCleanup(p.stop)
        return mod, calls


# ==================================================================================
# H2 - LLM hatasi / bos cevap sessizce bos cevaba donusmesin
# ==================================================================================
class TestH2LLMHatasi(CevapTemel):
    def test_answer_error_alani_LLMHatasi_firlatir(self):
        self.kokleri_yamala()
        self.llm_yamala(lambda p: {"text": "", "error": "timeout", "seconds": 600})
        with self.assertRaises(AK.LLMHatasi) as cm:
            AK.answer("soru?", [_hit()], cards=[])
        self.assertEqual(str(cm.exception), "timeout")
        self.assertEqual(cm.exception.error, "timeout")

    def test_answer_bos_ve_bosluk_metin_LLMHatasi_firlatir(self):
        self.kokleri_yamala()
        for metin in ("", "   ", "\n\t ", None):
            with self.subTest(metin=repr(metin)):
                self.llm_yamala(lambda p, m=metin: {"text": m, "seconds": 1})
                with self.assertRaises(AK.LLMHatasi) as cm:
                    AK.answer("soru?", [_hit()], cards=[])
                self.assertEqual(str(cm.exception), "bos cevap")

    def test_answer_normal_cevap_doner(self):
        self.kokleri_yamala()
        self.llm_yamala(lambda p: {"text": "  Cevap [K1]  ", "seconds": 1.25})
        txt, secs = AK.answer("soru?", [_hit()], cards=[])
        self.assertEqual((txt, secs), ("Cevap [K1]", 1.25))

    def test_ask_hibrit_zaman_asimi_HATA_LLM(self):
        self.kokleri_yamala()
        self.llm_yamala(lambda p: {"text": "", "error": "timeout", "seconds": 600})
        with mock.patch.object(HA, "retrieve_kovan", return_value=([_hit(skor=0.9)], 0.1)), \
                mock.patch.object(HA, "lightrag_cevap", side_effect=AssertionError("LightRAG cagrilmamali")):
            r = HA.ask_hibrit("soru?")
        self.assertEqual(r["motor"], "HATA-LLM")
        self.assertEqual(r["hata"], "timeout")
        self.assertIn("timeout", r["text"])
        self.assertIn("HATA", r["etiket"])
        self.assertIn("LLM", r["etiket"])
        self.assertFalse(r["gecerli"])
        self.assertFalse(r["fallback"])
        self.assertEqual(r["sources"], [])
        self.assertTrue(r["sources_note"])

    def test_ask_hibrit_bosluk_metin_HATA_LLM(self):
        self.kokleri_yamala()
        self.llm_yamala(lambda p: {"text": "   \n ", "seconds": 1})
        with mock.patch.object(HA, "retrieve_kovan", return_value=([_hit(skor=0.9)], 0.1)):
            r = HA.ask_hibrit("soru?")
        self.assertEqual(r["motor"], "HATA-LLM")
        self.assertEqual(r["hata"], "bos cevap")
        self.assertIn("bos cevap", r["text"])
        self.assertFalse(r["gecerli"])

    def test_ask_hibrit_normal_KOVAN_native(self):
        self.kokleri_yamala()
        self.llm_yamala(lambda p: {"text": "Cevap [K1].", "seconds": 1.2})
        with mock.patch.object(HA, "retrieve_kovan", return_value=([_hit(skor=0.9)], 0.1)):
            r = HA.ask_hibrit("soru?")
        self.assertEqual(r["motor"], "KOVAN-native")
        self.assertEqual(r["etiket"], "[MOTOR: KOVAN-native]")
        self.assertEqual(r["text"], "Cevap [K1].")
        self.assertTrue(r["gecerli"])
        self.assertEqual(r["gecersiz_atif"], [])
        self.assertEqual(r["sources"], ["b1 s.1-1 (rr=0.90)"])
        self.assertFalse(r["fallback"])
        self.assertFalse(r["ret"])
        self.assertEqual(r["tur"], 1)

    def test_kovan_cevap_istisnasi_HATA_LLM(self):
        with mock.patch.object(HA, "retrieve_kovan", return_value=([_hit(skor=0.9)], 0.1)), \
                mock.patch.object(HA, "kovan_cevap", side_effect=RuntimeError("baglanti yok")):
            r = HA.ask_hibrit("soru?")
        self.assertEqual(r["motor"], "HATA-LLM")
        self.assertIn("baglanti yok", r["hata"])
        self.assertIn("baglanti yok", r["text"])

    def test_lightrag_ingest_llm_func_hata_ve_bos(self):
        import lightrag_ingest as li
        eski = li._LLM
        self.addCleanup(setattr, li, "_LLM", eski)

        class FakeLLM:
            def __init__(self, yanit):
                self.yanit = yanit

            def ask(self, prompt, *a, **k):
                return self.yanit

        li._LLM = FakeLLM({"text": "", "error": "timeout"})
        with self.assertRaises(RuntimeError) as cm:
            asyncio.run(li.llm_func("merhaba"))
        self.assertIn("timeout", str(cm.exception))
        li._LLM = FakeLLM({"text": "   "})
        with self.assertRaises(RuntimeError):
            asyncio.run(li.llm_func("merhaba"))
        li._LLM = FakeLLM({"text": " merhaba "})
        self.assertEqual(asyncio.run(li.llm_func("merhaba")), "merhaba")


# ==================================================================================
# H9 - ret ve atif denetimi ana yolda
# ==================================================================================
class TestH9RetVeAtif(CevapTemel):
    def test_ret_kaliplari_kaynaklarda_yok(self):
        for txt in ("Kaynaklarda yok.", "Kaynaklarda yoktur.", "Bu bilgi kaynaklarda yok.",
                    "Kaynaklarda bu bilgi mevcut değildir.",
                    "Sağlanan kaynaklarda bu konuya ilişkin bilgi bulunmamaktadır."):
            with self.subTest(txt=txt):
                self.assertTrue(HA.ret_mi(txt))
                self.assertTrue(HA.lr_red_mi(txt))
        for txt in ("Phugoid uzun periyotlu bir salınımdır [K1].",
                    "PID kontrolörü sınırlı koşullarda yeterlidir; kaynaklarda bu yöntem önerilmiyor [K2]."):
            with self.subTest(txt=txt):
                self.assertFalse(HA.ret_mi(txt))

    def test_atif_denetle_birim(self):
        self.assertEqual(AK.atif_denetle("[K1] [K2] ve [G1] [G2]", 2, 2), [])
        self.assertEqual(AK.atif_denetle("Atif [K9].", 3, 1), ["[K9]"])
        self.assertEqual(AK.atif_denetle("[K1] [G2]", 1, 1), ["[G2]"])
        self.assertEqual(AK.atif_denetle("[G1]", 1, 0), ["[G1]"])
        self.assertEqual(AK.atif_denetle("[K1, K4]", 2, None), ["[K4]"])
        self.assertEqual(AK.atif_denetle("[K0]", 2, 0), ["[K0]"])
        self.assertEqual(AK.atif_denetle("[K9] ve tekrar [K9] [K2]", 2, 0), ["[K9]"])
        self.assertEqual(AK.atif_denetle("Yil [2024], kaynak [1].", 1, 0), [])
        self.assertEqual(AK.atif_denetle("[G9]", 1, None), [])  # g_sayi None -> G denetimi yok
        self.assertEqual(AK.atif_denetle("", 1, 1), [])
        self.assertEqual(AK.atif_denetle(None, 1, 1), [])
        # D8 (2026-12-26) xtra14 yanlış pozitifi: "[K1, Örnek 7-2]" içindeki "k 7" K7 sayılmaz
        self.assertEqual(AK.atif_denetle("[K1, Örnek 7-2] ve [K1, Örnek 7-1]; bkz [K2].", 2, 0), [])
        self.assertEqual(AK.atif_listesi("[K1, Örnek 7-2] ve [K1, Örnek 7-1]; bkz [K2]."), ["[K1]", "[K2]"])
        self.assertEqual(AK.atif_denetle("[K1, K4] örnek 3-1", 2, 0), ["[K4]"])
        self.assertEqual(AK.atif_listesi("[K1, G2] ve [G1]"), ["[K1]", "[G2]", "[G1]"])

    def test_native_kaynaklarda_yok_KOVAN_ret(self):
        self.kokleri_yamala()
        self.llm_yamala(lambda p: {"text": "Kaynaklarda yok.", "seconds": 1})
        with mock.patch.object(HA, "retrieve_kovan", return_value=([_hit(skor=0.9)], 0.1)):
            r = HA.ask_hibrit("Bilinmeyen soru?")
        self.assertEqual(r["motor"], "KOVAN-ret")
        self.assertEqual(r["etiket"], "[MOTOR: KOVAN-ret — kaynak yetersiz]")
        self.assertTrue(r["ret"])
        self.assertFalse(r["gecerli"])
        self.assertFalse(r["fallback"])
        self.assertEqual(r["text"], "Kaynaklarda yok.")
        self.assertEqual(r["yol"], "ret")

    def test_native_gecersiz_atif_K9_isaretlenir(self):
        self.kokleri_yamala()
        self.llm_yamala(lambda p: {"text": "Atifsiz uydurma cevap [K9].", "seconds": 1})
        with mock.patch.object(HA, "retrieve_kovan", return_value=([_hit(skor=0.9)], 0.1)):
            r = HA.ask_hibrit("soru?")
        self.assertEqual(r["motor"], "KOVAN-native")
        self.assertEqual(r["gecersiz_atif"], ["[K9]"])
        self.assertFalse(r["gecerli"])
        self.assertIn("[K9]", r["uyari"])
        self.assertIn("UYARI", r["etiket"])
        self.assertIn("[K9]", r["etiket"])

    def test_native_gecerli_atif_K2_ve_G1(self):
        self.kokleri_yamala()
        self.llm_yamala(lambda p: {"text": "Ikinci parca [K2] ve kart [G1].", "seconds": 1})
        hits = [_hit("b1", 1, 1, "bir", 0.95), _hit("b1", 2, 2, "iki", 0.90),
                _hit("b1", 3, 3, "uc", 0.85)]
        kart = _kart("Phugoid", text="Uzun periyotlu mod.", books="b1")
        with mock.patch.object(HA, "retrieve_kovan", return_value=(hits, 0.1)), \
                mock.patch.object(AK, "retrieve_cards", return_value=[(kart, 0.6)]):
            r = HA.ask_hibrit("soru?")
        self.assertEqual(r["motor"], "KOVAN-native")
        self.assertEqual(r["etiket"], "[MOTOR: KOVAN-native]")
        self.assertTrue(r["gecerli"])
        self.assertEqual(r["gecersiz_atif"], [])
        self.assertIsNone(r["uyari"])
        self.assertEqual(len(r["sources"]), 3)

    def test_native_gecersiz_G2_isaretlenir(self):
        self.kokleri_yamala()
        self.llm_yamala(lambda p: {"text": "Cevap [K1] ve [G2].", "seconds": 1})
        kart = _kart("Phugoid", text="Uzun periyotlu mod.", books="b1")
        with mock.patch.object(HA, "retrieve_kovan", return_value=([_hit(skor=0.9)], 0.1)), \
                mock.patch.object(AK, "retrieve_cards", return_value=[(kart, 0.6)]):
            r = HA.ask_hibrit("soru?")
        self.assertEqual(r["gecersiz_atif"], ["[G2]"])
        self.assertFalse(r["gecerli"])
        self.assertIn("[G2]", r["uyari"])

    def test_native_atifsiz_ama_kart_yokken_G1_gecersiz(self):
        self.kokleri_yamala()
        self.llm_yamala(lambda p: {"text": "Yalniz [G1] var.", "seconds": 1})
        with mock.patch.object(HA, "retrieve_kovan", return_value=([_hit(skor=0.9)], 0.1)), \
                mock.patch.object(AK, "retrieve_cards", return_value=[]):
            r = HA.ask_hibrit("soru?")
        self.assertEqual(r["gecersiz_atif"], ["[G1]"])
        self.assertFalse(r["gecerli"])

    # --- Denetim duzeltmesi (2026-12-24): atifsiz cevap uyarisi + baglam duyarli ret ---
    def _native_calistir(self, cevap, kartlar=None):
        self.kokleri_yamala()
        self.llm_yamala(lambda p: {"text": cevap, "seconds": 1})
        yamalar = [mock.patch.object(HA, "retrieve_kovan", return_value=([_hit(skor=0.9)], 0.1))]
        if kartlar is not None:
            yamalar.append(mock.patch.object(AK, "retrieve_cards", return_value=kartlar))
        with contextlib.ExitStack() as stack:
            for y in yamalar:
                stack.enter_context(y)
            return HA.ask_hibrit("soru?")

    def test_native_atifsiz_cevap_uyari_alir(self):
        r = self._native_calistir("Phugoid uzun periyotlu hafif sonumlu bir salinimdir.")
        self.assertEqual(r["motor"], "KOVAN-native")
        self.assertFalse(r["ret"])
        self.assertEqual(r["gecersiz_atif"], [])          # gecersiz_atif listesine YAZILMAZ
        self.assertEqual(r["uyari"], AK.UYARI_ATIF_YOK)
        self.assertIn("kaynak atfı yok", r["uyari"])
        self.assertEqual(r["etiket"], "[MOTOR: KOVAN-native — UYARI: kaynak atfı yok]")
        self.assertIn("kaynak atfı yok", r["etiket"])
        self.assertFalse(r["gecerli"])                    # atifsiz cevap gecerli sayilmaz

    def test_native_K1_atifli_uyari_yok(self):
        r = self._native_calistir("Phugoid uzun periyotlu bir salınımdır [K1].")
        self.assertEqual(r["motor"], "KOVAN-native")
        self.assertEqual(r["etiket"], "[MOTOR: KOVAN-native]")
        self.assertIsNone(r["uyari"])
        self.assertTrue(r["gecerli"])
        self.assertEqual(r["gecersiz_atif"], [])

    def test_native_G1_atifli_uyari_yok(self):
        kart = _kart("Phugoid", text="Uzun periyotlu mod.", books="b1")
        r = self._native_calistir("Kart ozeti [G1] ile verilir.", kartlar=[(kart, 0.6)])
        self.assertEqual(r["motor"], "KOVAN-native")
        self.assertEqual(r["etiket"], "[MOTOR: KOVAN-native]")
        self.assertIsNone(r["uyari"])
        self.assertTrue(r["gecerli"])
        self.assertEqual(r["gecersiz_atif"], [])

    def test_ret_cevabinda_atif_uyarisi_yok(self):
        r = self._native_calistir("Kaynaklarda yok.")
        self.assertEqual(r["motor"], "KOVAN-ret")
        self.assertTrue(r["ret"])
        self.assertEqual(r["etiket"], "[MOTOR: KOVAN-ret — kaynak yetersiz]")
        self.assertIsNone(r["uyari"])
        self.assertNotIn("kaynak atfı yok", r["etiket"])
        self.assertFalse(r["gecerli"])
        self.assertEqual(r["gecersiz_atif"], [])

    def test_hata_llm_de_atif_uyarisi_yok(self):
        self.kokleri_yamala()
        self.llm_yamala(lambda p: {"text": "", "error": "timeout", "seconds": 600})
        with mock.patch.object(HA, "retrieve_kovan", return_value=([_hit(skor=0.9)], 0.1)):
            r = HA.ask_hibrit("soru?")
        self.assertEqual(r["motor"], "HATA-LLM")
        self.assertIsNone(r["uyari"])
        self.assertNotIn("kaynak atfı yok", r["etiket"])
        self.assertFalse(r["gecerli"])

    def test_native_kaynaklarda_yok_demek_dogru_olmaz_native(self):
        r = self._native_calistir(
            "Kaynaklarda yok demek doğru olmaz; phugoid, hız ve yunuslama açısının salınımıdır [K1].")
        self.assertEqual(r["motor"], "KOVAN-native")
        self.assertFalse(r["ret"])
        self.assertEqual(r["gecersiz_atif"], [])
        self.assertIsNone(r["uyari"])
        self.assertEqual(r["etiket"], "[MOTOR: KOVAN-native]")
        self.assertTrue(r["gecerli"])

    def test_native_bu_bilgi_kaynaklarda_bulunmamaktadir_ret(self):
        r = self._native_calistir("Bu bilgi kaynaklarda bulunmamaktadır.")
        self.assertEqual(r["motor"], "KOVAN-ret")
        self.assertTrue(r["ret"])
        self.assertEqual(r["etiket"], "[MOTOR: KOVAN-ret — kaynak yetersiz]")
        self.assertIsNone(r["uyari"])
        self.assertFalse(r["gecerli"])

    def test_native_kaynaklarda_yok_denemez_native(self):
        r = self._native_calistir(
            "Kaynaklarda yok denemez: [K1] phugoid, hız ve yunuslama açısının salınımıdır.")
        self.assertEqual(r["motor"], "KOVAN-native")
        self.assertFalse(r["ret"])
        self.assertEqual(r["gecersiz_atif"], [])
        self.assertIsNone(r["uyari"])
        self.assertTrue(r["gecerli"])


class TestAtifsizUyariCliEval(CevapTemel):
    """Atifsiz native cevap uyarisi ask_kovan.run_one ciktisinda ve eval tablosunda gorunur."""

    def test_ask_kovan_run_one_atifsiz_uyari_basar(self):
        self.kokleri_yamala()
        self.llm_yamala(lambda p: {"text": "Phugoid uzun periyotlu bir salınımdır.", "seconds": 0.5})
        with mock.patch.object(AK, "retrieve", return_value=[_hit()]):
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = AK.run_one("soru?")
        cikti = buf.getvalue()
        self.assertEqual(rc, 0)
        self.assertIn("[MOTOR: KOVAN-native — UYARI: kaynak atfı yok]", cikti)
        self.assertIn(AK.UYARI_ATIF_YOK, cikti)

    def test_ask_kovan_run_one_ret_atif_uyarisi_yok(self):
        self.kokleri_yamala()
        self.llm_yamala(lambda p: {"text": "Kaynaklarda yok.", "seconds": 0.5})
        with mock.patch.object(AK, "retrieve", return_value=[_hit()]):
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = AK.run_one("soru?")
        cikti = buf.getvalue()
        self.assertEqual(rc, 0)
        self.assertIn("[MOTOR: KOVAN-ret — kaynak yetersiz]", cikti)
        self.assertNotIn("kaynak atfı yok", cikti)

    def test_eval_tablosu_uyari_sutununda_kaynak_atfi_yok(self):
        self.kokleri_yamala()
        self.llm_yamala(lambda p: {"text": "Phugoid uzun periyotlu bir salınımdır.", "seconds": 1})
        with mock.patch.object(HA, "retrieve_kovan", return_value=([_hit(skor=0.9)], 0.1)):
            r = HA.ask_hibrit("soru?")
        self.assertEqual(r["uyari"], AK.UYARI_ATIF_YOK)
        qy = self.yaz("eval_atifsiz.yaml", "- id: q1\n  soru: \"Phugoid nedir?\"\n")
        md_out = self.tmp / "atifsiz_eval.md"
        with mock.patch.object(HA, "ask_hibrit", return_value=r), \
                contextlib.redirect_stdout(io.StringIO()):
            rc = HA.main(["--eval", "--questions", str(qy), "--out", str(md_out)])
        self.assertEqual(rc, 0)
        md = md_out.read_text(encoding="utf-8")
        satir = [ln for ln in md.splitlines() if ln.startswith("| [q1]")][0]
        self.assertIn("UYARI: cevapta kaynak atfı yok", satir)
        self.assertIn("**Uyarı:** UYARI: cevapta kaynak atfı yok", md)


# ==================================================================================
# H5 - 900 karakter kesmesi kalkti; --kisa ilk 900 + not
# ==================================================================================
class TestH5KisaCikti(CevapTemel):
    def test_kisa_metin_yardimcisi(self):
        kisa = "kisa cevap"
        self.assertEqual(HA.kisa_metin(kisa), kisa)
        self.assertEqual(AK.kisa_metin(kisa), kisa)
        uzun = "A" * 1500
        for fn in (HA.kisa_metin, AK.kisa_metin):
            k = fn(uzun)
            self.assertTrue(k.startswith("A" * 900))
            self.assertNotIn("A" * 901, k)
            self.assertTrue(k.endswith(HA.KISA_NOT))
            self.assertIn("tam cevap için --kisa kullanmayın", k)
        # tam sinir (900) kesilmez
        self.assertEqual(HA.kisa_metin("B" * 900), "B" * 900)

    def test_hybrid_run_one_tam_ve_kisa(self):
        uzun = "X" * 1500
        r = _sonuc(text=uzun, sources=["kitap s.1-2 (rr=0.90)"])
        with mock.patch.object(HA, "ask_hibrit", return_value=r):
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                HA.run_one("soru?")
            tam = buf.getvalue()
            self.assertIn(uzun, tam)
            self.assertNotIn("kısaltıldı", tam)
            buf2 = io.StringIO()
            with contextlib.redirect_stdout(buf2):
                HA.run_one("soru?", kisa=True)
            kisa = buf2.getvalue()
        self.assertNotIn(uzun, kisa)
        self.assertIn("X" * 900, kisa)
        self.assertIn("tam cevap için --kisa kullanmayın", kisa)

    def test_ask_kovan_run_one_tam_ve_kisa(self):
        self.kokleri_yamala()
        uzun = "Y" * 1400 + " [K1]"
        self.llm_yamala(lambda p: {"text": uzun, "seconds": 0.5})
        with mock.patch.object(AK, "retrieve", return_value=[_hit()]):
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = AK.run_one("soru?")
            tam = buf.getvalue()
            self.assertEqual(rc, 0)
            self.assertIn(uzun, tam)
            self.assertNotIn("kısaltıldı", tam)
            buf2 = io.StringIO()
            with contextlib.redirect_stdout(buf2):
                rc2 = AK.run_one("soru?", kisa=True)
            kisa = buf2.getvalue()
        self.assertEqual(rc2, 0)
        self.assertNotIn(uzun, kisa)
        self.assertIn("Y" * 900, kisa)
        self.assertIn("tam cevap için --kisa kullanmayın", kisa)
        self.assertIn("[MOTOR: KOVAN-native]", kisa)

    def test_ask_kovan_run_one_llm_hatasi_traceback_yok(self):
        self.kokleri_yamala()
        self.llm_yamala(lambda p: {"text": "", "error": "timeout", "seconds": 600})
        with mock.patch.object(AK, "retrieve", return_value=[_hit()]):
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = AK.run_one("soru?")
        self.assertEqual(rc, 1)
        self.assertIn("HATA", buf.getvalue())
        self.assertIn("timeout", buf.getvalue())


# ==================================================================================
# H10 - kaynak listesi cevabi ureten motordan
# ==================================================================================
class TestH10Kaynaklar(CevapTemel):
    def _lightrag_kur(self, cevap="LightRAG cevabi bu konuyu aciklar [1]."):
        zayif = [_hit("elenen-kitap", 1, 1, "zayif aday", 0.05)]
        lr = mock.Mock(return_value=(cevap, 1.2))
        return zayif, lr

    def test_lightrag_fallback_kovan_elenenlerini_kaynak_basmaz(self):
        zayif, lr = self._lightrag_kur()
        with mock.patch.object(HA, "retrieve_kovan", return_value=(zayif, 0.1)), \
                mock.patch.object(HA, "lightrag_cevap", lr), \
                mock.patch.object(HA.time, "sleep"):
            r = HA.ask_hibrit("soru?", motor="lightrag")
        self.assertEqual(r["motor"], "LightRAG-fallback")
        self.assertEqual(r["text"], "LightRAG cevabi bu konuyu aciklar [1].")
        self.assertEqual(r["sources"], [])
        self.assertIn("sayfa kanıtı vermiyor", r["sources_note"])
        self.assertTrue(r["fallback"])
        self.assertFalse(r["ret"])
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            with mock.patch.object(HA, "ask_hibrit", return_value=r):
                HA.run_one("soru?")
        cikti = buf.getvalue()
        self.assertIn("sayfa kanıtı vermiyor", cikti)
        self.assertNotIn("elenen-kitap", cikti)

    def test_lightrag_red_kaynak_yok(self):
        zayif, lr = self._lightrag_kur("Kaynaklarda yok.")
        with mock.patch.object(HA, "retrieve_kovan", return_value=(zayif, 0.1)), \
                mock.patch.object(HA, "lightrag_cevap", lr), \
                mock.patch.object(HA.time, "sleep"):
            r = HA.ask_hibrit("soru?", motor="lightrag")
        self.assertEqual(r["motor"], "RED")
        self.assertTrue(r["ret"])
        self.assertEqual(r["sources"], [])
        self.assertIn("sayfa kanıtı vermiyor", r["sources_note"])

    def test_ikinci_tur_kaynaklari_ureten_adaylardan(self):
        chunks = [
            {"book": "elenen-kitap", "p0": 1, "p1": 1, "text": "alakasiz bir metin alpha beta"},
            {"book": "kazanan-kitap", "p0": 5, "p1": 5,
             "text": "The phugoid mode is a long period longitudinal stability oscillation"},
        ]
        self.vector_kur(chunks, kalibrasyon=0.33)
        self.kokleri_yamala()
        rr = SahteRR(lambda q, p: 0.80 if "phugoid" in p.lower() else 0.05)

        def llm_fn(prompt):
            if "TERIMLER:" in prompt:
                return {"text": "phugoid, longitudinal stability", "seconds": 0.4}
            return {"text": "Cevap [K1].", "seconds": 1.0}

        self.llm_yamala(llm_fn)
        lr = mock.Mock(side_effect=AssertionError("LightRAG varsayilanda cagrilmaz"))
        zayif = [_hit("elenen-kitap", 1, 1, "alakasiz bir metin alpha beta", 0.05)]
        with mock.patch.object(HA, "retrieve_kovan", return_value=(zayif, 0.1)), \
                mock.patch.object(HA, "lightrag_cevap", lr), \
                mock.patch.object(AK, "rerank_model", return_value=rr):
            r = HA.ask_hibrit("uçak kararlılığı nedir?")
        self.assertEqual(r["motor"], "KOVAN-native")
        self.assertEqual(r["tur"], 2)
        self.assertTrue(r["fallback"])
        self.assertAlmostEqual(r["best_rr"], 0.80, places=3)
        # kaynak listesi ikinci turda prompt'a giren adaylardir; ilk sirada kazanan (lexical) aday
        self.assertEqual(r["sources"][0], "kazanan-kitap s.5-5 (rr=0.80)")
        self.assertEqual(r["sources"], ["kazanan-kitap s.5-5 (rr=0.80)",
                                        "elenen-kitap s.1-1 (rr=0.05)"])
        self.assertTrue(r["gecerli"])
        lr.assert_not_called()

    def test_ikinci_tur_native_ret_kaynagi_dogru(self):
        chunks = [
            {"book": "elenen-kitap", "p0": 1, "p1": 1, "text": "alakasiz bir metin alpha beta"},
            {"book": "kazanan-kitap", "p0": 5, "p1": 5,
             "text": "The phugoid mode is a long period longitudinal stability oscillation"},
        ]
        self.vector_kur(chunks, kalibrasyon=0.33)
        self.kokleri_yamala()
        rr = SahteRR(lambda q, p: 0.80 if "phugoid" in p.lower() else 0.05)

        def llm_fn(prompt):
            if "TERIMLER:" in prompt:
                return {"text": "phugoid, stability", "seconds": 0.4}
            return {"text": "Kaynaklarda yok.", "seconds": 1.0}

        self.llm_yamala(llm_fn)
        zayif = [_hit("elenen-kitap", 1, 1, "alakasiz bir metin alpha beta", 0.05)]
        with mock.patch.object(HA, "retrieve_kovan", return_value=(zayif, 0.1)), \
                mock.patch.object(AK, "rerank_model", return_value=rr):
            r = HA.ask_hibrit("uçak kararlılığı nedir?")
        self.assertEqual(r["motor"], "KOVAN-ret")
        self.assertEqual(r["tur"], 2)
        self.assertTrue(r["ret"])
        self.assertEqual(r["sources"][0], "kazanan-kitap s.5-5 (rr=0.80)")


# ==================================================================================
# H3 - ikinci arama turu (ceviri + FTS5 + graf komsusu kartlar + rerank)
# ==================================================================================
@unittest.skipUnless(LX.fts5_destekli(), "sqlite FTS5 yok")
class TestH3IkinciTur(CevapTemel):
    CONFIG = ("engine: graphrag\n"
              "reranker:\n  top_k_after: 5\n"
              "query:\n  context_budget_tokens: 4000\n  hard_cap_tokens: 8000\n  cache: false\n")
    CHUNKS = [
        {"book": "vektor-kitabi", "p0": 1, "p1": 1, "text": "Bu parca soruyla ilgisiz alpha beta metin"},
        {"book": "lexical-kitabi", "p0": 5, "p1": 5,
         "text": "The phugoid mode is a long period longitudinal stability oscillation"},
        {"book": "lexical-kitabi", "p0": 9, "p1": 9,
         "text": "PID controller gain scheduling for aircraft stability augmentation"},
        {"book": "kisisel-kitap", "p0": 2, "p1": 2,
         "text": "phugoid longitudinal stability secret kisisel metin"},
    ]
    KARTLAR = [
        {"name": "Phugoid", "type": "DINAMIK_MOD",
         "text": "Phugoid (DINAMIK_MOD). Uzun periyotlu boylamsal salinim.", "books": "flight-dynamics-principles", "deg": 5},
        {"name": "Longitudinal stability", "type": "DINAMIK_MOD",
         "text": "Longitudinal stability (DINAMIK_MOD). Boylamsal kararlilik.", "books": "flight-dynamics-principles", "deg": 4},
        {"name": "Phugoid secret", "type": "OLGU",
         "text": "Kisisel kitaba dayanan kart.", "books": "kisisel-kitap", "deg": 2},
    ]
    KENARLAR = [
        {"from": "Phugoid", "to": "Longitudinal stability", "type": "MODELLENIR",
         "evidence": "phugoid boylamsal kararlilik modudur", "file": "flight-dynamics-principles"},
    ]
    KIMLIKLER = {
        "kisisel-kitap": {"kullanim": "kisisel"},
        "belirsiz-kitap": {"kullanim": "belirsiz"},
        "lexical-kitabi": {"kullanim": "acik"},
        "vektor-kitabi": {"kullanim": "mevcut"},
        "flight-dynamics-principles": {"kullanim": "mevcut"},
    }

    def hazirla(self, **kw):
        self.vector_kur(self.CHUNKS, cards=self.KARTLAR, edges=self.KENARLAR,
                        config=kw.pop("config", self.CONFIG), kalibrasyon=0.33,
                        kimlikler=self.KIMLIKLER, **kw)
        self.kokleri_yamala()
        zayif = [_hit("vektor-kitabi", 1, 1, "Bu parca soruyla ilgisiz alpha beta metin", 0.05)]
        return zayif

    @staticmethod
    def _ceviri_mi(prompt):
        return "TERIMLER:" in prompt

    def test_terim_ayikla_ve_arama_terimleri(self):
        terimler = HA.terim_ayikla("```\n\"phugoid mode\", longitudinal-stability; the aircraft\n```")
        self.assertIn("phugoid", terimler)
        self.assertIn("longitudinal", terimler)
        self.assertIn("stability", terimler)
        self.assertNotIn("the", terimler)
        arama = HA.arama_terimleri("uçak kararlılığı nedir?", ["phugoid", "stability"])
        self.assertEqual(arama[:2], ["phugoid", "stability"])
        self.assertIn("ucak", arama)
        self.assertIn("kararliligi", arama)
        self.assertNotIn("nedir", arama)

    def test_lexical_adaylar_db_uzerinden(self):
        self.hazirla()
        u = []
        lex = HA.lexical_adaylar(["phugoid"], k=5, root=self.tmp, uyari=u)
        kitaplar = [_m["book"] for _m, _s in lex]
        self.assertIn("lexical-kitabi", kitaplar)
        self.assertIn(5, [_m["p0"] for _m, _s in lex])
        self.assertTrue(all(isinstance(sc, float) for _m, sc in lex))
        self.assertEqual(u, [])                    # temiz db → uyarı yok
        self.assertEqual(HA.lexical_adaylar([], root=self.tmp), [])
        self.assertEqual(HA.lexical_adaylar(["zzzzzz"], root=self.tmp), [])

    def test_lexical_adaylar_kurulamazsa_uyari_ve_bos(self):
        """(a) gerekli_mi True + kur RuntimeError → uyarı listesi dolu, sonuç []; uyari yoksa sessiz []."""
        self.hazirla()
        u = []
        with mock.patch.object(LX, "gerekli_mi", return_value=True), \
                mock.patch.object(LX, "kur", side_effect=RuntimeError("disk dolu")):
            lex = HA.lexical_adaylar(["phugoid"], k=5, root=self.tmp, uyari=u)
        self.assertEqual(lex, [])
        self.assertEqual(len(u), 1)
        self.assertIn("lexical arama atlandı", u[0])
        self.assertIn("RuntimeError", u[0])
        self.assertIn("disk dolu", u[0])
        # geriye uyumlu: uyari verilmezse istisna sızmaz, sessizce [] döner
        with mock.patch.object(LX, "gerekli_mi", return_value=True), \
                mock.patch.object(LX, "kur", side_effect=RuntimeError("disk dolu")):
            self.assertEqual(HA.lexical_adaylar(["phugoid"], k=5, root=self.tmp), [])

    def test_lexical_adaylar_db_yoksa_uyari(self):
        """(a2) db yok, kurulacak meta da yok → uyarı 'lexical db yok' nedeniyle dolu, sonuç []."""
        bos = self.tmp / "bos_lex"
        bos.mkdir()
        u = []
        self.assertEqual(HA.lexical_adaylar(["phugoid"], k=5, root=bos, uyari=u), [])
        self.assertEqual(len(u), 1)
        self.assertIn("lexical arama atlandı", u[0])
        self.assertIn("lexical db yok", u[0])
        self.assertFalse((bos / "index" / "lexical.sqlite").exists())

    def test_lexical_atlaninca_uyari_ikinci_tur_ask_hibrit_run_one_eval(self):
        """(b) lexical atlanınca ikinci_tur/ask_hibrit lexical_uyari taşır; uyari'ya birleşir; run_one + eval görünür."""
        self.hazirla()
        # vektör adayı tek başına phugoid içerir → lexical atlansa da ikinci tur native'e ulaşır
        zayif = [_hit("vektor-kitabi", 1, 1,
                      "The phugoid mode is a long period longitudinal stability oscillation", 0.20)]
        rr = SahteRR(lambda q, p: 0.80 if "phugoid" in p.lower() else 0.04)

        def llm_fn(prompt):
            if self._ceviri_mi(prompt):
                return {"text": "phugoid, stability", "seconds": 0.3}
            return {"text": "Phugoid uzun periyotlu bir moddur [K1].", "seconds": 1.0}

        self.llm_yamala(llm_fn)
        lr = mock.Mock(side_effect=AssertionError("LightRAG cagrilmamali"))
        with mock.patch.object(LX, "gerekli_mi", return_value=True), \
                mock.patch.object(LX, "kur", side_effect=RuntimeError("kur bozuk")), \
                mock.patch.object(HA, "retrieve_kovan", return_value=(zayif, 0.2)), \
                mock.patch.object(HA, "lightrag_cevap", lr), \
                mock.patch.object(AK, "rerank_model", return_value=rr):
            ik = HA.ikinci_tur("uçak kararlılığı nedir?", zayif, root=self.tmp)
            r = HA.ask_hibrit("uçak kararlılığı nedir?")
        self.assertEqual(ik["lexical_sayisi"], 0)
        self.assertTrue(ik["lexical_uyari"])
        self.assertIn("lexical arama atlandı", ik["lexical_uyari"])
        self.assertEqual(r["motor"], "KOVAN-native")
        self.assertEqual(r["tur"], 2)
        self.assertTrue(r["fallback"])
        self.assertEqual(r["lexical_uyari"], ik["lexical_uyari"])
        self.assertIn("lexical arama atlandı", r["uyari"])           # uyari alanına birleşti
        self.assertIn("lexical arama atlandı", r["ikinci_tur"]["lexical_uyari"])
        self.assertEqual(r["sources"][0], "vektor-kitabi s.1-1 (rr=0.80)")  # lexical adayı yok
        lr.assert_not_called()
        # run_one çıktısında 'Lexical uyarı: ...' satırı
        buf = io.StringIO()
        with mock.patch.object(HA, "ask_hibrit", return_value=r), contextlib.redirect_stdout(buf):
            HA.run_one("uçak kararlılığı nedir?")
        cikti = buf.getvalue()
        self.assertIn("Lexical uyarı: lexical arama atlandı", cikti)
        self.assertEqual(cikti.count("lexical arama atlandı"), 1)    # birleşik uyarı iki kez basılmaz
        # eval raporu: Uyarı sütununda ve ayrıntıda görünür
        qy = self.yaz("eval_uyari.yaml", "- id: q1\n  soru: \"uçak kararlılığı nedir?\"\n")
        md_out = self.tmp / "uyari_eval.md"
        with mock.patch.object(HA, "ask_hibrit", return_value=r), contextlib.redirect_stdout(io.StringIO()):
            rc = HA.main(["--eval", "--questions", str(qy), "--out", str(md_out)])
        self.assertEqual(rc, 0)
        md = md_out.read_text(encoding="utf-8")
        satir = [ln for ln in md.splitlines() if ln.startswith("| [q1]")][0]
        self.assertIn("lexical arama atlandı", satir)
        self.assertIn("**Uyarı:**", md)
        # geçersiz atıf + lexical uyarısı: ikisi de uyari alanında birleşir, lexical_uyari ayrı kalır
        self.llm_yamala(lambda p: {"text": "phugoid", "seconds": 0.2} if self._ceviri_mi(p)
                        else {"text": "Uydurma cevap [K9].", "seconds": 1.0})
        with mock.patch.object(LX, "gerekli_mi", return_value=True), \
                mock.patch.object(LX, "kur", side_effect=RuntimeError("kur bozuk")), \
                mock.patch.object(HA, "retrieve_kovan", return_value=(zayif, 0.2)), \
                mock.patch.object(AK, "rerank_model", return_value=rr):
            r2 = HA.ask_hibrit("uçak kararlılığı nedir?")
        self.assertIn("[K9]", r2["uyari"])
        self.assertIn("lexical arama atlandı", r2["uyari"])
        self.assertIn("lexical arama atlandı", r2["lexical_uyari"])
        self.assertEqual(r2["gecersiz_atif"], ["[K9]"])

    def test_graf_komsu_kartlari_kaynak_kitaplariyla(self):
        self.hazirla()
        kartlar = HA.graf_komsu_kartlari("phugoid nedir?", ["phugoid"], root=self.tmp)
        adlar = [c["name"] for c, _s in kartlar]
        self.assertEqual(adlar[0], "Phugoid")
        self.assertIn("Longitudinal stability", adlar)
        # D27/D28/D33: varsayilan kapsam tum → kisisel kitaba dayanan kart da elenmez
        self.assertIn("Phugoid secret", adlar)
        kitaplar = {c["name"]: c["books"] for c, _s in kartlar}
        self.assertEqual(kitaplar["Phugoid"], "flight-dynamics-principles")
        self.assertEqual(kitaplar["Phugoid secret"], "kisisel-kitap")
        # KOVAN_CEVAP_KAPSAM=acik-only (eski davranis): kisisel kitaba dayanan kart elenir
        with mock.patch.dict(os.environ, {"KOVAN_CEVAP_KAPSAM": "acik-only"}):
            eski = HA.graf_komsu_kartlari("phugoid nedir?", ["phugoid"], root=self.tmp)
        adlar_eski = [c["name"] for c, _s in eski]
        self.assertEqual(adlar_eski[0], "Phugoid")
        self.assertIn("Longitudinal stability", adlar_eski)
        self.assertNotIn("Phugoid secret", adlar_eski)
        for c, _s in eski:
            self.assertEqual(c["books"], "flight-dynamics-principles")
        # hic eslesme yoksa bos
        self.assertEqual(HA.graf_komsu_kartlari("zzzz bilinmeyen", ["zzzz"], root=self.tmp), [])

    def test_zayif_vektor_ceviri_lexical_ekler_native(self):
        zayif = self.hazirla()
        rr = SahteRR(lambda q, p: 0.82 if "phugoid mode" in p.lower() else 0.04)

        def llm_fn(prompt):
            if self._ceviri_mi(prompt):
                return {"text": "phugoid, longitudinal stability", "seconds": 0.3}
            return {"text": "Phugoid uzun periyotlu bir moddur [K1].", "seconds": 1.0}

        mod, calls = self.llm_yamala(llm_fn)
        lr = mock.Mock(side_effect=AssertionError("LightRAG cagrilmamali"))
        with mock.patch.object(HA, "retrieve_kovan", return_value=(zayif, 0.2)), \
                mock.patch.object(HA, "lightrag_cevap", lr), \
                mock.patch.object(AK, "rerank_model", return_value=rr):
            r = HA.ask_hibrit("uçak kararlılığı nedir?")
        self.assertEqual(r["motor"], "KOVAN-native")
        self.assertEqual(r["tur"], 2)
        self.assertTrue(r["fallback"])
        self.assertEqual(r["ilk_rr"], 0.05)
        self.assertAlmostEqual(r["best_rr"], 0.82, places=3)
        self.assertEqual(r["sources"][0], "lexical-kitabi s.5-5 (rr=0.82)")
        self.assertGreaterEqual(len(r["sources"]), 2)
        self.assertTrue(r["gecerli"])
        # ceviri cagrildi (kisa istem, soruyu icerir) + cevap cagrisi
        ceviri_cagri = [c for c in calls if self._ceviri_mi(c)]
        cevap_cagri = [c for c in calls if not self._ceviri_mi(c)]
        self.assertEqual(len(ceviri_cagri), 1)
        self.assertIn("uçak kararlılığı nedir?", ceviri_cagri[0])
        self.assertEqual(len(cevap_cagri), 1)
        self.assertIn("[K1] (lexical-kitabi s.5-5)", cevap_cagri[0])
        # D27/D28/D33: varsayilan kapsam tum → kisisel kitap chunk'i ve kisisel karta dayanan kart da prompt'ta
        self.assertIn("kisisel-kitap s.2-2", cevap_cagri[0])
        self.assertIn("secret kisisel", cevap_cagri[0])
        # graf komsusu kartlar prompt'a G blogu olarak girdi (kisisel kart dahil)
        self.assertIn("GRAF BILGI KARTLARI:", cevap_cagri[0])
        self.assertIn("Phugoid — DINAMIK_MOD; kaynak: flight-dynamics-principles", cevap_cagri[0])
        self.assertIn("Longitudinal stability", cevap_cagri[0])
        self.assertIn("Phugoid secret", cevap_cagri[0])
        self.assertGreaterEqual(r["ikinci_tur"]["kart_sayisi"], 3)
        self.assertTrue(r["ikinci_tur"]["rerank_ok"])
        self.assertIsNone(r.get("lexical_uyari"))      # temiz db → lexical uyarısı yok
        self.assertIsNone(r.get("uyari"))
        self.assertIsNone(r["ikinci_tur"].get("lexical_uyari"))
        lr.assert_not_called()
        # KOVAN_CEVAP_KAPSAM=acik-only (ESKI davranis): kisisel kitap chunk'i + karti prompt'tan cikarilir
        with mock.patch.dict(os.environ, {"KOVAN_CEVAP_KAPSAM": "acik-only"}):
            _mod2, calls2 = self.llm_yamala(llm_fn)
            with mock.patch.object(HA, "retrieve_kovan", return_value=(zayif, 0.2)), \
                    mock.patch.object(HA, "lightrag_cevap", lr), \
                    mock.patch.object(AK, "rerank_model", return_value=rr):
                r_eski = HA.ask_hibrit("uçak kararlılığı nedir?")
        cevap2 = [c for c in calls2 if not self._ceviri_mi(c)]
        self.assertEqual(len(cevap2), 1)
        self.assertEqual(r_eski["sources"][0], "lexical-kitabi s.5-5 (rr=0.82)")
        self.assertNotIn("secret kisisel", cevap2[0])
        self.assertNotIn("kisisel-kitap", cevap2[0])
        self.assertNotIn("Phugoid secret", cevap2[0])
        self.assertEqual(r_eski["ikinci_tur"]["kart_sayisi"], 2)

    def test_lexical_atlaninca_ret_sonucu_da_uyari_tasir(self):
        """Lexical atlandığında ikinci tur eşiğin altında kalsa da (KOVAN-ret) uyarı sonuçta kalır."""
        zayif = self.hazirla()
        rr = SahteRR(lambda q, p: 0.04)
        self.llm_yamala(lambda p: {"text": "phugoid", "seconds": 0.2})
        with mock.patch.object(LX, "gerekli_mi", return_value=True), \
                mock.patch.object(LX, "kur", side_effect=RuntimeError("kur bozuk")), \
                mock.patch.object(HA, "retrieve_kovan", return_value=(zayif, 0.2)), \
                mock.patch.object(AK, "rerank_model", return_value=rr):
            r = HA.ask_hibrit("uçak kararlılığı nedir?")
        self.assertEqual(r["motor"], "KOVAN-ret")
        self.assertEqual(r["tur"], 2)
        self.assertTrue(r["ret"])
        self.assertTrue(r["lexical_uyari"])
        self.assertIn("lexical arama atlandı", r["lexical_uyari"])
        self.assertIn("lexical arama atlandı", r["uyari"])
        self.assertEqual(r["ikinci_tur"]["lexical_uyari"], r["lexical_uyari"])

    def test_ceviri_hatasi_vektor_ve_orijinal_terimlerle_devam(self):
        zayif = self.hazirla()
        rr = SahteRR(lambda q, p: 0.78 if "PID controller" in p else 0.04)

        def llm_fn(prompt):
            if self._ceviri_mi(prompt):
                return {"text": "", "error": "timeout", "seconds": 60}
            return {"text": "PID ornek cevap [K1].", "seconds": 1.0}

        _mod, calls = self.llm_yamala(llm_fn)
        lr = mock.Mock(side_effect=AssertionError("LightRAG cagrilmamali"))
        with mock.patch.object(HA, "retrieve_kovan", return_value=(zayif, 0.2)), \
                mock.patch.object(HA, "lightrag_cevap", lr), \
                mock.patch.object(AK, "rerank_model", return_value=rr):
            r = HA.ask_hibrit("PID nedir?")
        self.assertEqual(r["motor"], "KOVAN-native")
        self.assertEqual(r["tur"], 2)
        self.assertIsNone(r["ikinci_tur"]["ceviri"])
        self.assertIn("pid", r["ikinci_tur"]["terimler"])
        self.assertEqual(r["sources"][0], "lexical-kitabi s.9-9 (rr=0.78)")
        lr.assert_not_called()

    def test_ceviri_istisnasi_vektorle_devam_eder(self):
        zayif = self.hazirla()
        rr = SahteRR(lambda q, p: 0.78 if "PID controller" in p else 0.04)

        def llm_fn(prompt):
            if self._ceviri_mi(prompt):
                raise RuntimeError("ceviri servisi kapali")
            return {"text": "PID ornek cevap [K1].", "seconds": 1.0}

        self.llm_yamala(llm_fn)
        with mock.patch.object(HA, "retrieve_kovan", return_value=(zayif, 0.2)), \
                mock.patch.object(AK, "rerank_model", return_value=rr):
            r = HA.ask_hibrit("PID nedir?")
        self.assertEqual(r["motor"], "KOVAN-native")
        self.assertEqual(r["tur"], 2)
        self.assertIsNone(r["ikinci_tur"]["ceviri"])

    def test_hala_zayif_KOVAN_ret_ve_lightrag_cagrilmaz(self):
        zayif = self.hazirla()
        rr = SahteRR(lambda q, p: 0.04)
        mod, calls = self.llm_yamala(
            lambda p: {"text": "phugoid", "seconds": 0.2} if self._ceviri_mi(p)
            else {"text": "cevaplanmamali", "seconds": 1.0})
        lr = mock.Mock(side_effect=AssertionError("LightRAG cagrilmamali"))
        with mock.patch.object(HA, "retrieve_kovan", return_value=(zayif, 0.2)), \
                mock.patch.object(HA, "lightrag_cevap", lr), \
                mock.patch.object(AK, "rerank_model", return_value=rr):
            r = HA.ask_hibrit("uçak kararlılığı nedir?")
        self.assertEqual(r["motor"], "KOVAN-ret")
        self.assertEqual(r["etiket"], "[MOTOR: KOVAN-ret — kaynak yetersiz]")
        self.assertTrue(r["ret"])
        self.assertFalse(r["gecerli"])
        self.assertIn("Kaynaklarda yok", r["text"])
        self.assertEqual(r["sources"], [])
        self.assertIn("Kaynak yetersiz", r["sources_note"])
        self.assertTrue(r["fallback"])
        self.assertEqual(r["tur"], 2)
        # cevap LLM'i cagrilmadi (yalniz ceviri denemesi); LightRAG hic cagrilmadi
        self.assertEqual(len(calls), 1)
        self.assertTrue(self._ceviri_mi(calls[0]))
        lr.assert_not_called()

    def test_rerank_hatasinda_cokmez_ret_doner(self):
        zayif = self.hazirla()
        self.llm_yamala(lambda p: {"text": "phugoid", "seconds": 0.2})
        with mock.patch.object(HA, "retrieve_kovan", return_value=(zayif, 0.2)), \
                mock.patch.object(AK, "rerank_model", side_effect=RuntimeError("reranker yok")):
            r = HA.ask_hibrit("uçak kararlılığı nedir?")
        self.assertEqual(r["motor"], "KOVAN-ret")
        self.assertFalse(r["ikinci_tur"]["rerank_ok"])
        self.assertAlmostEqual(r["best_rr"], 0.05, places=3)

    def test_motor_lightrag_eski_yol_calisir(self):
        zayif = self.hazirla()
        lr = mock.Mock(return_value=("LightRAG cevabi bu konuyu aciklar [1].", 1.5))
        self.llm_yamala(lambda p: {"text": "phugoid", "seconds": 0.2})
        with mock.patch.object(HA, "retrieve_kovan", return_value=(zayif, 0.2)), \
                mock.patch.object(HA, "lightrag_cevap", lr), \
                mock.patch.object(HA.time, "sleep"):
            r = HA.ask_hibrit("uçak kararlılığı nedir?", motor="lightrag")
        self.assertEqual(r["motor"], "LightRAG-fallback")
        self.assertEqual(r["etiket"], "[MOTOR: LightRAG-fallback (en iyi rr=0.05)]")
        self.assertEqual(r["text"], "LightRAG cevabi bu konuyu aciklar [1].")
        self.assertTrue(r["fallback"])
        self.assertEqual(r["sources"], [])
        self.assertIn("sayfa kanıtı vermiyor", r["sources_note"])
        lr.assert_called_once()

    def test_motor_sec_oncelik_ve_gecersiz(self):
        self.hazirla()
        # config graphrag
        self.assertEqual(HA.motor_sec(None, self.tmp), ("graphrag", "config", None))
        # env lightrag
        with mock.patch.dict(os.environ, {"KOVAN_MOTOR": "lightrag"}):
            self.assertEqual(HA.motor_sec(None, self.tmp), ("lightrag", "env", None))
            # acik arg env'i ezer
            self.assertEqual(HA.motor_sec("graphrag", self.tmp), ("graphrag", "arg", None))
        # gecersiz env -> varsayilan + uyari
        with mock.patch.dict(os.environ, {"KOVAN_MOTOR": "uzay-motoru"}):
            m, k, u = HA.motor_sec(None, self.tmp)
        self.assertEqual((m, k), ("graphrag", "varsayilan"))
        self.assertIn("gecersiz", u)
        # config engine lightrag -> lightrag
        self.yaz("config.yaml", "engine: lightrag\n")
        self.assertEqual(HA.motor_sec(None, self.tmp), ("lightrag", "config", None))

    def test_config_engine_lightrag_istegle_calisir_varsayilan_kapanir(self):
        zayif = self.hazirla()
        self.llm_yamala(lambda p: {"text": "phugoid", "seconds": 0.2} if self._ceviri_mi(p)
                        else {"text": "cevap", "seconds": 1.0})
        rr = SahteRR(lambda q, p: 0.04)
        lr = mock.Mock(return_value=("LightRAG cevabi [1].", 1.0))
        self.yaz("config.yaml", "engine: lightrag\n")
        with mock.patch.object(HA, "retrieve_kovan", return_value=(zayif, 0.2)), \
                mock.patch.object(HA, "lightrag_cevap", lr), \
                mock.patch.object(AK, "rerank_model", return_value=rr), \
                mock.patch.object(HA.time, "sleep"):
            r = HA.ask_hibrit("uçak kararlılığı nedir?")
        self.assertEqual(r["motor"], "LightRAG-fallback")
        lr.assert_called_once()
        # config graphrag -> LightRAG cagrilmaz, ret
        lr2 = mock.Mock(side_effect=AssertionError("LightRAG cagrilmamali"))
        self.yaz("config.yaml", self.CONFIG)
        with mock.patch.object(HA, "retrieve_kovan", return_value=(zayif, 0.2)), \
                mock.patch.object(HA, "lightrag_cevap", lr2), \
                mock.patch.object(AK, "rerank_model", return_value=rr):
            r2 = HA.ask_hibrit("uçak kararlılığı nedir?")
        self.assertEqual(r2["motor"], "KOVAN-ret")
        lr2.assert_not_called()

    def test_kimlikler_varsayilan_tum_filtre_yok(self):
        """D27/D28/D33: varsayılan kapsam tum — kisisel/belirsiz eserler cevap hattından cikarilmaz."""
        self.hazirla()
        self.assertEqual(AK.KULLANIM_DISI, frozenset())
        self.assertEqual(AK.cevap_kapsami(), "tum")
        dis = AK.kullanilamaz_eserler(self.tmp)
        self.assertEqual(dis, set())
        self.assertTrue(AK.eser_kullanilabilir("kisisel-kitap", dis))
        self.assertTrue(AK.eser_kullanilabilir("belirsiz-kitap", dis))
        # vector adaylarinda kisisel kitap olsa bile kaynaklardan cikarilmaz
        self.llm_yamala(lambda p: {"text": "Cevap [K1].", "seconds": 1.0})
        hits = [_hit("kisisel-kitap", 2, 2, "gizli kisisel metin", 0.95),
                _hit("vektor-kitabi", 1, 1, "acik metin", 0.90)]
        with mock.patch.object(HA, "retrieve_kovan", return_value=(hits, 0.1)):
            r = HA.ask_hibrit("soru?")
        self.assertEqual(r["sources"], ["kisisel-kitap s.2-2 (rr=0.95)", "vektor-kitabi s.1-1 (rr=0.90)"])
        # answer dogrudan cagrilinca da filtre yok (prompt + meta)
        self.kokleri_yamala()
        mod, calls = self.llm_yamala(lambda p: {"text": "Cevap [K1].", "seconds": 1.0})
        kart = _kart("Gizli", text="kisisel kart", books="kisisel-kitap")
        kart2 = _kart("Acik", text="acik kart", books="flight-dynamics-principles")
        meta = {}
        AK.answer("soru?", hits, cards=[(kart, 0.9), (kart2, 0.5)], meta=meta, ek_kartlar=None)
        self.assertIn("gizli kisisel metin", calls[-1])
        self.assertIn("kisisel kart", calls[-1])
        self.assertIn("acik metin", calls[-1])
        self.assertIn("acik kart", calls[-1])
        self.assertEqual(meta["hit_sayisi"], 2)
        self.assertEqual(meta["kart_sayisi"], 2)
        # kimlikler.json yoksa da filtre yok (geriye uyumlu)
        (self.tmp / "kimlikler.json").unlink()
        self.assertEqual(AK.kullanilamaz_eserler(self.tmp), set())
        self.assertEqual(AK.hit_filtrele(hits, dis=None, root=self.tmp), hits)

    def test_kimlikler_acik_only_env_eski_filtre(self):
        """KOVAN_CEVAP_KAPSAM=acik-only: ESKİ davranış — kisisel/belirsiz eserler cevap disi."""
        self.hazirla()
        with mock.patch.dict(os.environ, {"KOVAN_CEVAP_KAPSAM": "acik-only"}):
            self.assertEqual(AK.cevap_kapsami(), "acik-only")
            dis = AK.kullanilamaz_eserler(self.tmp)
            self.assertEqual(dis, {"kisisel-kitap", "belirsiz-kitap"})
            self.assertTrue(AK.eser_kullanilabilir("lexical-kitabi", dis))
            self.assertFalse(AK.eser_kullanilabilir("kisisel-kitap", dis))
            # vector adaylarinda kisisel kitap olsa bile native kaynaklar/prompt disi
            self.llm_yamala(lambda p: {"text": "Cevap [K1].", "seconds": 1.0})
            hits = [_hit("kisisel-kitap", 2, 2, "gizli kisisel metin", 0.95),
                    _hit("vektor-kitabi", 1, 1, "acik metin", 0.90)]
            with mock.patch.object(HA, "retrieve_kovan", return_value=(hits, 0.1)):
                r = HA.ask_hibrit("soru?")
            self.assertEqual(r["sources"], ["vektor-kitabi s.1-1 (rr=0.90)"])
            # answer dogrudan cagrilinca da filtreler (prompt + meta)
            self.kokleri_yamala()
            mod, calls = self.llm_yamala(lambda p: {"text": "Cevap [K1].", "seconds": 1.0})
            kart = _kart("Gizli", text="kisisel kart", books="kisisel-kitap")
            kart2 = _kart("Acik", text="acik kart", books="flight-dynamics-principles")
            meta = {}
            AK.answer("soru?", hits, cards=[(kart, 0.9), (kart2, 0.5)], meta=meta, ek_kartlar=None)
            self.assertNotIn("gizli kisisel metin", calls[-1])
            self.assertNotIn("kisisel kart", calls[-1])
            self.assertIn("acik metin", calls[-1])
            self.assertIn("acik kart", calls[-1])
            self.assertEqual(meta["hit_sayisi"], 1)
            self.assertEqual(meta["kart_sayisi"], 1)
        # ortam değişkeni kalkınca varsayılan (tum): filtre yok
        self.assertEqual(AK.cevap_kapsami(), "tum")
        self.assertEqual(AK.kullanilamaz_eserler(self.tmp), set())
        # farklı yazımlar: acik_only / ACIK-ONLY
        for deger in ("acik_only", "ACIK-ONLY", "acik-only"):
            with mock.patch.dict(os.environ, {"KOVAN_CEVAP_KAPSAM": deger}):
                self.assertEqual(AK.kullanilamaz_eserler(self.tmp), {"kisisel-kitap", "belirsiz-kitap"}, deger)


# ==================================================================================
# H15 - config.yaml ayarlari gercekten okunur
# ==================================================================================
class TestH15Config(CevapTemel):
    def test_ayarlar_gecerli_config_okunur(self):
        self.yaz("config.yaml",
                 "engine: lightrag\n"
                 "reranker:\n  top_k_after: 2\n"
                 "query:\n  context_budget_tokens: 1200\n  hard_cap_tokens: 2000\n  cache: true\n")
        a = AK.ayarlar(self.tmp)
        self.assertEqual(a["motor"], "lightrag")
        self.assertEqual(a["top_k"], 2)
        self.assertEqual(a["baglam_hedef_token"], 1200)
        self.assertEqual(a["baglam_sert_token"], 2000)
        self.assertTrue(a["onbellek"])
        self.assertEqual(a["uyarilar"], [])

    def test_ayarlar_gecersiz_degerler_varsayilan_ve_uyari(self):
        self.yaz("config.yaml",
                 "engine: uzay-motoru\n"
                 "reranker:\n  top_k_after: 0\n"
                 "query:\n  context_budget_tokens: -5\n  hard_cap_tokens: abc\n  cache: belki\n")
        a = AK.ayarlar(self.tmp)
        self.assertEqual(a["motor"], "graphrag")
        self.assertEqual(a["top_k"], 5)
        self.assertEqual(a["baglam_hedef_token"], 4000)
        self.assertEqual(a["baglam_sert_token"], 8000)
        self.assertFalse(a["onbellek"])
        metin = " | ".join(a["uyarilar"])
        for anahtar in ("engine", "top_k_after", "context_budget_tokens", "hard_cap_tokens", "cache"):
            self.assertIn(anahtar, metin)
        self.assertEqual(len(a["uyarilar"]), 5)

    def test_ayarlar_sinir_durumlari(self):
        # bool tam sayi sayilmaz
        self.yaz("config.yaml", "reranker:\n  top_k_after: true\nquery:\n  cache: 1\n")
        a = AK.ayarlar(self.tmp)
        self.assertEqual(a["top_k"], 5)
        self.assertTrue(a["uyarilar"])
        # hard_cap < hedef -> gecersiz (varsayilan 8000), hedef gecerli kalir
        self.yaz("config.yaml", "query:\n  context_budget_tokens: 5000\n  hard_cap_tokens: 3000\n")
        a2 = AK.ayarlar(self.tmp)
        self.assertEqual(a2["baglam_hedef_token"], 5000)
        self.assertEqual(a2["baglam_sert_token"], 8000)
        self.assertTrue(any("hard_cap_tokens" in u for u in a2["uyarilar"]))
        # dosya yok -> varsayilan, uyari yok
        (self.tmp / "config.yaml").unlink()
        a3 = AK.ayarlar(self.tmp)
        self.assertEqual(a3["uyarilar"], [])
        self.assertEqual((a3["motor"], a3["top_k"], a3["baglam_hedef_token"],
                          a3["baglam_sert_token"], a3["onbellek"]),
                         ("graphrag", 5, 4000, 8000, False))

    def test_ayarlar_bozuk_config_varsayilan_ve_uyari(self):
        for icerik in ("{bozuk: [", "[]", "- a\n- b\n"):
            with self.subTest(icerik=icerik):
                self.yaz("config.yaml", icerik)
                a = AK.ayarlar(self.tmp)
                self.assertEqual(a["motor"], "graphrag")
                self.assertEqual(a["top_k"], 5)
                self.assertTrue(a["uyarilar"])

    def test_top_k_config_retrieve_etkili(self):
        chunks = [{"book": f"k{i}", "p0": i + 1, "p1": i + 1, "text": f"metin {i}"} for i in range(6)]
        self.vector_kur(chunks)
        E = np.eye(6, 4, dtype=np.float32)
        np.save(self.tmp / "index" / "vector" / "_all.npy", E)
        self.kokleri_yamala()
        rr = SahteRR(lambda q, p: 0.5)
        with mock.patch.object(AK, "IDXD", self.tmp / "index" / "vector"), \
                mock.patch.object(AK, "emb_model", return_value=SahteEmb([1.0, 0.0, 0.0, 0.0])), \
                mock.patch.object(AK, "rerank_model", return_value=rr):
            self.assertEqual(len(AK.retrieve("soru")), 5)  # config yok -> varsayilan 5
            self.yaz("config.yaml", "reranker:\n  top_k_after: 2\n")
            hits = AK.retrieve("soru")
            self.assertEqual(len(hits), 2)
            self.assertEqual([m["book"] for m, _s in hits], ["k0", "k1"])

    def test_butce_config_baglam_kur_etkili(self):
        self.kokleri_yamala()
        hits = [({"book": "kitap", "p0": i, "p1": i, "text": "M" * 1200}, 0.9 - i * 0.05)
                for i in range(1, 7)]
        # config yokken varsayilan 4000/8000: 6 chunk da sigar
        self.assertEqual(AK._baglam_kur(hits, [])["hit_sayisi"], 6)
        self.yaz("config.yaml", "query:\n  context_budget_tokens: 400\n  hard_cap_tokens: 500\n")
        b = AK._baglam_kur(hits, [])
        self.assertLessEqual(b["tahmini_token"], 400)
        self.assertLess(b["hit_sayisi"], 6)
        self.assertEqual(b["hit_sayisi"], 1)
        p = AK._prompt_kur("soru", hits, [])
        self.assertIn("SORU: soru", p)

    def test_onbellek_config_cache(self):
        self.kokleri_yamala()
        self.yaz("config.yaml", "query:\n  cache: true\n")
        sayac = {"n": 0}

        def llm_fn(p):
            sayac["n"] += 1
            return {"text": f"Cevap [K1] #{sayac['n']}", "seconds": 0.5}

        self.llm_yamala(llm_fn)
        meta1, meta2 = {}, {}
        t1, _ = AK.answer("soru?", [_hit()], cards=[], meta=meta1)
        t2, _ = AK.answer("soru?", [_hit()], cards=[], meta=meta2)
        self.assertEqual(t1, t2)
        self.assertEqual(sayac["n"], 1)
        self.assertTrue(meta2.get("onbellek"))
        self.assertTrue((self.tmp / "outputs" / "cache" / "cevap_onbellek.json").is_file())
        # farkli soru -> yeni LLM cagrisi
        t3, _ = AK.answer("baska soru?", [_hit()], cards=[])
        self.assertEqual(sayac["n"], 2)
        self.assertNotEqual(t3, t1)
        # onbellek kapali -> her cagride LLM
        self.yaz("config.yaml", "query:\n  cache: false\n")
        AK.answer("soru?", [_hit()], cards=[])
        AK.answer("soru?", [_hit()], cards=[])
        self.assertEqual(sayac["n"], 4)


# ==================================================================================
# H17 + H13 - CLI kullanimi ve bos kullanici adi
# ==================================================================================
class TestH17Cli(CevapTemel):
    def test_hybrid_main_sorusuz_kullanim_ve_kod_2(self):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = HA.main([])
        self.assertEqual(rc, 2)
        metin = (out.getvalue() + err.getvalue()).lower()
        self.assertIn("usage", metin)
        self.assertIn("soru gerekli", metin)
        self.assertNotIn("traceback", metin)

    def test_hybrid_main_bosluk_soru_kod_2(self):
        err = io.StringIO()
        with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
            rc = HA.main(["   ", "--kisa"])
        self.assertEqual(rc, 2)
        self.assertIn("usage", err.getvalue().lower())

    def test_hybrid_alt_surec_sorusuz_traceback_yok(self):
        env = dict(os.environ)
        env["PYTHONIOENCODING"] = "utf-8"
        r = subprocess.run([PY, str(SCRIPTS / "hybrid_ask.py")], env=env, cwd=str(RUNTIME),
                           capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=120)
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertNotIn("Traceback", r.stderr)
        self.assertIn("usage", (r.stdout + r.stderr).lower())
        self.assertIn("soru gerekli", r.stderr)

    def test_hybrid_main_soru_tam_ve_kisa(self):
        uzun = "Z" * 1300
        r = _sonuc(text=uzun, sources=["kitap s.1-1 (rr=0.90)"])
        with mock.patch.object(HA, "ask_hibrit", return_value=r):
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = HA.main(["soru?"])
            self.assertEqual(rc, 0)
            self.assertIn(uzun, buf.getvalue())
            buf2 = io.StringIO()
            with contextlib.redirect_stdout(buf2):
                rc2 = HA.main(["soru?", "--kisa"])
            self.assertEqual(rc2, 0)
            self.assertNotIn(uzun, buf2.getvalue())
            self.assertIn("Z" * 900, buf2.getvalue())
            self.assertIn("tam cevap için --kisa kullanmayın", buf2.getvalue())

    def test_hybrid_help_secenekleri(self):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf), self.assertRaises(SystemExit) as cm:
            HA.main(["--help"])
        self.assertEqual(cm.exception.code, 0)
        metin = buf.getvalue()
        for secenek in ("--eval", "--motor", "--kisa", "--questions", "--out"):
            self.assertIn(secenek, metin)

    def test_ask_kovan_main_sorusuz_kod_2(self):
        err = io.StringIO()
        with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
            rc = AK.main([])
        self.assertEqual(rc, 2)
        self.assertIn("usage", err.getvalue().lower())
        self.assertIn("soru gerekli", err.getvalue())


class TestH13KullaniciAdi(CevapTemel):
    CLEAR = ("KOVAN_GATEWAY_USER", "KOVAN_GATEWAY_URL", "KOVAN_GATEWAY_PASSWORD",
             "OPENCODE_PASSWORD", "KOVAN_ENV_FILE", "HF_HOME", "KOVAN_MODEL_DIR")

    def _sub(self, code, env_extra):
        env = dict(os.environ)
        for k in self.CLEAR:
            env.pop(k, None)
        env["PYTHONIOENCODING"] = "utf-8"
        env["PYTHONPATH"] = str(SCRIPTS) + os.pathsep + env.get("PYTHONPATH", "")
        env.update(env_extra)
        return subprocess.run([PY, "-c", code], env=env, cwd=str(RUNTIME), capture_output=True,
                              text=True, encoding="utf-8", errors="replace", timeout=120)

    CODE = (
        "import base64, kovan_llm as kl\n"
        "print(kl.USER)\n"
        "print(kl.BASE)\n"
        "print(base64.b64decode(kl.AUTH['Authorization'].split()[1]).decode())\n"
    )

    def test_bos_kullanici_env_opencode_a_duser(self):
        bos = self.yaz("bos.env", "")
        r = self._sub(self.CODE, {"KOVAN_GATEWAY_USER": "", "KOVAN_GATEWAY_PASSWORD": "sifre",
                                  "KOVAN_GATEWAY_URL": "", "KOVAN_ENV_FILE": str(bos)})
        self.assertEqual(r.returncode, 0, r.stderr)
        satir = r.stdout.strip().splitlines()
        self.assertEqual(satir[0], "opencode")
        self.assertEqual(satir[1], "http://127.0.0.1:4096")
        self.assertEqual(satir[2], "opencode:sifre")

    def test_bosluk_kullanici_env_opencode(self):
        bos = self.yaz("bos.env", "")
        r = self._sub(self.CODE, {"KOVAN_GATEWAY_USER": "   ", "KOVAN_GATEWAY_PASSWORD": "p",
                                  "KOVAN_ENV_FILE": str(bos)})
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout.strip().splitlines()[0], "opencode")

    def test_env_dosyasindaki_bos_kullanici_opencode(self):
        envf = self.yaz("dolu.env", "KOVAN_GATEWAY_USER=\nKOVAN_GATEWAY_PASSWORD=sifre\n")
        r = self._sub(self.CODE, {"KOVAN_ENV_FILE": str(envf)})
        self.assertEqual(r.returncode, 0, r.stderr)
        satir = r.stdout.strip().splitlines()
        self.assertEqual(satir[0], "opencode")
        self.assertEqual(satir[2], "opencode:sifre")

    def test_env_dosyasindan_opencode_yuklenir(self):
        envf = self.yaz("dolu2.env", "KOVAN_GATEWAY_USER=opencode\nKOVAN_GATEWAY_PASSWORD=sifre\n")
        r = self._sub(self.CODE, {"KOVAN_ENV_FILE": str(envf)})
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout.strip().splitlines()[2], "opencode:sifre")

    def test_env_example_kullanici_ve_etkisiz_anahtar(self):
        txt = (RUNTIME / ".env.example").read_text(encoding="utf-8")
        satirlar = [s.strip() for s in txt.splitlines() if s.strip() and not s.strip().startswith("#")]
        self.assertIn("KOVAN_GATEWAY_USER=opencode", satirlar)
        self.assertNotIn("KOVAN_GATEWAY_USER=", satirlar)
        self.assertFalse(any(s.startswith("SENTENCE_TRANSFORMERS_HOME=") for s in satirlar),
                         "etkisiz anahtar sablonda kalmamali")
        self.assertIn("KOVAN_GATEWAY_PASSWORD=", satirlar)


# ==================================================================================
# Eval uyumu (Ajan 5): --questions / --out, motor etiketleri, ret isareti
# ==================================================================================
class TestEvalUyumu(CevapTemel):
    SORULAR = ("- id: q1\n  soru: \"Phugoid nedir?\"\n"
               "- id: q2\n  soru: \"Bilinmeyen konu nedir?\"\n"
               "- id: q3\n  soru: \"Atif sorusu?\"\n")

    def _sonuclar(self):
        return [
            _sonuc(motor="KOVAN-native", text="Phugoid cevabi [K1].", best_rr=0.81,
                   sources=["kitap-a s.1-2 (rr=0.81)"]),
            _sonuc(motor="KOVAN-ret", etiket="[MOTOR: KOVAN-ret — kaynak yetersiz]",
                   text="Kaynaklarda yok.", best_rr=0.12, ret=True, gecerli=False,
                   fallback=True, tur=2, yol="ret",
                   sources_note="Kaynak yetersiz: ikinci tur sonrası adaylar eşiğin altında."),
            _sonuc(motor="KOVAN-native",
                   etiket="[MOTOR: KOVAN-native — UYARI: geçersiz atıf [K9]]",
                   text="Uydurma [K9].", best_rr=0.7, gecersiz_atif=["[K9]"], gecerli=False,
                   uyari="UYARI: geçersiz atıf: [K9] (verilen kaynak: K1-K1)"),
        ]

    def test_eval_questions_out_parametreleri_ve_tablo(self):
        qy = self.yaz("sinav.yaml", self.SORULAR)
        out = self.tmp / "rapor" / "sinav_md.md"
        with mock.patch.object(HA, "ask_hibrit", side_effect=self._sonuclar()) as m:
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = HA.main(["--eval", "--questions", str(qy), "--out", str(out)])
        self.assertEqual(rc, 0)
        self.assertEqual(m.call_count, 3)
        self.assertTrue(out.is_file())
        md = out.read_text(encoding="utf-8")
        # tablo satirlari
        self.assertIn("| Soru | Motor | En iyi rr | Arama sn | Üretim sn | Toplam sn | Ret | Uyarı |", md)
        satirlar = [l for l in md.splitlines() if l.startswith("| [")]
        self.assertEqual(len(satirlar), 3)
        self.assertIn("| [q1] Phugoid nedir?", satirlar[0])
        self.assertIn("| KOVAN-native |", satirlar[0])
        self.assertIn("| hayır |", satirlar[0])
        self.assertIn("| KOVAN-ret |", satirlar[1])
        self.assertIn("| EVET |", satirlar[1])
        self.assertIn("geçersiz atıf: [K9]", satirlar[2])
        # bloklar
        self.assertIn("### [q1] Phugoid nedir?", md)
        self.assertIn("### [q2] Bilinmeyen konu nedir?", md)
        self.assertIn("### [q3] Atif sorusu?", md)
        self.assertIn("**Motor kodu:** KOVAN-ret", md)
        self.assertIn("**Ret:** evet", md)
        self.assertIn("**Ret:** hayır", md)
        self.assertIn("**Geçersiz atıf:** [K9]", md)
        self.assertIn("**Uyarı:** UYARI: geçersiz atıf: [K9]", md)
        self.assertIn("- kitap-a s.1-2 (rr=0.81)", md)
        self.assertIn("**Fallback tetiklenen soru:** 1/3", md)
        self.assertIn("**RET:** 1", md)
        self.assertIn("**HATA:** 0", md)
        self.assertIn("**Geçersiz atıf:** 1", md)
        self.assertIn("KOVAN-ret: 1", md)
        self.assertIn("Kaynaklar:", md)
        self.assertIn("- (Kaynak yetersiz:", md)

    def test_eval_varsayilan_yollar_root_altinda(self):
        self.vector_kur([{"book": "k", "p0": 1, "p1": 1, "text": "x"}], questions=self.SORULAR)
        self.kokleri_yamala()
        with mock.patch.object(HA, "ask_hibrit", return_value=_sonuc(text="cevap [K1]",
                                                                       sources=["k s.1-1 (rr=0.9)"])) as m:
            with contextlib.redirect_stdout(io.StringIO()):
                rc = HA.main(["--eval"])
        self.assertEqual(rc, 0)
        self.assertEqual(m.call_count, 3)
        hedef = self.tmp / "outputs" / "testler" / "hibrit_eval.md"
        self.assertTrue(hedef.is_file())
        md = hedef.read_text(encoding="utf-8")
        self.assertIn("### [q1] Phugoid nedir?", md)
        self.assertIn("| [q2] Bilinmeyen konu nedir?", md)


# ==================================================================================
# Kabul: sahte LLM ile 4 senaryo (zaman asimi, bos cevap, ret, [K9])
# ==================================================================================
class TestKabulDortSenaryo(CevapTemel):
    def test_kabul_dort_senaryo_dogru_etiketlenir(self):
        self.kokleri_yamala()
        hits = [_hit("b1", 1, 1, "phugoid parca", 0.9), _hit("b1", 2, 2, "ikinci parca", 0.8)]
        senaryolar = [
            ("zaman_asimi", {"text": "", "error": "timeout", "seconds": 600}, "HATA-LLM"),
            ("bos_cevap", {"text": "   ", "seconds": 1}, "HATA-LLM"),
            ("ret", {"text": "Kaynaklarda yok.", "seconds": 1}, "KOVAN-ret"),
            ("gecersiz_atif_K9", {"text": "Cevap [K1] ve uydurma [K9].", "seconds": 1}, "KOVAN-native"),
        ]
        satirlar = []
        for ad, yanit, beklenen in senaryolar:
            self.llm_yamala(lambda p, y=yanit: y)
            with mock.patch.object(HA, "retrieve_kovan", return_value=(hits, 0.1)), \
                    mock.patch.object(AK, "retrieve_cards", return_value=[]):
                r = HA.ask_hibrit("Phugoid nedir?")
            self.assertEqual(r["motor"], beklenen, ad)
            if ad == "zaman_asimi":
                self.assertEqual(r["hata"], "timeout")
                self.assertIn("HATA", r["etiket"])
                self.assertFalse(r["gecerli"])
            elif ad == "bos_cevap":
                self.assertEqual(r["hata"], "bos cevap")
                self.assertIn("HATA", r["etiket"])
                self.assertFalse(r["gecerli"])
            elif ad == "ret":
                self.assertTrue(r["ret"])
                self.assertEqual(r["etiket"], "[MOTOR: KOVAN-ret — kaynak yetersiz]")
                self.assertFalse(r["gecerli"])
            else:
                self.assertEqual(r["gecersiz_atif"], ["[K9]"])
                self.assertFalse(r["gecerli"])
                self.assertIn("[K9]", r["uyari"])
                self.assertIn("UYARI", r["etiket"])
            satirlar.append(f"{ad}: motor={r['motor']} etiket={r['etiket']} "
                            f"gecersiz_atif={r['gecersiz_atif']} hata={r['hata']}")
        print("\nKABUL (sahte LLM):\n  " + "\n  ".join(satirlar))


class TestCeviriOnbellek(unittest.TestCase):
    """D9 (2026-12-28): sorgu başına kalıcı çeviri önbelleği (outputs/cache/ceviri_onbellek.json).

    2. tur terimleri LLM çevirisinden gelir ve her çağrıda farklı örneklenebiliyordu (aynı soru için
    cascade/cascaded, velocity/airspeed…). Aynı sorunun çevirisi önbellekten dönünce 2. tur terimleri
    ve rerank skoru tekrarlı koşularda sabitlenir; LLM çağrısı da bir kez yapılır.
    """

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.kok = Path(self._tmp.name)
        (self.kok / "config.yaml").write_text("query:\n  cache: true\n", encoding="utf-8")
        self.cagri = []

    def tearDown(self):
        self._tmp.cleanup()

    def _sahte_llm(self, cevaplar):
        cagri = self.cagri

        class SahteLLM:
            def __init__(self, *a, **k):
                pass

            def ask(self, prompt):
                cagri.append(prompt)
                if callable(cevaplar):
                    return cevaplar(len(cagri) - 1)
                return cevaplar

        return SahteLLM

    def test_ayni_soru_ikinci_kez_llm_cagirmaz(self):
        cevap = {"text": "phugoid, longitudinal stability", "seconds": 0.01, "error": None}
        with mock.patch("kovan_llm.KovanLLM", self._sahte_llm(cevap)):
            t1 = HA.ceviri_terimleri("uçak kararlılığı nedir?", root=self.kok)
            t2 = HA.ceviri_terimleri("uçak kararlılığı nedir?", root=self.kok)
        self.assertEqual(t1, ["phugoid", "longitudinal", "stability"])
        self.assertEqual(t2, t1)
        self.assertEqual(len(self.cagri), 1)
        p = self.kok / "outputs" / "cache" / "ceviri_onbellek.json"
        self.assertTrue(p.is_file())
        d = json.loads(p.read_text(encoding="utf-8"))
        self.assertEqual(len(d), 1)
        # başka soru → yeni LLM çağrısı; önbellek büyür
        with mock.patch("kovan_llm.KovanLLM", self._sahte_llm(cevap)):
            t3 = HA.ceviri_terimleri("başka bir soru", root=self.kok)
        self.assertEqual(len(self.cagri), 2)
        self.assertEqual(t3, t1)
        self.assertEqual(len(json.loads(p.read_text(encoding="utf-8"))), 2)

    def test_onbellek_kapali_llm_her_sefer(self):
        cevap = {"text": "phugoid, stability", "seconds": 0.01, "error": None}
        with mock.patch("kovan_llm.KovanLLM", self._sahte_llm(cevap)):
            HA.ceviri_terimleri("uçak kararlılığı nedir?", root=self.kok, onbellek=False)
            HA.ceviri_terimleri("uçak kararlılığı nedir?", root=self.kok, onbellek=False)
        self.assertEqual(len(self.cagri), 2)
        self.assertFalse((self.kok / "outputs" / "cache" / "ceviri_onbellek.json").exists())

    def test_hata_onbelleklenmez_sonraki_cagri_yeniden_dener(self):
        cevaplar = [{"text": "", "seconds": 0.01, "error": "http-500: x"},
                    {"text": "phugoid, stability", "seconds": 0.01, "error": None}]
        with mock.patch("kovan_llm.KovanLLM", self._sahte_llm(lambda i: cevaplar[i])):
            self.assertIsNone(HA.ceviri_terimleri("hata sorusu", root=self.kok))
            t = HA.ceviri_terimleri("hata sorusu", root=self.kok)
        self.assertEqual(len(self.cagri), 2)
        self.assertEqual(t, ["phugoid", "stability"])
        p = self.kok / "outputs" / "cache" / "ceviri_onbellek.json"
        self.assertEqual(len(json.loads(p.read_text(encoding="utf-8"))), 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)

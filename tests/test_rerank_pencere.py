# -*- coding: utf-8 -*-
"""KOVAN - U2 reranker pencere duzeltmesi testleri (Dalga C kalite duzeltmesi).

Tam metin meta sonrasi `ask_kovan.retrieve` reranker'a 2400+ kar chunk veriyordu; CrossEncoder
(max_length=512) uzun metinde skorlari cokertiyordu (xtra17 0.8461 -> 0.0213). Cozum: aday chunk
700 kar / stride 350 kar pencerelere bolunur (chunk v2 sonrasi 2026-12-23: 500/250 yerine), tum (soru, pencere) ciftleri TEK rr.predict
cagrisinda skorlanir, aday skoru = pencerelerinin MAKSIMUMU.

Torch/model/GPU/LLM GEREKTIRMEZ: sahte emb/reranker nesneleri + temp mini index/cards.
Kosu (runtime kokunden):
  python -m unittest discover -s tests -p "test_rerank_pencere.py" -v
"""
import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

RUNTIME = Path(__file__).resolve().parent.parent
SCRIPTS = RUNTIME / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import ask_kovan as AK  # noqa: E402


class SahteRR:
    """CrossEncoder taklidi: .predict cagrilarini ve ciftleri kaydeder; skor skor_fn(q, pencere)."""

    def __init__(self, skor_fn):
        self.skor_fn = skor_fn
        self.cagrilar = []   # her predict cagrisindaki cift sayisi
        self.ciftler = []    # tum (q, pencere) ciftleri

    def predict(self, pairs, show_progress_bar=False):
        pairs = list(pairs)
        self.cagrilar.append(len(pairs))
        self.ciftler.extend(pairs)
        return np.array([self.skor_fn(q, p) for q, p in pairs], dtype=np.float32)


class SahteEmb:
    """SentenceTransformer taklidi: sorguyu sabit birim vektore cevirir."""

    def __init__(self, v):
        self.v = np.asarray(v, dtype=np.float32)

    def encode(self, qs, normalize_embeddings=True):
        return np.tile(self.v, (len(list(qs)), 1))


def _metin_cak(uzunluk, parca, konum):
    """uzunluk kadar 'a' metninin konum..konum+len(parca) araligina parca yerlestirir."""
    L = ["a"] * uzunluk
    L[konum:konum + len(parca)] = list(parca)
    return "".join(L)


class TestPencereBol(unittest.TestCase):
    def test_sabitler(self):
        self.assertEqual(AK.RERANK_PENCERE_KAR, 700)
        self.assertEqual(AK.RERANK_ADIM_KAR, 350)

    def test_kisa_ve_bos_metin_tek_pencere(self):
        self.assertEqual(AK.pencere_bol("kisa metin"), ["kisa metin"])
        self.assertEqual(AK.pencere_bol(""), [""])
        self.assertEqual(AK.pencere_bol(None), [""])
        tam = "x" * 700
        self.assertEqual(AK.pencere_bol(tam), [tam])
        self.assertEqual(len(AK.pencere_bol("x" * 701)), 2)

    def test_1200_kar_uc_pencere(self):
        t = "".join(chr(65 + (i % 26)) for i in range(1200))
        p = AK.pencere_bol(t)   # W=700, stride=350
        self.assertEqual(p, [t[0:700], t[350:1050], t[700:1200]])
        self.assertEqual(len(p), 3)
        self.assertEqual([len(x) for x in p], [700, 700, 500])
        self.assertTrue(all(len(x) <= AK.RERANK_PENCERE_KAR for x in p))
        self.assertTrue(p[-1].endswith(t[-50:]))
        self.assertEqual(p[-1][-1], t[-1])
        self.assertEqual(p[0], t[:700])
        # komsu pencereler stride kadar ortusu (350 kar)
        self.assertEqual(p[0][350:], p[1][:350])

    def test_uzun_metin_son_pencere_sonu_icerir(self):
        t = "".join(chr(97 + (i % 26)) for i in range(5000))
        p = AK.pencere_bol(t)
        self.assertEqual(len(p), 14)   # 0,350,...,4550
        self.assertTrue(all(len(x) <= 700 for x in p))
        self.assertEqual(p[0], t[:700])
        self.assertEqual(p[-1], t[4550:5000])
        self.assertEqual(p[-1][-1], t[-1])
        self.assertEqual(len(AK.pencere_bol("x" * 700)), 1)
        self.assertEqual(len(AK.pencere_bol("x" * 701)), 2)   # 0-700, 350-701

    def test_ozel_W_stride_ve_atlamali(self):
        self.assertEqual(AK.pencere_bol("abcdefghij", W=4, stride=2),
                         ["abcd", "cdef", "efgh", "ghij"])
        # stride >= W (atlamali) olsa bile son pencere metnin sonunu icerir, bos pencere yok
        p = AK.pencere_bol("abcdefghij", W=3, stride=5)
        self.assertTrue(all(len(x) <= 3 and x for x in p))
        self.assertTrue(p[-1].endswith("j"))
        with self.assertRaises(ValueError):
            AK.pencere_bol("abc", W=0)
        with self.assertRaises(ValueError):
            AK.pencere_bol("abc", W=10, stride=0)


class TestRerankPuanla(unittest.TestCase):
    def setUp(self):
        # Bu sinif NORMAL (pencere bazli) reranker modunu sinar; CPU-only makinede de
        # KOVAN_CPU_HIZLI otomatigi kapali tutulur (CPU hizli mod testleri: test_paket_modu.py).
        p = mock.patch.dict(os.environ, {"KOVAN_CPU_HIZLI": "0"})
        p.start()
        self.addCleanup(p.stop)

    def test_tek_predict_max_skor_ve_ciftler(self):
        q = "phugoid nedir?"
        metinler = [
            _metin_cak(300, "AAA", 297),            # kisa (1 pencere) -> 0.20
            _metin_cak(1200, "HEDEF", 1045),        # uzun: 350-1050 penceresi HEDEF ile biter -> 0.95
            _metin_cak(800, "ZZZ", 797),            # son penceresi (350-800) ZZZ ile biter -> 0.10
        ]

        def skor_fn(soru, pencere):
            self.assertEqual(soru, q)
            if pencere.endswith("HEDEF"):
                return 0.95
            if pencere.endswith("AAA"):
                return 0.20
            if pencere.endswith("ZZZ"):
                return 0.10
            return 0.05

        rr = SahteRR(skor_fn)
        skorlar = AK.rerank_puanla(rr, q, metinler)
        # pencere sayilari (W=700/350): 1 + 3 + 2 = 6; tek predict cagrisi
        self.assertEqual(rr.cagrilar, [6])
        self.assertEqual(len(rr.ciftler), 6)
        self.assertTrue(all(s == q for s, _p in rr.ciftler))
        # ciftler metin sirasiyla ve pencere sirasiyla
        beklenen_pencere = []
        for m in metinler:
            beklenen_pencere.extend(AK.pencere_bol(m))
        self.assertEqual([p for _s, p in rr.ciftler], beklenen_pencere)
        # donen skorlar her metin icin pencerelerinin max'i (uzun metin 0.95; sonu ZZZ olsa bile)
        self.assertEqual(len(skorlar), 3)
        self.assertIsInstance(skorlar[0], float)
        self.assertAlmostEqual(skorlar[0], 0.20, places=5)
        self.assertAlmostEqual(skorlar[1], 0.95, places=5)
        self.assertAlmostEqual(skorlar[2], 0.10, places=5)
        # 1200'lik metnin 2. penceresi (350-1050) tam HEDEF ile bitiyor
        self.assertTrue(metinler[1][350:1050].endswith("HEDEF"))
        self.assertFalse(metinler[1].endswith("HEDEF"))

    def test_bos_liste_predict_cagirmaz(self):
        rr = SahteRR(lambda q, p: 0.5)
        self.assertEqual(AK.rerank_puanla(rr, "soru", []), [])
        self.assertEqual(rr.cagrilar, [])

    def test_kisa_metinler_tek_pencere_eski_skor(self):
        rr = SahteRR(lambda q, p: len(p) / 1000.0)
        skorlar = AK.rerank_puanla(rr, "s", ["abc", "de"])
        self.assertEqual(rr.cagrilar, [2])
        self.assertEqual(rr.ciftler, [("s", "abc"), ("s", "de")])
        self.assertAlmostEqual(skorlar[0], 0.003, places=6)
        self.assertAlmostEqual(skorlar[1], 0.002, places=6)


class TestRetrievePencereAkisi(unittest.TestCase):
    """retrieve/retrieve_cards: uzun chunk'in kisa penceresindeki yuksek skor adayi one cikarir."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="kovan_rr_"))
        self._saved = (AK.IDXD, AK.CARDSD, AK._CARDS, AK.emb_model, AK.rerank_model)
        # Normal (pencere bazli) mod; CPU-only makinede KOVAN_CPU_HIZLI=0 ile sabitlenir.
        p = mock.patch.dict(os.environ, {"KOVAN_CPU_HIZLI": "0"})
        p.start()
        self.addCleanup(p.stop)

    def tearDown(self):
        AK.IDXD, AK.CARDSD, AK._CARDS, AK.emb_model, AK.rerank_model = self._saved
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _index_kur(self):
        """3 chunk: 0 uzun (gizli yuksek pencere), 1 ve 2 kisa. Kosinus sirasi 0 > 1 > 2."""
        idxd = self.tmp / "index" / "vector"
        idxd.mkdir(parents=True, exist_ok=True)
        E = np.array([[1.0, 0.0, 0.0, 0.0],
                      [0.9, 0.1, 0.0, 0.0],
                      [0.8, 0.2, 0.0, 0.0]], dtype=np.float32)
        E /= np.linalg.norm(E, axis=1, keepdims=True)
        np.save(idxd / "_all.npy", E)
        # 1300 kar uzun metin: 350-1050 penceresi "JACKPOT" ile biter; metnin sonu 'a' (eski tam
        # metin skorlamasinda 0.01 alirdi, pencere max ile 0.95)
        uzun = _metin_cak(1300, "JACKPOT", 1043)
        meta = [
            {"book": "uzun-kitap", "p0": 1, "p1": 1, "text": uzun},
            {"book": "kisa-bir", "p0": 2, "p1": 2, "text": "kisa parca KISA1"},
            {"book": "kisa-iki", "p0": 3, "p1": 3, "text": "kisa parca KISA2"},
        ]
        (idxd / "_all.meta.jsonl").write_text(
            "".join(json.dumps(x, ensure_ascii=False) + "\n" for x in meta), encoding="utf-8")
        return idxd, meta, uzun

    @staticmethod
    def _skor_fn(soru, pencere):
        if pencere.endswith("JACKPOT"):
            return 0.95
        if "KISA1" in pencere:
            return 0.30
        if "KISA2" in pencere:
            return 0.20
        return 0.01

    def test_retrieve_uzun_chunk_pencere_max_ile_birinci(self):
        idxd, meta, uzun = self._index_kur()
        rr = SahteRR(self._skor_fn)
        AK.IDXD = idxd
        AK.emb_model = lambda: SahteEmb([1.0, 0.0, 0.0, 0.0])
        AK.rerank_model = lambda: rr
        hits = AK.retrieve("phugoid nedir?", top_k=3, cand=3)
        # tek predict cagrisi; cift sayisi = 3 (uzun, W=700/350) + 1 + 1 = 5
        self.assertEqual(rr.cagrilar, [5])
        self.assertEqual(len(rr.ciftler), 5)
        self.assertTrue(all(s == "phugoid nedir?" for s, _p in rr.ciftler))
        self.assertTrue(any(p.endswith("JACKPOT") for _s, p in rr.ciftler))
        # uzun chunk (vektor benzerligi zaten ilk) penceredeki 0.95 ile ilk sirada
        self.assertEqual([m["book"] for m, _s in hits], ["uzun-kitap", "kisa-bir", "kisa-iki"])
        self.assertEqual([h[0] for h in hits], meta)
        self.assertAlmostEqual(hits[0][1], 0.95, places=5)
        self.assertAlmostEqual(hits[1][1], 0.30, places=5)
        self.assertAlmostEqual(hits[2][1], 0.20, places=5)
        self.assertTrue(all(isinstance(sc, float) for _m, sc in hits))
        # top_k=2 ilk iki
        hits2 = AK.retrieve("phugoid nedir?", top_k=2, cand=3)
        self.assertEqual([m["book"] for m, _s in hits2], ["uzun-kitap", "kisa-bir"])

    def test_retrieve_uzun_chunk_vektor_benzerligi_dusukken_de_one_cikar(self):
        """Pencere max, vektor sirasini ezebilir: uzun chunk vektor 3. sirada olsa da skorla birinci."""
        idxd, meta, uzun = self._index_kur()
        # vektor benzerligini ters cevir: kisa chunk'lar one, uzun chunk sona
        E = np.array([[0.5, 0.5, 0.5, 0.5],
                      [1.0, 0.0, 0.0, 0.0],
                      [0.9, 0.1, 0.0, 0.0]], dtype=np.float32)
        E /= np.linalg.norm(E, axis=1, keepdims=True)
        np.save(idxd / "_all.npy", E)
        rr = SahteRR(self._skor_fn)
        AK.IDXD = idxd
        AK.emb_model = lambda: SahteEmb([1.0, 0.0, 0.0, 0.0])
        AK.rerank_model = lambda: rr
        hits = AK.retrieve("soru", top_k=3, cand=3)
        self.assertEqual(rr.cagrilar, [5])
        self.assertEqual([m["book"] for m, _s in hits], ["uzun-kitap", "kisa-bir", "kisa-iki"])
        self.assertAlmostEqual(hits[0][1], 0.95, places=5)

    def _cards_kur(self):
        """2 kart: 0 uzun (gizli MUHTESEM penceresi 0.90), 1 kisa (KISA -> 0.03)."""
        fc = self.tmp / "fact_cards"
        fc.mkdir(parents=True, exist_ok=True)
        uzun_kart = _metin_cak(1200, "MUHTESEM", 1042)   # 350-1050 penceresi MUHTESEM ile biter
        meta = [
            {"name": "Uzun kart", "type": "OLGU", "text": uzun_kart, "books": "b1", "deg": 2},
            {"name": "Kisa kart", "type": "OLGU", "text": "kisa kart KISA", "books": "b2", "deg": 1},
        ]
        (fc / "cards.jsonl").write_text(
            "".join(json.dumps(x, ensure_ascii=False) + "\n" for x in meta), encoding="utf-8")
        E = np.array([[1.0, 0.0, 0.0, 0.0],
                      [0.9, 0.1, 0.0, 0.0]], dtype=np.float32)
        E /= np.linalg.norm(E, axis=1, keepdims=True)
        np.save(fc / "cards.npy", E.astype(np.float16))
        return fc, meta

    def test_retrieve_cards_pencere_max_ve_esik(self):
        fc, meta = self._cards_kur()

        def skor_fn(soru, pencere):
            if pencere.endswith("MUHTESEM"):
                return 0.90
            if "KISA" in pencere:
                return 0.03
            return 0.02

        rr = SahteRR(skor_fn)
        AK.CARDSD = fc
        AK._CARDS = None
        AK.emb_model = lambda: SahteEmb([1.0, 0.0, 0.0, 0.0])
        AK.rerank_model = lambda: rr
        # esik 0.05: yalniz uzun kart (pencere max 0.90) gecer; kisa kart 0.03 < 0.05 elenir
        got = AK.retrieve_cards("soru", top_k=3, cand=2, esik=0.05)
        self.assertEqual(rr.cagrilar, [4])   # 1200 kar uzun kart 3 pencere (W=700/350) + kisa kart 1 pencere
        self.assertEqual(len(rr.ciftler), 4)
        self.assertEqual([(m["name"], round(s, 4)) for m, s in got], [("Uzun kart", 0.9)])
        # esik 0.0: ikisi de gelir, uzun kart 0.90 ile ilk sirada
        rr2 = SahteRR(skor_fn)
        AK.rerank_model = lambda: rr2
        got2 = AK.retrieve_cards("soru", top_k=3, cand=2, esik=0.0)
        self.assertEqual([m["name"] for m, _s in got2], ["Uzun kart", "Kisa kart"])
        self.assertAlmostEqual(got2[0][1], 0.90, places=5)
        self.assertAlmostEqual(got2[1][1], 0.03, places=5)
        self.assertTrue(all(s == "soru" for s, _p in rr2.ciftler))

    def test_retrieve_satir_uyumsuzlugunda_hata(self):
        idxd = self.tmp / "bozuk"
        idxd.mkdir(parents=True)
        np.save(idxd / "_all.npy", np.ones((2, 4), dtype=np.float32))
        (idxd / "_all.meta.jsonl").write_text('{"book":"b","p0":1,"p1":1,"text":"x"}\n', encoding="utf-8")
        AK.IDXD = idxd
        with mock.patch.object(AK, "emb_model", return_value=SahteEmb([1.0, 0.0, 0.0, 0.0])):
            with self.assertRaises(ValueError):
                AK.retrieve("soru")


if __name__ == "__main__":
    unittest.main(verbosity=2)

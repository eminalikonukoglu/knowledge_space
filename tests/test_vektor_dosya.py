"""vektor_dosya: az bellekli arama aynı sonucu verir, yazılan dosya np.save ile birebir aynıdır, dosya kilitli kalmaz."""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import vektor_dosya as vd  # noqa: E402


def _birim(n, d, tohum=0):
    E = np.random.default_rng(tohum).standard_normal((n, d)).astype(np.float32)
    return E / np.linalg.norm(E, axis=1, keepdims=True)


class VektorDosyaTestleri(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.t = Path(t.name)
        self.npy, self.js = self.t / "_all.npy", self.t / "_all.meta.jsonl"

    def test_yakin_tam_hesapla_ayni(self):
        for tur in (np.float32, np.float16):
            E = _birim(3000, 64).astype(tur)
            np.save(self.npy, E)
            K = vd.KucukVektor(self.npy)
            self.assertEqual((K.shape, K.dtype, len(K)), ((3000, 64), tur, 3000))
            for q in _birim(20, 64, 1):
                tam = E.astype(np.float32) @ q
                np.testing.assert_allclose(K.puanla(q), tam, atol=0.02)
                self.assertEqual(K.yakin(q, 24), np.argsort(-tam)[:24].tolist())
                np.testing.assert_allclose(K.kesin([7, 3, 7], q), tam[[7, 3, 7]], atol=1e-6)
                g = np.arange(3000) % 3 == 0
                self.assertEqual(K.yakin(q, 5, g), [i for i in np.argsort(-tam).tolist() if g[i]][:5])
            self.assertEqual(K.yakin(q, 5, np.zeros(3000, dtype=bool)), [])

    def test_sifir_ve_bozuk_satir(self):
        E = _birim(5, 8)
        E[1], E[2, 0] = 0, np.nan
        np.save(self.npy, E)
        K = vd.KucukVektor(self.npy)
        sira = K.yakin(E[0], 5)
        self.assertEqual((sira[0], 2 in sira, len(sira)), (0, False, 4))

    def test_satirlar_diskten(self):
        satirlar = [{"book": "a", "text": "satır\u2028ayırıcı ğüş"}, {"book": " b ", "text": "iki"}, {"text": "adsız"}]
        self.js.write_text("\n".join(json.dumps(s, ensure_ascii=False) for s in satirlar) + "\n\n", encoding="utf-8")
        J = vd.JsonSatirlari(self.js, "book")
        self.assertEqual((len(J), J[0], J.oku([2, 0])), (3, satirlar[0], [satirlar[2], satirlar[0]]))
        self.assertEqual(J.maske(lambda ad: ad != "b").tolist(), [True, False, True])
        self.js.write_text('{"book": "a"}\nbozuk\n[1]\n', encoding="utf-8")
        with self.assertRaises(ValueError):
            vd.JsonSatirlari(self.js, "book")
        self.assertEqual(vd.JsonSatirlari(self.js, "book", bozuk_bos=True).oku([1, 2]), [{}, {}])

    def test_yazilan_np_save_ile_ayni(self):
        E = _birim(10, 16)
        with vd.CiftYazici(self.npy, self.js) as c:
            for a in (0, 4, 8):
                c.append(E[a:a + 4])
                c.extend({"book": f"k{i}"} for i in range(a, min(a + 4, 10)))
            self.assertFalse(self.npy.exists())
            c.bitir()
        np.save(self.t / "np.npy", E)
        self.assertEqual(self.npy.read_bytes(), (self.t / "np.npy").read_bytes())
        self.assertEqual([s["book"] for s in vd.JsonSatirlari(self.js, "book").oku(range(10))], [f"k{i}" for i in range(10)])
        self.assertEqual(sorted(os.listdir(self.t)), ["_all.meta.jsonl", "_all.npy", "np.npy"])

    def test_yarida_kalirsa_eskisi_durur_artik_silinir(self):
        self.npy.write_bytes(b"eski")
        (self.t / "._all.npy.tmp99").write_bytes(b"artik")
        with self.assertRaises(ZeroDivisionError), vd.CiftYazici(self.npy, self.js) as c:
            c.append(_birim(2, 4))
            1 / 0
        with vd.CiftYazici(self.npy, self.js) as c, self.assertRaises(ValueError):
            c.append(_birim(2, 4))
            c.extend([{}])
            c.bitir()                       # 2 vektör, 1 satır
        with vd.CiftYazici(self.npy, self.js) as c, self.assertRaises(ValueError):
            c.append(_birim(2, 4))
            c.append(_birim(2, 5))
        self.assertEqual((self.npy.read_bytes(), os.listdir(self.t)), (b"eski", ["_all.npy"]))

    def test_onden_oku_sirayi_korur_ve_ilerideki_isleri_okur(self):
        okunan = []

        def dosyalar(i):
            okunan.append(i)
            return [self.npy, Path(self.t) / "olmayan"]
        self.npy.write_bytes(b"x")
        g = vd.onden_oku(range(50), dosyalar, isci=4, ileri=10)
        self.assertEqual(next(g), 0)
        self.assertLessEqual(len(okunan), 11)               # bütün listeyi birden belleğe çekmez
        self.assertEqual(list(g), list(range(1, 50)))
        self.assertEqual(sorted(okunan), list(range(50)))
        g = vd.onden_oku(range(50), dosyalar, isci=2, ileri=5)
        next(g)
        g.close()                                           # yarıda bırakılınca iş parçacıkları kapanır
        self.assertEqual(list(vd.onden_oku([], dosyalar)), [])

    def test_yuklu_indeks_yenilenebilir(self):
        """Windows'ta asıl sorun: arama servisi açıkken yeni indeks yazılabilmeli, eski yükleme bunu fark etmeli."""
        def yaz(n):
            with vd.CiftYazici(self.npy, self.js) as c:
                c.append(_birim(n, 4))
                c.extend({"book": "a"} for _ in range(n))
                c.bitir()
        yaz(3)
        K, J = vd.KucukVektor(self.npy), vd.JsonSatirlari(self.js, "book")
        K.yakin(np.ones(4), 2), J[0]
        yaz(5)
        with self.assertRaises(vd.DosyaDegisti):
            K.yakin(np.ones(4), 2)
        with self.assertRaises(vd.DosyaDegisti):
            J.oku([0])


if __name__ == "__main__":
    unittest.main()

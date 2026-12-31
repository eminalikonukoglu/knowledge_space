"""UZAY — vektör + JSONL dosya çifti: az bellekle okuma, parça parça yazma.

_all.npy ile _all.meta.jsonl tümüyle belleğe alınınca parça başına ~7 KB tutuyordu (22.000 eserde ~13 GB).
Burada ~1 KB tutulur, sonuç değişmez:
  KucukVektor    vektörler int8 + satır ölçeği; en yakın adaylar asıl dosyadan okunup kesin puanla sıralanır
  JsonSatirlari  metinler diskte kalır; bellekte yalnız satırın yeri ve eser adı durur
  CiftYazici     iki dosyayı ekleye ekleye geçici adla yazar, bitince ikisini birden yerine koyar

Okurken dosya açık bırakılmaz: Windows'ta açık (mmap) dosyanın üstüne yazılamaz, işleme hattı yeni indeksi koyamazdı.
Yalnız numpy ister; taşınabilir pakete de girer.
"""
import json
import os
from array import array
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

OKUMA_BLOK = 8192       # yüklerken bir kerede float32'ye açılan satır
TARAMA_BLOK = 256       # ararken bir kerede açılan satır (işlemci önbelleğine sığar)
TARAMA_IS = 4
ADAY_KAT, ADAY_EN_AZ = 3, 72        # asıl dosyadan yeniden puanlanan aday
YERLESTIR_ARALIK = (0.1, 0.5, 1.0, 2.0, 5.0) + (10.0,) * 18     # okuyan süreç büyük dosyayı bırakana dek (~3 dk)


class DosyaDegisti(RuntimeError):
    """Yüklenen dosya bu arada yenilendi; yeniden yükleyip sormak gerekir."""


def _imza(st):
    return st.st_mtime_ns, st.st_size


def _ac(yol, imza):
    f = open(yol, "rb")
    if _imza(os.fstat(f.fileno())) != imza:
        f.close()
        raise DosyaDegisti(f"{Path(yol).name} yenilendi")
    return f


class KucukVektor:
    """n×d .npy (float32/float16) vektörleri; bellekte n×d int8."""

    def __init__(self, yol):
        self.yol = Path(yol)
        self.imza = _imza(os.stat(self.yol))
        E = np.load(self.yol, mmap_mode="r")
        if E.ndim != 2 or not E.flags.c_contiguous:
            raise ValueError(f"{self.yol.name}: satır satır yazılmış 2 boyutlu dizi bekleniyordu")
        self.shape, self.dtype, self._bas = E.shape, E.dtype, int(E.offset)
        self._i8 = np.empty(E.shape, dtype=np.int8)
        self._olcek = np.empty(E.shape[0], dtype=np.float32)
        for a in range(0, E.shape[0], OKUMA_BLOK):
            b = np.asarray(E[a:a + OKUMA_BLOK], dtype=np.float32)
            o = np.abs(b).max(axis=1) / 127
            self._olcek[a:a + len(b)] = o
            self._i8[a:a + len(b)] = np.rint(np.nan_to_num(b / np.where(o > 0, o, 1)[:, None]))
        del E                                   # mmap burada kapanır

    def __len__(self):
        return int(self.shape[0])

    def puanla(self, qv):
        """Bütün satırların yaklaşık benzerliği (float32)."""
        n, d = self.shape
        qv = np.asarray(qv, dtype=np.float32)
        out = np.empty(n, dtype=np.float32)

        def tara(baslar):
            ara = np.empty((TARAMA_BLOK, d), dtype=np.float32)
            for a in baslar:
                k = min(TARAMA_BLOK, n - a)
                np.copyto(ara[:k], self._i8[a:a + k])
                out[a:a + k] = ara[:k] @ qv

        baslar = range(0, n, TARAMA_BLOK)
        if len(baslar) <= TARAMA_IS:
            tara(baslar)
        else:
            with ThreadPoolExecutor(TARAMA_IS) as ex:
                list(ex.map(tara, [baslar[i::TARAMA_IS] for i in range(TARAMA_IS)]))
        out *= self._olcek
        return out

    def kesin(self, satirlar, qv):
        """Verilen satırların asıl dosyadaki vektörle benzerliği."""
        boy = self.shape[1] * self.dtype.itemsize
        out = np.empty(len(satirlar), dtype=np.float32)
        with _ac(self.yol, self.imza) as f:
            for j in np.argsort(satirlar):
                f.seek(self._bas + int(satirlar[j]) * boy)
                out[j] = np.frombuffer(f.read(boy), dtype=self.dtype).astype(np.float32) @ qv
        return out

    def yakin(self, qv, k, gecerli=None):
        """En yakın k satırın numarası, yakından uzağa. gecerli: satır başına bool; False olan hiç gelmez."""
        s = self.puanla(qv)
        s[np.isnan(s)] = -np.inf
        if gecerli is not None:
            s[~gecerli] = -np.inf
        m = min(len(s), max(ADAY_KAT * int(k), ADAY_EN_AZ))
        aday = np.argpartition(-s, m - 1)[:m] if m else np.empty(0, dtype=np.int64)
        aday = aday[np.isfinite(s[aday])]
        return [int(i) for i in aday[np.lexsort((aday, -self.kesin(aday, qv)))][:int(k)]]


class JsonSatirlari:
    """JSONL satırları; i. satır istenince dosyadan okunur. alan: bellekte tutulan süzme alanı (eser adı)."""

    def __init__(self, yol, alan, bozuk_bos=False):
        self.yol, self.bozuk_bos = Path(yol), bozuk_bos
        self.imza = _imza(os.stat(self.yol))
        yer, kod, adlar, p = array("q"), array("i"), {}, 0
        with open(self.yol, "rb") as f:
            for ln in f:
                if ln.strip():
                    yer.append(p)
                    ad = str(self._coz(ln).get(alan) or "").strip()
                    kod.append(adlar.setdefault(ad, len(adlar)))
                p += len(ln)
        self._yer, self._kod, self._adlar = yer, np.array(kod, dtype=np.int32), list(adlar)

    def _coz(self, ln):
        try:
            o = json.loads(ln)
            if isinstance(o, dict):
                return o
            raise ValueError(f"{self.yol.name}: satır JSON nesnesi değil")
        except ValueError:
            if self.bozuk_bos:
                return {}
            raise

    def __len__(self):
        return len(self._yer)

    def __getitem__(self, i):
        return self.oku([i])[0]

    def oku(self, satirlar):
        """Verilen satırların içeriği, verilen sırayla."""
        out = []
        with _ac(self.yol, self.imza) as f:
            for i in satirlar:
                f.seek(self._yer[i])
                out.append(self._coz(f.readline()))
        return out

    def maske(self, uygun):
        """uygun(alan değeri) doğru olan satırlar True."""
        return np.array([bool(uygun(a)) for a in self._adlar], dtype=bool)[self._kod]


def onden_oku(isler, dosyalar, isci: int = 16, ileri: int = 64):
    """`isler`i sırayla verir; ilerideki işlerin dosyalarını (`dosyalar(iş)`) yan yana okuyup işletim sisteminin önbelleğine alır.

    Sabit diskte binlerce küçük dosyayı tek tek okumak eser başına 385 ms, böyle 75 ms sürer.
    """
    def oku(x):
        for p in dosyalar(x):
            try:
                with open(p, "rb") as f:
                    while f.read(1 << 20):
                        pass
            except OSError:
                pass                # asıl okuyan kendi hatasını verir

    isler = list(isler)
    havuz = ThreadPoolExecutor(isci)
    try:
        sira = [havuz.submit(oku, x) for x in isler[:ileri]]
        for i, x in enumerate(isler):
            sira[i].result()
            sira[i] = None
            if i + ileri < len(isler):
                sira.append(havuz.submit(oku, isler[i + ileri]))
            yield x
    finally:
        havuz.shutdown(cancel_futures=True)


class CiftYazici:
    """vektör (.npy) + satır (.jsonl) çiftini ekleyerek yazar; bitir() çağrılmazsa eski çift olduğu gibi kalır."""

    BASLIK = 128

    def __init__(self, npy, jsonl, dtype=np.float32):
        self.npy, self.jsonl, self.dtype = Path(npy), Path(jsonl), np.dtype(dtype)
        self.n = self.satir = self.bayt = 0      # vektör, satır, satır dosyasına yazılan bayt
        self.d = None
        self._gecici = [p.with_name(f".{p.name}.tmp{os.getpid()}") for p in (self.npy, self.jsonl)]
        for p in (self.npy, self.jsonl):        # yarıda kesilmiş eski yazımın artığı
            for artik in p.parent.glob(f".{p.name}.tmp*"):
                artik.unlink(missing_ok=True)
        self._v = open(self._gecici[0], "wb")
        self._m = open(self._gecici[1], "wb")
        self._v.write(b"\0" * self.BASLIK)

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self._v.close()
        self._m.close()
        for p in self._gecici:
            p.unlink(missing_ok=True)

    def __len__(self):
        return self.n

    def append(self, E):
        E = np.ascontiguousarray(E, dtype=self.dtype)
        if E.ndim != 2 or self.d not in (None, E.shape[1]):
            raise ValueError(f"vektör boyutu uyuşmuyor: {E.shape}, beklenen sütun {self.d}")
        self.d = E.shape[1]
        self._v.write(E.data)
        self.n += len(E)

    def extend(self, satirlar):
        for s in satirlar:
            self.hazir_satir((json.dumps(s, ensure_ascii=False) + "\n").encode("utf-8"), 1)

    def hazir_satir(self, bayt, n):
        """Daha önce bu sınıfın yazdığı n satırı olduğu gibi ekler."""
        self._m.write(bayt)
        self.satir += n
        self.bayt += len(bayt)

    def bitir(self):
        if self.n != self.satir or self.d is None:
            raise ValueError(f"vektör ({self.n}) ve satır ({self.satir}) sayısı uyuşmuyor")
        from kaynak_veri import replace_dayanikli
        b = repr({"descr": self.dtype.str, "fortran_order": False, "shape": (self.n, self.d)})
        b = b[:-1] + ", }"                      # np.save ile aynı yazım
        self._v.seek(0)
        self._v.write(b"\x93NUMPY\x01\x00" + (self.BASLIK - 10).to_bytes(2, "little")
                      + b.encode("latin1").ljust(self.BASLIK - 11) + b"\n")
        for f in (self._v, self._m):
            f.flush()
            os.fsync(f.fileno())
            f.close()
        for gecici, hedef in zip(self._gecici, (self.npy, self.jsonl)):
            replace_dayanikli(gecici, hedef, YERLESTIR_ARALIK)

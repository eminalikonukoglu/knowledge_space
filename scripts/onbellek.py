"""UZAY — eser başına hesap önbelleği (yalnız stdlib).

Binlerce eserli korpusta bazı adımlar her turda bütün metinleri sabit diskten baştan okuyordu. Dosyalarının boyutu ve
değişme anı aynı kalan eserin sonucu buradan gelir. Önbellek dosyası silinir ya da bozulursa yalnız hız kaybolur.
"""
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from kaynak_veri import replace_dayanikli


class Onbellek:
    """yol: JSON dosyası (None: saklama). surum: hesabı belirleyen ayarlar; değişince eski sonuçların hepsi düşer."""

    def __init__(self, yol, surum):
        self.yol, self.surum = Path(yol) if yol else None, surum
        self._eski, self._yeni = {}, {}
        try:
            o = json.loads(self.yol.read_text(encoding="utf-8")) if self.yol else {}
            if o.get("surum") == surum and isinstance(o.get("eser"), dict):
                self._eski = o["eser"]
        except (OSError, ValueError, AttributeError):
            pass

    @staticmethod
    def iz(*yollar) -> list:
        """Dosyaların [değişme anı, boyut] dizisi; olmayan dosya None. Dosyalar okunmadan ÖNCE alınmalı."""
        out = []
        for p in yollar:
            try:
                st = os.stat(p) if p else None
            except OSError:
                st = None
            out.append([st.st_mtime_ns, st.st_size] if st else None)
        return out

    def var(self, ad: str, anahtar) -> bool:
        k = self._eski.get(ad)
        return isinstance(k, list) and len(k) == 2 and k[0] == anahtar

    def al(self, ad: str, anahtar, hesapla):
        """`anahtar` son koşudakiyle aynıysa saklanan sonuç; değilse hesapla(). İkisi de JSON'a yazılabilir olmalı."""
        sonuc = self._eski[ad][1] if self.var(ad, anahtar) else hesapla()
        self._yeni[ad] = [anahtar, sonuc]
        return sonuc

    def kaydet(self):
        """Yalnız bu koşuda istenen eserleri yazar (silinen eser düşer); değişen yoksa dosyaya dokunmaz."""
        if self.yol is None or self._yeni == self._eski:
            return
        gecici = self.yol.with_name(f".{self.yol.name}.tmp{os.getpid()}")
        try:
            self.yol.parent.mkdir(parents=True, exist_ok=True)
            gecici.write_text(json.dumps({"surum": self.surum, "eser": self._yeni}, ensure_ascii=False,
                                         separators=(",", ":")), encoding="utf-8")
            replace_dayanikli(gecici, self.yol)
        except (OSError, ValueError):           # yazılamadıysa sonraki koşu yeniden hesaplar
            gecici.unlink(missing_ok=True)

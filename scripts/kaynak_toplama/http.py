# -*- coding: utf-8 -*-
"""Ortak HTTP istemcisi: certifi TLS, UA, host kapısı, retry/backoff, önbellek, kota.

Kurallar (plan §4.1):
- TLS doğrulaması daima açık (certifi); doğrulamayı devre dışı bırakan seçenek yoktur.
- Host başına en fazla 2 eşzamanlı istek (HostKapisi).
- 408/425/429/5xx/timeout/bağlantı kopması → sınırlı retry + Retry-After; 4xx (403 dahil) retry YOK.
- URL'ler log/hata mesajlarında maskelenir; Authorization başlığı hiçbir yere yazılmaz.
"""
from __future__ import annotations

import base64
import hashlib
import json
import socket
import sqlite3
import ssl
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Any, Callable

try:  # certifi mevcut (requirements.txt)
    import certifi
except Exception:  # pragma: no cover
    certifi = None

from .ayarlar import Ayarlar, maskele, maskele_metin

SURUM = "1.0.0"
RETRY_DURUMLAR = frozenset({408, 425, 429, 500, 502, 503, 504})
YENIDEN_DENENMEYEN = frozenset({400, 401, 403, 404, 405, 410, 422, 451})


def ssl_baglami() -> ssl.SSLContext:
    """TLS bağlamı: certifi CA + hostname/verify açık."""
    cafile = certifi.where() if certifi is not None else None
    return ssl.create_default_context(cafile=cafile)


class HttpHatasi(Exception):
    """HTTP katmanı hatası. durum: HTTP kodu (varsa), retry_after: saniye."""

    def __init__(self, mesaj: str, durum: int | None = None, url: str | None = None,
                 retry_after: float | None = None, govde: bytes | None = None):
        super().__init__(maskele_metin(mesaj))
        self.durum = durum
        self.url = maskele(url) if url else None
        self.retry_after = retry_after
        self.govde = govde
        self.mesaj = mesaj

    @property
    def yeniden_denenebilir(self) -> bool:
        if self.durum is None:
            return True
        return self.durum in RETRY_DURUMLAR


@dataclass
class HttpYanit:
    durum: int
    basliklar: dict
    govde: bytes
    url: str
    onbellekten: bool = False

    def metin(self) -> str:
        return self.govde.decode("utf-8", "replace")

    def json(self):
        try:
            return json.loads(self.govde.decode("utf-8-sig"))
        except Exception as e:
            ilk = " ".join(self.govde[:130].decode("utf-8", "replace").split())
            raise HttpHatasi("Yanıt JSON değil: " + ilk, self.durum, self.url) from e


class HostKapisi:
    """Host başına eşzamanlı istek sınırı (varsayılan 2)."""

    def __init__(self, limit: int = 2):
        self.limit = max(1, int(limit))
        self._kilit = threading.Lock()
        self._kapilar: dict[str, threading.Semaphore] = {}

    def al(self, host: str) -> threading.Semaphore:
        h = (host or "").lower()
        with self._kilit:
            s = self._kapilar.get(h)
            if s is None:
                s = threading.Semaphore(self.limit)
                self._kapilar[h] = s
            return s


class Onbellek:
    """SQLite: HTTP yanıt önbelleği + günlük kota sayaçları (thread-safe)."""

    def __init__(self, yol: Path | str):
        self.yol = Path(yol)
        self.yol.parent.mkdir(parents=True, exist_ok=True)
        self._kilit = threading.RLock()
        self._db = sqlite3.connect(str(self.yol), check_same_thread=False, timeout=15.0)
        with self._kilit:
            self._db.execute("CREATE TABLE IF NOT EXISTS onbellek (anahtar TEXT PRIMARY KEY, zaman REAL, deger TEXT)")
            self._db.execute("CREATE TABLE IF NOT EXISTS kota (kaynak TEXT, gun TEXT, cagri INTEGER DEFAULT 0, "
                             "usd REAL DEFAULT 0, PRIMARY KEY (kaynak, gun))")
            self._db.commit()

    @staticmethod
    def gun() -> str:
        return datetime.now(timezone.utc).strftime("%Y-%m-%d")

    def al(self, anahtar: str, ttl: float) -> dict | None:
        if ttl <= 0:
            return None
        with self._kilit:
            satir = self._db.execute("SELECT zaman, deger FROM onbellek WHERE anahtar=?", (anahtar,)).fetchone()
        if not satir:
            return None
        if time.time() - float(satir[0]) > float(ttl):
            return None
        try:
            return json.loads(satir[1])
        except ValueError:
            return None

    def koy(self, anahtar: str, durum: int, basliklar: dict, govde: bytes) -> None:
        deger = json.dumps({"durum": int(durum), "basliklar": dict(basliklar or {}),
                            "govde_b64": base64.b64encode(govde).decode("ascii")})
        with self._kilit:
            self._db.execute("INSERT OR REPLACE INTO onbellek (anahtar, zaman, deger) VALUES (?,?,?)",
                             (anahtar, time.time(), deger))
            self._db.commit()

    def kota_ekle(self, kaynak: str, cagri: int = 1, usd: float = 0.0, gun: str | None = None) -> dict:
        g = gun or self.gun()
        with self._kilit:
            self._db.execute("INSERT INTO kota (kaynak, gun, cagri, usd) VALUES (?,?,?,?) "
                             "ON CONFLICT(kaynak, gun) DO UPDATE SET cagri = cagri + excluded.cagri, usd = usd + excluded.usd",
                             (kaynak, g, int(cagri), float(usd)))
            self._db.commit()
            satir = self._db.execute("SELECT cagri, usd FROM kota WHERE kaynak=? AND gun=?", (kaynak, g)).fetchone()
        return {"gun": g, "cagri": int(satir[0]), "tahmini_usd": round(float(satir[1]), 6)}

    def kota_oku(self, kaynak: str | None = None, gun: str | None = None) -> list[dict]:
        g = gun or self.gun()
        with self._kilit:
            if kaynak:
                satirlar = self._db.execute("SELECT kaynak, gun, cagri, usd FROM kota WHERE gun=? AND kaynak=?",
                                            (g, kaynak)).fetchall()
            else:
                satirlar = self._db.execute("SELECT kaynak, gun, cagri, usd FROM kota WHERE gun=?", (g,)).fetchall()
        return [{"kaynak": r[0], "gun": r[1], "cagri": int(r[2]), "tahmini_usd": round(float(r[3]), 6)} for r in satirlar]

    def temizle(self, once_sn: float = 30 * 24 * 3600) -> int:
        with self._kilit:
            c = self._db.execute("DELETE FROM onbellek WHERE zaman < ?", (time.time() - once_sn,))
            self._db.commit()
            return c.rowcount or 0

    def kapat(self) -> None:
        with self._kilit:
            try:
                self._db.close()
            except Exception:
                pass


def _retry_after_sn(deger: str | None) -> float | None:
    if not deger:
        return None
    d = str(deger).strip()
    try:
        return max(0.0, float(d))
    except ValueError:
        pass
    try:
        dt = parsedate_to_datetime(d)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return max(0.0, (dt - datetime.now(timezone.utc)).total_seconds())
    except Exception:
        return None


def _kisa_govde(govde: bytes | None, n: int = 150) -> str:
    if not govde:
        return ""
    try:
        s = govde[:2000].decode("utf-8", "replace")
    except Exception:
        s = ""
    s = " ".join(s.replace("<", " <").split())
    return s[:n]


class HttpIstemci:
    """Test edilebilir HTTP istemcisi.

    transport: (url, method, headers, timeout) -> (durum, basliklar, govde, son_url)
    verilmezse urllib + certifi kullanılır.
    """

    def __init__(self, ayarlar: Ayarlar | None = None, onbellek: Onbellek | None = None,
                 transport: Callable[..., tuple] | None = None, uyku: Callable[[float], None] = time.sleep,
                 saat: Callable[[], float] = time.time, yedek_uyku: bool = True):
        self.ayarlar = ayarlar or Ayarlar()
        self.onbellek = onbellek
        self._transport = transport
        self._uyku = (lambda sn: None) if not yedek_uyku else uyku
        self._saat = saat
        self._kapilar = HostKapisi(2)
        self._kilit = threading.Lock()
        self._yerel = threading.local()  # istek gövdesi (POST/PUT) — özel transport 4 argümanla çağrılmaya devam eder
        self.istek_sayaci = 0

    @property
    def aktif_govde(self) -> bytes | None:
        """Bu iş parçacığında gönderilmekte olan istek gövdesi (özel transport/test için)."""
        return getattr(self._yerel, "govde", None)

    # ---- düşük seviye
    def _varsayilan_transport(self, url: str, method: str, headers: dict, timeout: float, max_bytes: int,
                              govde: bytes | None = None):
        istek = urllib.request.Request(url, data=govde if method.upper() not in ("GET", "HEAD") else None,
                                       method=method, headers=headers)
        try:
            with urllib.request.urlopen(istek, timeout=timeout, context=ssl_baglami()) as r:
                govde = r.read(max_bytes + 1)
                if len(govde) > max_bytes:
                    raise HttpHatasi("yanıt çok büyük (üst sınır aşıldı)", getattr(r, "status", None), url)
                bas = {k.lower(): v for k, v in r.headers.items()}
                return int(getattr(r, "status", 200) or 200), bas, govde, r.geturl()
        except urllib.error.HTTPError as e:
            try:
                govde = e.read(300_000) or b""
            except Exception:
                govde = b""
            bas = {k.lower(): v for k, v in (e.headers.items() if e.headers else [])}
            return int(e.code), bas, govde, url
        except urllib.error.URLError as e:
            neden = getattr(e, "reason", e)
            if isinstance(neden, (TimeoutError, socket.timeout)):
                raise HttpHatasi("zaman aşımı", None, url) from e
            raise HttpHatasi(f"bağlantı hatası: {neden}", None, url) from e
        except (TimeoutError, socket.timeout) as e:
            raise HttpHatasi("zaman aşımı", None, url) from e

    def _bir_istek(self, url: str, method: str, headers: dict, timeout: float, max_bytes: int):
        host = (urllib.parse.urlsplit(url).hostname or "").lower()
        kapi = self._kapilar.al(host)
        with kapi:
            if self._transport is not None:
                sonuc = self._transport(url, method, headers, timeout)
                if len(sonuc) == 3:
                    durum, bas, govde = sonuc
                    son_url = url
                else:
                    durum, bas, govde, son_url = sonuc
            else:
                durum, bas, govde, son_url = self._varsayilan_transport(url, method, headers, timeout, max_bytes,
                                                                       getattr(self._yerel, "govde", None))
        with self._kilit:
            self.istek_sayaci += 1
        bas = {str(k).lower(): str(v) for k, v in (bas or {}).items()}
        return int(durum), bas, bytes(govde or b""), son_url or url

    # ---- genel API
    def istek(self, url: str, *, method: str = "GET", headers: dict | None = None, timeout: float | None = None,
              max_bytes: int | None = None, deneme: int | None = None, kaynak: str | None = None,
              kota_usd: float = 0.0, cache_ttl: float = 0.0, cache: bool = True,
              govde: bytes | str | dict | list | None = None) -> HttpYanit:
        """HTTP isteği. govde: POST/PUT gövdesi (dict/list → JSON, str → UTF-8, bytes → olduğu gibi)."""
        url = str(url)
        if not url.lower().startswith(("http://", "https://")):
            raise HttpHatasi("geçersiz URL şeması (yalnız http/https)", None, url)
        ay = self.ayarlar
        zaman_asimi = float(timeout if timeout is not None else ay.zaman_asimi)
        ust_bayt = int(max_bytes if max_bytes is not None else 15 * 1024 * 1024)
        deneme = max(1, int(deneme if deneme is not None else 3))
        istek_basliklari = {"User-Agent": ay.user_agent(),
                            "Accept": "application/json, application/atom+xml, application/xml, text/xml, text/plain, */*"}
        for k, v in (headers or {}).items():
            if v is not None:
                istek_basliklari[str(k)] = str(v)
        govde_bayt: bytes | None = None
        if govde is not None:
            if isinstance(govde, (dict, list)):
                govde_bayt = json.dumps(govde, ensure_ascii=False).encode("utf-8")
                if not any(k.lower() == "content-type" for k in istek_basliklari):
                    istek_basliklari["Content-Type"] = "application/json"
            elif isinstance(govde, str):
                govde_bayt = govde.encode("utf-8")
            else:
                govde_bayt = bytes(govde)
            self._yerel.govde = govde_bayt
        else:
            self._yerel.govde = None

        onbellek_anahtari = None
        if method.upper() == "GET" and cache_ttl > 0 and cache and ay.onbellek and self.onbellek is not None:
            onbellek_anahtari = hashlib.sha256(
                (method.upper() + "|" + url + "|" + str(istek_basliklari.get("Accept", ""))).encode("utf-8")).hexdigest()
            kayit = self.onbellek.al(onbellek_anahtari, cache_ttl)
            if kayit:
                try:
                    return HttpYanit(int(kayit["durum"]), kayit.get("basliklar") or {},
                                     base64.b64decode(kayit["govde_b64"]), url, onbellekten=True)
                except Exception:
                    pass

        son_hata: HttpHatasi | None = None
        bekleme_varsayilan = 0.8
        for i in range(1, deneme + 1):
            try:
                durum, bas, govde, son_url = self._bir_istek(url, method.upper(), istek_basliklari, zaman_asimi, ust_bayt)
                if 200 <= durum < 300:
                    if kaynak and self.onbellek is not None:
                        self.onbellek.kota_ekle(kaynak, 1, kota_usd)
                    if onbellek_anahtari and self.onbellek is not None:
                        self.onbellek.koy(onbellek_anahtari, durum, bas, govde)
                    return HttpYanit(durum, bas, govde, son_url)
                hata = HttpHatasi(f"HTTP {durum}" + (": " + _kisa_govde(govde) if govde else ""), durum, url,
                                  _retry_after_sn(bas.get("retry-after")), govde)
                if durum not in RETRY_DURUMLAR or i >= deneme:
                    raise hata
                son_hata = hata
            except HttpHatasi as e:
                if e.durum is not None and e.durum not in RETRY_DURUMLAR:
                    raise
                if i >= deneme:
                    raise
                son_hata = e
            # bekleme: Retry-After (en çok 60 sn) veya 0.8*deneme + küçük jitter
            ra = getattr(son_hata, "retry_after", None) if son_hata else None
            if ra is not None:
                bekle = min(60.0, max(0.0, float(ra)))
            else:
                bekle = min(10.0, bekleme_varsayilan * i + (0.1 + 0.3 * ((i * 37) % 10) / 10.0))
            if bekle > 0:
                self._uyku(bekle)
        raise son_hata or HttpHatasi("istek başarısız", None, url)

    def json(self, url: str, **kw) -> Any:
        y = self.istek(url, **kw)
        return y.json()

    def metin(self, url: str, **kw) -> str:
        return self.istek(url, **kw).metin()

    def kota_ekle(self, kaynak: str, cagri: int = 1, usd: float = 0.0) -> dict:
        if self.onbellek is not None:
            return self.onbellek.kota_ekle(kaynak, cagri, usd)
        return {"gun": Onbellek.gun(), "cagri": cagri, "tahmini_usd": usd}

    def kota_oku(self, kaynak: str | None = None) -> list[dict]:
        if self.onbellek is None:
            return []
        return self.onbellek.kota_oku(kaynak)

    def kapat(self) -> None:
        if self.onbellek is not None:
            self.onbellek.kapat()

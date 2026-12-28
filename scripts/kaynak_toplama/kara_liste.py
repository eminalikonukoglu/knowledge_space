# -*- coding: utf-8 -*-
"""Kara liste — gölge/korsan kütüphane ve Tor alan adları.

Bu kaynaklar KOVAN kaynak toplama sistemine DAHİL EDİLMEZ. Herhangi bir URL
indirilmeden önce ve yönlendirmelerden sonra buradan geçirilir; yasaklıysa
hiçbir istek atılmaz (politika-disi-alan-adi).

Desenler sonek duyarlıdır: "libgen.*" deseni libgen.bz, www.libgen.bz ve
libgen.st gibi hostları yakalar. "*" joker karakterdir. Liste kod içinde
sabittir; isteğe bağlı olarak <kaynak_dir>/kara_liste.json içindeki
{"desenler": [...]} kayıtlarıyla genişletilebilir (daraltılamaz).
"""
from __future__ import annotations

import json
import re
from pathlib import Path

# Sabit desenler — PR incelemesinden geçer; kaldırılamaz, yalnız eklenebilir.
YASAK_DESENLER = (
    # Anna's Archive (kapandı; park/klon alan adları dahil)
    "annas-archive.*", "annas-archive.org", "annas-archive.se", "annas-archive.li",
    # WeLib
    "welib.*", "welib-public.org",
    # Library Genesis / LibGen aynaları
    "libgen.*", "libgen.is", "libgen.rs", "libgen.st", "libgen.li", "libgen.la",
    "libgen.bz", "libgen.gs", "libgen.gl", "libgen.vg", "libgen.pw", "libgen.click",
    "randombook.org", "libgenfrialc*.onion",
    # Z-Library / klonları
    "z-library.*", "z-lib.*", "zlibrary.*", "1lib.*", "b-ok.*", "singlelogin.*",
    "booksc.*", "bookfi.*",
    # Sci-Hub aynaları
    "sci-hub.*", "sci-hub.se", "sci-hub.st", "sci-hub.ru", "sci-hub.su", "sci-hub.ist",
    # Sci-Hub ekosistemi / niş korsan ağlar
    "sci-net.*", "sci-bot.*",
    # Tor ağ adresleri (hesap/indirme)
    "*.onion",
)

# İsteğe bağlı kullanıcı genişletmeleri buraya eklenebilir (örnek dosya docs/kaynak_toplama.md'de).
_KILIT = None
_ONBELLEK = {}


def _derle(desen: str):
    d = (desen or "").strip().lower().rstrip(".")
    if not d:
        return None
    return re.compile("^" + re.escape(d).replace(r"\*", ".*") + "$")


def desenler(ek_yol: Path | None = None) -> list[str]:
    out = list(YASAK_DESENLER)
    if ek_yol and Path(ek_yol).is_file():
        try:
            d = json.loads(Path(ek_yol).read_text(encoding="utf-8"))
            for x in d.get("desenler") or []:
                if isinstance(x, str) and x.strip() and x.strip().lower() not in [o.lower() for o in out]:
                    out.append(x.strip())
        except (OSError, ValueError):
            pass
    return out


def _regexler(ek_yol: Path | None = None):
    anahtar = (str(ek_yol) if ek_yol else "", Path(ek_yol).stat().st_mtime if ek_yol and Path(ek_yol).is_file() else 0)
    if ek_yol is None and None in _ONBELLEK:
        return _ONBELLEK[None]
    if ek_yol is not None and anahtar in _ONBELLEK:
        return _ONBELLEK[anahtar]
    regs = [(p, _derle(p)) for p in desenler(ek_yol)]
    regs = [(p, r) for p, r in regs if r is not None]
    if ek_yol is None:
        _ONBELLEK[None] = regs
    else:
        _ONBELLEK[anahtar] = regs
    return regs


def host_temizle(host: str) -> str:
    h = (host or "").strip().lower().rstrip(".")
    if "://" in h:
        try:
            from urllib.parse import urlsplit
            h = (urlsplit(h).hostname or "").lower()
        except Exception:
            pass
    if h.startswith("[") and "]" in h:  # IPv6
        return h[1:h.index("]")]
    return h.split(":")[0].rstrip(".")


def host_yasakli_mi(host: str, ek_yol: Path | None = None) -> tuple[bool, str | None]:
    """(yasak mi, eşleşen desen). Host ve tüm üst alan adları denenir."""
    h = host_temizle(host)
    if not h:
        return False, None
    parcalar = h.split(".")
    adaylar = [".".join(parcalar[i:]) for i in range(len(parcalar))]
    for desen, reg in _regexler(ek_yol):
        for a in adaylar:
            if reg.match(a):
                return True, desen
    return False, None


def url_parcala(url: str) -> tuple[str, str]:
    """(host, scheme) — geçersizse ('', '')."""
    try:
        from urllib.parse import urlsplit
        p = urlsplit(str(url or "").strip())
        return (p.hostname or "").lower(), (p.scheme or "").lower()
    except Exception:
        return "", ""


def url_yasakli_mi(url: str, ek_yol: Path | None = None) -> tuple[bool, str | None]:
    host, _ = url_parcala(url)
    return host_yasakli_mi(host, ek_yol)

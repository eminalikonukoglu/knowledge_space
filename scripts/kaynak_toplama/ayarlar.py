# -*- coding: utf-8 -*-
"""Ayar ve ortam çözümü, maskeleme yardımcıları.

Öncelik: açık parametre > ortam değişkeni > varsayılan.
Yollar kovan_paths üzerinden türetilir; makineye özel gömülü yol yoktur.
"""
from __future__ import annotations

import os
import re
import urllib.parse
from dataclasses import dataclass, field, replace
from pathlib import Path

_HASSAS_QS = frozenset({"api_key", "apikey", "key", "token", "secret", "password", "pass", "code", "auth"})
_DOTENV_DENENDI = False


def _dotenv_yukle() -> None:
    """Runtime .env dosyasını süreç ortamına ekler (mevcut ortam değişkenlerini ezmez).

    `kovan_paths.env_files()` sırasını izler (KOVAN_ENV_FILE → <runtime>/.env → eski ev .env).
    python-dotenv varsa onu kullanır; yoksa basit KEY=VALUE ayrıştırıcısı devreye girer.
    `KOVAN_KAYNAK_DOTENV=0` ile kapatılabilir. Testlerde .env'de anahtar olmadığından davranış değişmez.
    """
    global _DOTENV_DENENDI
    if _DOTENV_DENENDI:
        return
    _DOTENV_DENENDI = True
    if (os.environ.get("KOVAN_KAYNAK_DOTENV") or "").strip().lower() in ("0", "false", "hayir", "hayır", "no", "off"):
        return
    adaylar = []
    try:
        import kovan_paths as kp
        adaylar = list(kp.env_files())
    except Exception:
        p = Path(__file__).resolve().parents[2] / ".env"  # runtime/.env
        if p.is_file():
            adaylar = [p]
    for cand in adaylar:
        try:
            if not Path(cand).is_file():
                continue
        except OSError:
            continue
        try:
            from dotenv import load_dotenv
            load_dotenv(cand, override=False)
            break
        except Exception:
            pass
        try:
            for satir in Path(cand).read_text(encoding="utf-8", errors="ignore").splitlines():
                s = satir.strip()
                if not s or s.startswith("#") or "=" not in s:
                    continue
                k, _, d = s.partition("=")
                k = k.strip()
                if k.startswith("export "):
                    k = k[7:].strip()
                if not k or k in os.environ:
                    continue
                v = d.split(" #", 1)[0].strip().strip('"').strip("'")
                if v:
                    os.environ[k] = v
        except OSError:
            pass
        break


def _env(ad: str, varsayilan: str | None = None) -> str | None:
    _dotenv_yukle()
    v = (os.environ.get(ad) or "").strip()
    return v if v else varsayilan


def _bool_env(ad: str, varsayilan: bool) -> bool:
    v = _env(ad)
    if v is None:
        return varsayilan
    return v.lower() not in ("0", "false", "hayir", "hayır", "no", "kapali", "off")


def _float_env(ad: str, varsayilan: float) -> float:
    try:
        return float(_env(ad) or varsayilan)
    except ValueError:
        return varsayilan


def _int_env(ad: str, varsayilan: int) -> int:
    try:
        return int(float(_env(ad) or varsayilan))
    except ValueError:
        return varsayilan


def _veri_koku() -> Path:
    """spaces/ klasörünün gerçek üst dizini (bu makinede D:\\kovan)."""
    import kovan_paths as kp
    try:
        kok = kp.spaces_dir().resolve().parent
    except Exception:
        kok = Path(__file__).resolve().parents[3]
    return kok


def gelen_dir() -> Path:
    """Teslim kutusu: KOVAN_GELEN_DIR > <veri-kökü>/gelen."""
    v = _env("KOVAN_GELEN_DIR")
    return Path(v).expanduser() if v else _veri_koku() / "gelen"


def kaynak_dir() -> Path:
    """Kaynak toplama kökü: KOVAN_KAYNAK_DIR > <veri-kökü>/kaynak_toplama."""
    v = _env("KOVAN_KAYNAK_DIR")
    return Path(v).expanduser() if v else _veri_koku() / "kaynak_toplama"


@dataclass
class Ayarlar:
    gelen_dir: Path = field(default_factory=gelen_dir)
    kaynak_dir: Path = field(default_factory=kaynak_dir)
    eposta: str = ""
    openalex_key: str = ""
    s2_key: str = ""
    core_key: str = ""
    googlebooks_key: str = ""
    ncbi_key: str = ""
    openalex_gunluk_usd: float = 0.80
    isci: int = 4
    zaman_asimi: int = 25
    maks_pdf_mb: int = 500
    maks_diger_mb: int = 100
    onbellek: bool = True
    yerel_test_izin: bool = False
    usa: bool = True  # kullanıcı ajanı (UA) iletişim e-postası

    # --- türetilmiş
    def eposta_etkin(self) -> str:
        return (self.eposta or _env("ILETISIM_EPOSTASI") or _env("CROSSREF_MAILTO") or "").strip()

    def user_agent(self) -> str:
        ep = self.eposta_etkin()
        return "KOVAN-kaynak-toplama/1.0" + (f" (mailto:{ep})" if ep and self.usa else "")

    def onbellek_yolu(self) -> Path:
        return Path(self.kaynak_dir) / "onbellek.sqlite"

    def isler_dir(self) -> Path:
        return Path(self.kaynak_dir) / "isler"

    def max_bayt(self, bicim: str = "pdf") -> int:
        mb = self.maks_pdf_mb if bicim == "pdf" else self.maks_diger_mb
        return int(mb) * 1024 * 1024

    def ile(self, **kw) -> "Ayarlar":
        return replace(self, **kw)

    def genel_bakis(self) -> dict:
        """Rapor/log için güvenli ayar özeti (sırlar yalnız var/yok)."""
        return {
            "gelen_dir": str(self.gelen_dir),
            "kaynak_dir": str(self.kaynak_dir),
            "eposta": bool(self.eposta_etkin()),
            "openalex_key": bool(self.openalex_key),
            "s2_key": bool(self.s2_key),
            "core_key": bool(self.core_key),
            "googlebooks_key": bool(self.googlebooks_key),
            "ncbi_key": bool(self.ncbi_key),
            "openalex_gunluk_usd": self.openalex_gunluk_usd,
            "isci": self.isci,
            "zaman_asimi": self.zaman_asimi,
            "maks_pdf_mb": self.maks_pdf_mb,
            "maks_diger_mb": self.maks_diger_mb,
            "onbellek": self.onbellek,
        }


def ayarlari_yukle(**kw) -> Ayarlar:
    """Ortam değişkenlerinden Ayarlar üret; kw ile geçersiz kılınabilir."""
    a = Ayarlar(
        gelen_dir=gelen_dir(),
        kaynak_dir=kaynak_dir(),
        eposta=_env("ILETISIM_EPOSTASI") or _env("CROSSREF_MAILTO") or "",
        openalex_key=_env("OPENALEX_API_KEY") or "",
        s2_key=_env("S2_API_KEY") or _env("SEMANTIC_SCHOLAR_API_KEY") or "",
        core_key=_env("CORE_API_KEY") or "",
        googlebooks_key=_env("GOOGLE_BOOKS_API_KEY") or "",
        ncbi_key=_env("NCBI_API_KEY") or "",
        openalex_gunluk_usd=_float_env("KOVAN_KAYNAK_GUNLUK_BUTCE_USD", 0.80),
        isci=max(1, _int_env("KOVAN_KAYNAK_ISCI", 4)),
        zaman_asimi=max(5, _int_env("KOVAN_KAYNAK_ZAMAN_ASIMI", 25)),
        maks_pdf_mb=max(1, _int_env("KOVAN_KAYNAK_MAKS_PDF_MB", 500)),
        maks_diger_mb=max(1, _int_env("KOVAN_KAYNAK_MAKS_DIGER_MB", 100)),
        onbellek=_bool_env("KOVAN_KAYNAK_ONBELLEK", True),
        yerel_test_izin=_bool_env("KOVAN_KAYNAK_YEREL_TEST", False),
    )
    gecerli = {f.name for f in Ayarlar.__dataclass_fields__.values()}
    for k, v in kw.items():
        if k in gecerli and v is not None:
            setattr(a, k, v)
    a.gelen_dir = Path(a.gelen_dir)
    a.kaynak_dir = Path(a.kaynak_dir)
    return a


def maskele(url) -> str:
    """URL'deki hassas sorgu parametrelerini *** yapar."""
    s = str(url or "")
    try:
        p = urllib.parse.urlsplit(s)
        if not p.query:
            return s
        ciftler = urllib.parse.parse_qsl(p.query, keep_blank_values=True)
        if not ciftler:
            return s
        yeni = [(k, "***" if k.lower() in _HASSAS_QS else v) for k, v in ciftler]
        sorgu = urllib.parse.urlencode(yeni).replace("%2A%2A%2A", "***")
        return urllib.parse.urlunsplit((p.scheme, p.netloc, p.path, sorgu, p.fragment))
    except Exception:
        return s


_QS_RE = re.compile(r"(?i)([?&](?:api_key|apikey|key|token|secret|password|pass|code|auth)=)[^&\s\"'<>]+")
_BEARER_RE = re.compile(r"(?i)(bearer\s+)[A-Za-z0-9._~+/=-]{6,}")


def maskele_metin(metin) -> str:
    """Serbest metin/URL/log içindeki anahtar ve tokenları maskeler."""
    s = _QS_RE.sub(r"\1***", str(metin or ""))
    return _BEARER_RE.sub(r"\1***", s)

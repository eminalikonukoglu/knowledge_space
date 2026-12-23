# -*- coding: utf-8 -*-
"""KOVAN — eski Office ikili dosyalarini (OLE) Microsoft Office COM ile OOXML'e cevirir.

Amac: `.doc` -> `.docx`, `.xls` -> `.xlsx`, `.ppt` -> `.pptx` (ve ters yon: test/uretim icin
`.docx` -> `.doc`, `.xlsx` -> `.xls`, `.pptx` -> `.ppt`). Cevrilen gecici OOXML dosyasi
ofis_donustur / docx_donustur hatlarina verilir; boylece eski bicimler de formuller, sayi
bicimleri, slayt metinleri, gorseller vb. dahil modern hatla ayni ciktiyi uretir.

Tasarim:
  - Yalniz stdlib. Microsoft Office (WINWORD.EXE / EXCEL.EXE / POWERPNT.EXE) ve `powershell`
    kurulu Windows'ta calisir; `pywin32` GEREKMEZ: COM cagrisi `powershell -EncodedCommand`
    alt surecinde `New-Object -ComObject ...` ile yapilir.
  - Yollar/parametreler komut satirina GOMULMEZ; `KOVAN_COM_SRC`, `KOVAN_COM_DST`,
    `KOVAN_COM_FMT`, `KOVAN_COM_TUR` ortam degiskenleriyle gecilir (bosluk/quote guvenligi).
  - Guvenlik: makro calistirilmaz (`AutomationSecurity = 3`), belge salt okunur acilir,
    `DisplayAlerts` kapali, pencere gosterilmez.
  - Artakalan surec temizligi: cagri oncesi/sonrasi `tasklist` ile ilgili Office exe'sinin
    PID'leri karsilastirilir; YALNIZ cagri sirasinda yeni gorunen PID'ler `taskkill /F /T`
    ile oldurulur (kullanicinin onceden acik Office sureclerine dokunulmaz). Basari,
    basarisizlik ve zaman asiminda (`finally`) calisir.
  - Cikti dogrulamasi: hedef var, boyut > 0; hedef uzantisi zip tabanliysa ilk 4 bayt
    `PK\\x03\\x04`, eski ikili hedefse (`.doc/.xls/.ppt`) tam OLE imzasi (`D0CF11E0A1B11AE1`).

Ortam degiskenleri:
  KOVAN_MSOFFICE_COM           "0"/"false"/"off"/"hayir"/"no" -> kapali (varsayilan: acik)
  KOVAN_MSOFFICE_COM_TIMEOUT   saniye (varsayilan 120)

Genel API:
  komut_acik() -> bool
  donustur(src, hedef, tur=None, timeout=None) -> Path
  cevir_gecici(src, hedef_uzanti, tur=None, timeout=None) -> (Path, str)   # td: shutil.rmtree ile sil
  gecici_cevir(src, hedef_uzanti, tur=None, timeout=None) -> contextmanager (Path)
  MsOfficeHata(Exception)   (HATA_SINIFI)
"""
from __future__ import annotations

import base64
import contextlib
import csv
import io
import os
import re
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

# --------------------------------------------------------------------------- #
# Sabitler
# --------------------------------------------------------------------------- #
# MS Office SaveAs format kodlari (modern OOXML yonu)
TUR_BICIM = {"word": 16, "excel": 51, "powerpoint": 24}
# wdFormatDocumentDefault=16 (docx), xlOpenXMLWorkbook=51 (xlsx),
# ppSaveAsOpenXMLPresentation=24 (pptx)

# Eski ikili kaynak uzantisi -> COM uygulamasi
UZANTI_TUR = {".doc": "word", ".xls": "excel", ".ppt": "powerpoint"}

# Hedef uzantisi -> SaveAs format kodu (ters yon: test/uretim icin docx->doc, xlsx->xls, pptx->ppt)
FORMAT_EK = {
    "word": {".docx": 16, ".doc": 0, ".docm": 13, ".rtf": 6, ".txt": 2},
    "excel": {".xlsx": 51, ".xls": 56, ".xlsm": 52, ".csv": 6},
    "powerpoint": {".pptx": 24, ".ppt": 1, ".pps": 1},
}

# Modern kaynak uzantisi -> COM uygulamasi (ters yon icin tur cikarimi)
_EKF_TUR = {".docx": "word", ".docm": "word", ".xlsx": "excel", ".xlsm": "excel",
            ".pptx": "powerpoint"}

EXE_ADI = {"word": "WINWORD.EXE", "excel": "EXCEL.EXE", "powerpoint": "POWERPNT.EXE"}

_KAPALI_DEGERLER = ("0", "false", "off", "hayir", "hayır", "no")
_VARSAYILAN_TIMEOUT = 120.0

OLE_IMZA = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
ZIP_IMZA = b"PK\x03\x04"
# Eski ikili kaynakta beklenen CFB akis adi (UTF-16LE): sahte/bozuk OLE basligini Word'un
# duz metin gibi acip cop icerik uretmesini engeller (hizli on kontrol, Office baslatmaz).
_OLE_AKIS_ADLARI = {
    "word": ("WordDocument",),
    "excel": ("Workbook", "Book"),
    "powerpoint": ("PowerPoint Document",),
}
_OLE_AKIS_MAKS_BAYT = 128 * 1024 * 1024
# Cikti imza beklentisi: zip tabanli hedefler / eski ikili (OLE) hedefler
ZIP_HEDEFLER = (".docx", ".docm", ".xlsx", ".xlsm", ".pptx", ".ppsx")
OLE_HEDEFLER = (".doc", ".xls", ".ppt", ".pps")

_CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)

_ENV_KOMUT = "KOVAN_MSOFFICE_COM"
_ENV_TIMEOUT = "KOVAN_MSOFFICE_COM_TIMEOUT"

# PowerShell betigi (modul sabiti; parametreler env ile gelir). Cikti: tek satir "OK" ya da
# "HATA <mesaj>" + rc 1. finally: Quit + COM referanslarini birak + GC (PowerPoint bazen Quit
# sonrasi surec birakir; Python tarafi ayrica yeni PID'leri oldurur).
_PS_KOMUT = r"""
$ErrorActionPreference = 'Stop'
try { [Console]::OutputEncoding = [System.Text.Encoding]::UTF8 } catch {}
$Src = $env:KOVAN_COM_SRC
$Dst = $env:KOVAN_COM_DST
$Fmt = [int]$env:KOVAN_COM_FMT
$Tur = $env:KOVAN_COM_TUR
$app = $null
$belge = $null
try {
    switch ($Tur) {
        'word' {
            $app = New-Object -ComObject Word.Application
            $app.Visible = $false
            $app.DisplayAlerts = 0
            $app.AutomationSecurity = 3
            $belge = $app.Documents.Open($Src, $false, $true, $false)
            if ($null -eq $belge) { throw 'belge acilamadi' }
            $belge.SaveAs([ref]$Dst, [ref]$Fmt)
            $belge.Close($false)
            $belge = $null
        }
        'excel' {
            $app = New-Object -ComObject Excel.Application
            $app.Visible = $false
            $app.DisplayAlerts = $false
            $app.AutomationSecurity = 3
            $belge = $app.Workbooks.Open($Src, 0, $true)
            if ($null -eq $belge) { throw 'belge acilamadi' }
            $belge.SaveAs($Dst, $Fmt)
            $belge.Close($false)
            $belge = $null
        }
        'powerpoint' {
            $app = New-Object -ComObject PowerPoint.Application
            $belge = $app.Presentations.Open($Src, $true, $false, $false)
            if ($null -eq $belge) { throw 'belge acilamadi' }
            $belge.SaveAs($Dst, $Fmt)
            $belge.Close()
            $belge = $null
        }
        default { throw ('bilinmeyen tur: ' + $Tur) }
    }
    Write-Output 'OK'
} catch {
    Write-Output ('HATA ' + $_.Exception.Message)
    exit 1
} finally {
    if ($null -ne $belge) { try { $belge.Close() } catch {} }
    if ($null -ne $app) { try { $app.Quit() } catch {} }
    try { if ($null -ne $belge) { [void][System.Runtime.InteropServices.Marshal]::FinalReleaseComObject($belge) } } catch {}
    try { if ($null -ne $app) { [void][System.Runtime.InteropServices.Marshal]::FinalReleaseComObject($app) } } catch {}
    [GC]::Collect()
    [GC]::WaitForPendingFinalizers()
}
"""


class MsOfficeHata(Exception):
    """ms-office-com donusum hatasi (kapali, desteklenmeyen tur, COM hatasi, zaman asimi...)."""


# Geriye uyum / sozlesme adi
HATA_SINIFI = MsOfficeHata


# --------------------------------------------------------------------------- #
# Acik mi? / zaman asimi
# --------------------------------------------------------------------------- #
def komut_acik() -> bool:
    """KOVAN_MSOFFICE_COM kapali degilse, Windows'ta ve powershell varsa True."""
    deger = str(os.environ.get(_ENV_KOMUT, "1")).strip().lower()
    if deger in _KAPALI_DEGERLER:
        return False
    if os.name != "nt":
        return False
    return shutil.which("powershell") is not None


def _timeout_suresi(timeout=None) -> float:
    """timeout verilmediyse KOVAN_MSOFFICE_COM_TIMEOUT (varsayilan 120 sn)."""
    if timeout is not None:
        try:
            deger = float(timeout)
        except (TypeError, ValueError):
            deger = _VARSAYILAN_TIMEOUT
        return deger if deger > 0 else _VARSAYILAN_TIMEOUT
    ham = str(os.environ.get(_ENV_TIMEOUT, "") or "").strip()
    if not ham:
        return _VARSAYILAN_TIMEOUT
    try:
        deger = float(ham.replace(",", "."))
    except ValueError:
        return _VARSAYILAN_TIMEOUT
    return deger if deger > 0 else _VARSAYILAN_TIMEOUT


def _kisalt(metin: str, en_fazla: int = 300) -> str:
    """Tek satira indir + kirp (hata mesaji/log icin)."""
    s = re.sub(r"\s+", " ", str(metin or "")).strip()
    if len(s) <= en_fazla:
        return s
    return s[: en_fazla - 1].rstrip() + "…"


# --------------------------------------------------------------------------- #
# Office surec takibi (yalniz yeni PID'ler)
# --------------------------------------------------------------------------- #
def _pid_listesi(exe: str) -> set:
    """tasklist ile exe'nin calisan PID kumesi (hata/izin yoksa bos kume)."""
    try:
        cp = subprocess.run(["tasklist", "/FI", f"IMAGENAME eq {exe}", "/FO", "CSV", "/NH"],
                            capture_output=True, text=True, encoding="utf-8", errors="replace",
                            timeout=20, creationflags=_CREATE_NO_WINDOW)
    except Exception:
        return set()
    pids = set()
    for satir in csv.reader(io.StringIO(cp.stdout or "")):
        if len(satir) >= 2 and satir[0].strip().strip('"').lower() == exe.lower():
            try:
                pids.add(int(str(satir[1]).strip().strip('"')))
            except ValueError:
                continue
    return pids


def _pid_oldur(pid: int) -> None:
    try:
        subprocess.run(["taskkill", "/PID", str(pid), "/F", "/T"], capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=20,
                       creationflags=_CREATE_NO_WINDOW)
    except Exception:
        pass


def _yeni_pidleri_oldur(exe: str, onceki: set) -> list:
    """onceki kumede OLMAYAN (bu cagrida dogan) exe sureclerini oldurur; oldurulenlerin listesi."""
    time.sleep(0.2)  # normal Quit ile kapanan surece kill gondermemek icin kisa bekleme
    yeni = sorted(_pid_listesi(exe) - set(onceki or ()))
    for pid in yeni:
        _pid_oldur(pid)
    return yeni


# --------------------------------------------------------------------------- #
# Donusturme
# --------------------------------------------------------------------------- #
def _tur_bul(src: Path, hedef: Path, tur) -> str:
    """tur: verilmisse dogrulanir; yoksa kaynak/hedef uzantisindan cikarilir."""
    if tur is not None:
        t = str(tur).strip().lower()
        if t not in TUR_BICIM:
            raise MsOfficeHata(f"desteklenmeyen tür: {tur}")
        return t
    s = src.suffix.lower()
    if s in UZANTI_TUR:
        return UZANTI_TUR[s]
    if s in _EKF_TUR:
        return _EKF_TUR[s]
    h = hedef.suffix.lower()
    if h in UZANTI_TUR:
        return UZANTI_TUR[h]
    raise MsOfficeHata(f"desteklenmeyen tür: {s or '(uzantisiz)'}")


def _format_kodu(tur: str, hedef: Path) -> int:
    """Hedef uzantisi FORMAT_EK'te varsa onu, yoksa turun varsayilan (modern) kodunu dondur."""
    h = hedef.suffix.lower()
    return FORMAT_EK.get(tur, {}).get(h, TUR_BICIM[tur])


def _ole_akis_denetle(src: Path, tur: str) -> None:
    """Eski ikili kaynak (OLE imzali) beklenen CFB akisini tasiyor mu? (hizli on kontrol)

    - OLE imzasi yoksa dokunulmaz (orn. RTF/HTML icerikli .doc'u Word acabilir).
    - OLE imzali ama beklenen akis adi (UTF-16LE: WordDocument / Workbook|Book /
      PowerPoint Document) yoksa MsOfficeHata: Word rastgele baytlari duz metin gibi acip
      cop icerik uretebilir; bosuna Office sureci de baslatilmaz.
    - Cok buyuk dosyada (> 128 MB) denetim atlanir (Office'e birakilir).
    """
    adlar = _OLE_AKIS_ADLARI.get(tur) or ()
    if not adlar:
        return
    try:
        if src.stat().st_size > _OLE_AKIS_MAKS_BAYT:
            return
        veri = src.read_bytes()
    except OSError:
        return
    if veri[:8] != OLE_IMZA:
        return
    for ad in adlar:
        if ad.encode("utf-16-le") in veri:
            return
    raise MsOfficeHata(f"geçersiz eski Office dosyası: {tur} akışı yok ({src.name})")


def _cikti_gecerli(hedef: Path) -> None:
    """Hedef var, boyut > 0 ve beklenen imza (zip / OLE) mi? Degilse MsOfficeHata."""
    if not hedef.is_file():
        raise MsOfficeHata(f"çıktı geçersiz: hedef dosya oluşmadı ({hedef.name})")
    try:
        boyut = hedef.stat().st_size
    except OSError as e:
        raise MsOfficeHata(f"çıktı geçersiz: okunamadı ({hedef.name}): {e}") from e
    if boyut <= 0:
        raise MsOfficeHata(f"çıktı geçersiz: boş dosya ({hedef.name})")
    uid = hedef.suffix.lower()
    try:
        with open(hedef, "rb") as f:
            bas = f.read(8)
    except OSError as e:
        raise MsOfficeHata(f"çıktı geçersiz: okunamadı ({hedef.name}): {e}") from e
    if uid in ZIP_HEDEFLER:
        if bas[:4] != ZIP_IMZA:
            raise MsOfficeHata(f"çıktı geçersiz: zip imzası yok ({hedef.name}: {bas[:4]!r})")
    elif uid in OLE_HEDEFLER:
        if bas[:8] != OLE_IMZA:
            raise MsOfficeHata(f"çıktı geçersiz: OLE imzası yok ({hedef.name}: {bas[:8]!r})")


def donustur(src: Path, hedef: Path, tur: str | None = None, timeout: float | None = None) -> Path:
    """src (eski Office ikili ya da ters yon OOXML) -> hedef (OOXML ya da ters yon ikili).

    - tur verilmezse kaynak uzantisindan (UZANTI_TUR / modern OOXML), o da yoksa hedef
      uzantisindan cikarilir; bilinmeyen tur MsOfficeHata.
    - Format kodu hedef uzantisi FORMAT_EK'te ise ondan, degilse TUR_BICIM[tur]'dan gelir
      (orn. .doc -> .docx: 16; .docx -> .doc: 0).
    - PowerShell alt sureci env ile beslenir (KOVAN_COM_*); timeout asilirsa MsOfficeHata.
    - Cagri oncesi/sonrasi ilgili Office exe PID'leri karsilastirilir; yeni PID'ler oldurulur.
    - Basarida hedef dogrulanir (var, boyut > 0, imza) ve hedef dondurulur.
    """
    src, hedef = Path(src), Path(hedef)
    tur = _tur_bul(src, hedef, tur)
    if not komut_acik():
        raise MsOfficeHata("ms-office-com kapalı veya Windows değil")
    if not src.is_file():
        raise MsOfficeHata(f"kaynak dosya yok: {src}")
    if src.suffix.lower() in UZANTI_TUR and UZANTI_TUR[src.suffix.lower()] == tur:
        _ole_akis_denetle(src, tur)  # sahte OLE basligi: hizli MsOfficeHata (Office baslamaz)
    sure = _timeout_suresi(timeout)
    fmt = _format_kodu(tur, hedef)
    try:
        hedef.parent.mkdir(parents=True, exist_ok=True)
        src_yol = str(src.resolve())
        hedef_yol = str(hedef.resolve())
    except OSError as e:
        raise MsOfficeHata(f"yol hazırlanamadı: {e}") from e

    ps = shutil.which("powershell") or "powershell"
    b64 = base64.b64encode(_PS_KOMUT.encode("utf-16-le")).decode("ascii")
    komut = [ps, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
             "-EncodedCommand", b64]
    ortam = dict(os.environ)
    ortam.update({"KOVAN_COM_SRC": src_yol, "KOVAN_COM_DST": hedef_yol,
                  "KOVAN_COM_FMT": str(int(fmt)), "KOVAN_COM_TUR": tur})

    exe = EXE_ADI[tur]
    onceki = _pid_listesi(exe)
    try:
        try:
            cp = subprocess.run(komut, capture_output=True, text=True, encoding="utf-8",
                                errors="replace", timeout=sure, env=ortam,
                                creationflags=_CREATE_NO_WINDOW)
        except subprocess.TimeoutExpired as e:
            raise MsOfficeHata(f"zaman aşımı: {tur} dönüştürme {sure:g} sn içinde bitmedi "
                               f"({src.name})") from e
        except OSError as e:
            raise MsOfficeHata(f"powershell çalıştırılamadı ({tur}): {e}") from e
    finally:
        _yeni_pidleri_oldur(exe, onceki)

    stdout = cp.stdout or ""
    stderr = cp.stderr or ""
    ok_satir = any(satir.strip() == "OK" for satir in stdout.splitlines())
    if cp.returncode != 0 or not ok_satir:
        ayrinti = _kisalt(" ".join(x.strip() for x in (stdout, stderr) if x and x.strip()), 300)
        if not ayrinti:
            ayrinti = "(çıktı yok)"
        raise MsOfficeHata(f"office com dönüştürme başarısız ({tur}, rc={cp.returncode}): {ayrinti}")
    _cikti_gecerli(hedef)
    return hedef


def cevir_gecici(src, hedef_uzanti, tur=None, timeout=None):
    """src'yi tempfile.mkdtemp(prefix="kovan_com_") icine <src.stem><hedef_uzanti> olarak cevirir.

    Doner: (hedef_yol: Path, gecici_dizin: str). Cagiran `shutil.rmtree(td, ignore_errors=True)`
    ile temizler. Hata olursa gecici dizin silinir ve istisna (MsOfficeHata) yukselir.
    """
    src = Path(src)
    u = str(hedef_uzanti or "").strip().lower()
    if not u:
        raise MsOfficeHata("desteklenmeyen tür: hedef uzantısı boş")
    if not u.startswith("."):
        u = "." + u
    td = tempfile.mkdtemp(prefix="kovan_com_")
    try:
        hedef = Path(td) / f"{src.stem}{u}"
        donustur(src, hedef, tur=tur, timeout=timeout)
    except Exception:
        shutil.rmtree(td, ignore_errors=True)
        raise
    return hedef, td


@contextlib.contextmanager
def gecici_cevir(src, hedef_uzanti, tur=None, timeout=None):
    """cevir_gecici'nin contextmanager hali: `with gecici_cevir(src, ".docx", "word") as p:`"""
    hedef, td = cevir_gecici(src, hedef_uzanti, tur=tur, timeout=timeout)
    try:
        yield hedef
    finally:
        shutil.rmtree(td, ignore_errors=True)


__all__ = ["TUR_BICIM", "UZANTI_TUR", "FORMAT_EK", "MsOfficeHata", "HATA_SINIFI",
           "komut_acik", "donustur", "cevir_gecici", "gecici_cevir"]

# -*- coding: utf-8 -*-
"""Otonom işleyici — petek kuyruğunu (inbox) otomatik işler ve korpusu yeniler.

Ne yapar?
  1. <space>/inbox içinde bekleyen dosya/klasör varsa ve öğütücü çalışmıyorsa
     `kovan_grind.py --space <space> --inbox <space>/inbox --once` çalıştırır
     (yeni gelenler işlenir: intake → verify → convert → vector → graph → cards → pack).
  2. Ardından `space_pack.py <space>` ile uzay paketini tazeler.
  3. Ardından `korpus_paketi.py --space <space>` ile indirilebilir ajan korpusunu
     (zip) yeniden üretir (kapsam "oto" → kimlikler.json varsa yalnız acik eserler).
  4. Boşta bekler; yeni öğe gelince aynı turu tekrarlar. Hata olursa çökmez:
     üstel geri çekilme ile yeniden dener, durumu/olayları kaydeder.

Panel entegrasyonu: PanelSunucu bu sınıfı arka plan thread'i olarak başlatır;
durum `durum()` veya `<space>/outputs/logs/otonom_isleyici.json` üzerinden okunur.
Tek başına: `python scripts/otonom_isleyici.py --space <petek> [--poll 5]`.

Ortam: `KOVAN_OTONOM_GRIND_TIMEOUT` / `KOVAN_OTONOM_PACK_TIMEOUT` / `KOVAN_OTONOM_KORPUS_TIMEOUT`
aşama zaman aşımlarını (sn) değiştirir (varsayılan 10800 / 900 / 1800); ör. çok görselli büyük
PDF'lerin dönüştürme + graf turu 3 saati aşabiliyorsa `KOVAN_OTONOM_GRIND_TIMEOUT=21600`.

Yalnız stdlib; ağ çağrısı yapmaz. Çalıştırılan komutlar kendi alt süreçlerinde koşar.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

SURUM = "1.1"
VARSAYILAN_POLL = 5.0
TUR_BASINA = 150        # bir turda işlenen en az eser: binlerce eserlik kuyrukta da eserler tur tur aranabilir olsun
TUR_EN_COK = 4000       # bir tur KOMUT_ZAMAN_ASIMI'na sığsın
TUR_PAYI = 4            # her tur bütün korpusu da gözden geçirir; tur, hazır eserlerin dörtte birinden küçük olmaz
KORPUS_ARASI = 12 * 3600  # sırada eser varken indirilebilir paket en sık bu arayla (sn) yenilenir
KOMUT_ZAMAN_ASIMI = {"grind": 24 * 3600, "pack": 3 * 3600, "korpus": 3 * 3600}
# Öğütücünün bir turda tamamlaması beklenen aşamalar (grind_status.json'daki "status" hariç)
ASAMA_SIRASI = ("intake", "verify", "convert", "vector", "graph", "norm", "cards", "pack")


def _zaman_asimi(ad: str) -> float:
    """Aşama zaman aşımı (sn): KOVAN_OTONOM_<AD>_TIMEOUT ortam değişkeni > KOMUT_ZAMAN_ASIMI.

    Uzun süren (ör. çok sayıda görselli PDF) turlarda grind süresi ortamdan uzatılabilir:
    KOVAN_OTONOM_GRIND_TIMEOUT=21600 gibi. Geçersiz/<=0 değer yok sayılır.
    """
    ham = (os.environ.get(f"KOVAN_OTONOM_{ad.upper()}_TIMEOUT") or "").strip()
    if ham:
        try:
            sn = float(ham)
            if sn > 0:
                return sn
        except ValueError:
            pass
    return float(KOMUT_ZAMAN_ASIMI[ad])


# --------------------------------------------------------------------------- yardımcılar

def _simdi() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _json_oku(yol: Path, varsayilan=None):
    try:
        return json.loads(Path(yol).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return varsayilan


def _json_yaz_atomik(yol: Path, veri) -> None:
    yol = Path(yol)
    yol.parent.mkdir(parents=True, exist_ok=True)
    gec = yol.with_name(yol.name + f".{os.getpid()}.tmp")
    gec.write_text(json.dumps(veri, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    for i in range(6):
        try:
            os.replace(gec, yol)
            return
        except PermissionError:
            time.sleep(0.05 * (i + 1))
    try:
        os.replace(gec, yol)
    except OSError:
        try:
            gec.unlink()
        except OSError:
            pass


def pid_alive(pid) -> bool:
    """Windows + Linux uyumlu pid canlı mı? (Windows'ta OpenProcess + STILL_ACTIVE)."""
    try:
        pid = int(pid)
    except (TypeError, ValueError):
        return False
    if pid <= 0:
        return False
    if os.name == "nt":
        try:
            import ctypes
            from ctypes import wintypes
            k32 = ctypes.windll.kernel32
            k32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
            k32.OpenProcess.restype = wintypes.HANDLE
            h = k32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
            if not h:
                return False
            try:
                kod = wintypes.DWORD()
                if not k32.GetExitCodeProcess(h, ctypes.byref(kod)):
                    return False
                return kod.value == 259  # STILL_ACTIVE
            finally:
                k32.CloseHandle(h)
        except Exception:
            return False
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False


def bekleyen_adlar(inbox: Path) -> set:
    """inbox'ta işlenmeyi bekleyen öğelerin adları ('_' veya '.' ile başlayanlar sayılmaz)."""
    inbox = Path(inbox)
    if not inbox.is_dir():
        return set()
    try:
        return {p.name for p in inbox.iterdir() if not p.name.startswith(("_", ".")) and (p.is_dir() or p.is_file())}
    except OSError:
        return set()


def bekleyen_say(inbox: Path) -> int:
    """Panelin _kuyruk sayımıyla aynı: '_' veya '.' ile başlamayan öğeler."""
    return len(bekleyen_adlar(inbox))


def grinder_calisiyor(space: Path) -> bool:
    """grind.lock / grind_status.json üzerinden öğütücü canlı mı?"""
    logs = Path(space) / "outputs" / "logs"
    kilit = logs / "grind.lock"
    pid = None
    if kilit.is_file():
        try:
            t = kilit.read_text(encoding="utf-8", errors="ignore").strip()
            try:
                j = json.loads(t)
                pid = j.get("pid") if isinstance(j, dict) else None
            except ValueError:
                import re
                m = re.search(r"\d+", t)
                pid = int(m.group()) if m else None
            if pid and pid_alive(pid):
                return True
        except OSError:
            pass
    st = _json_oku(logs / "grind_status.json", {}) or {}
    if isinstance(st, dict) and st.get("pid") and st.get("current_stage") and pid_alive(st.get("pid")):
        return True
    return False


def eksik_asamalar(space: Path) -> list[str]:
    """grind_status.json'daki son turda `ok` olmayan (eksik ya da başarısız) aşamalar — kanonik sırada.

    Dosya yoksa ya da hiç aşama kaydı yoksa [] (henüz koşu yok / bilinmiyor). `yarim_kalmis_mi`'nin
    kullandığı listeyle aynı kural: ASAMA_SIRASI'ndaki her aşama için stages[a].ok doğru olmalı.
    Örnek: {"intake": {"ok": true}, "verify": {"ok": true}} → ["convert", "vector", "graph", "norm", "cards", "pack"];
    "graph": {"ok": false} → ["graph"]; 8'i de ok → [].
    """
    space = Path(space)
    st = _json_oku(space / "outputs" / "logs" / "grind_status.json", {})
    if not isinstance(st, dict):
        return []
    asamalar = st.get("stages") if isinstance(st.get("stages"), dict) else {}
    if not asamalar:
        return []
    return [a for a in ASAMA_SIRASI if not (isinstance(asamalar.get(a), dict) and asamalar[a].get("ok"))]


def _grind_stages_oku(space: Path) -> dict:
    st = _json_oku(Path(space) / "outputs" / "logs" / "grind_status.json", {})
    if not isinstance(st, dict) or not isinstance(st.get("stages"), dict):
        return {}
    return dict(st["stages"])


def _grind_stages_birlestir(space: Path, onceki: dict) -> None:
    """`--stages` ile kısmi koşan grind'ın durum dosyasına önceki `ok` aşamaları geri koyar.

    kovan_grind.write_status `stages` alanına yalnız o turda koşan aşamaları yazar; kısmi kurtarma
    turundan (ör. yalnız convert..pack) sonra önceki ok aşamalar (intake, verify) dosyadan düşer ve
    yarim_kalmis_mi sonsuza dek True kalırdı. Yeni turda koşan aşamaların sonucu esastır; yalnız
    dosyada artık görünmeyen eski aşamalar korunur.
    """
    if not onceki:
        return
    yol = Path(space) / "outputs" / "logs" / "grind_status.json"
    st = _json_oku(yol, None)
    if not isinstance(st, dict) or not isinstance(st.get("stages"), dict):
        return
    yeni = dict(st["stages"])
    degisti = False
    for ad, kayit in onceki.items():
        if ad not in yeni and isinstance(kayit, dict):
            yeni[ad] = kayit
            degisti = True
    if degisti:
        st["stages"] = yeni
        try:
            _json_yaz_atomik(yol, st)
        except OSError:
            pass


def yarim_kalmis_mi(space: Path) -> bool:
    """Son öğütücü turu yarıda kalmış mı? (süreç ölü, zorunlu aşamalardan biri eksik/başarısız, son 24 saat)

    Örnek: süreç convert sırasında öldürüldü → intake/verify ok, convert..pack yok → True.
    Tamamlanmış sağlıklı turda 8 aşamanın hepsi ok olur → False. Eski (>24 sa) durumlar tetiklemez.
    """
    space = Path(space)
    st = _json_oku(space / "outputs" / "logs" / "grind_status.json", {})
    if not isinstance(st, dict):
        return False
    asamalar = st.get("stages") if isinstance(st.get("stages"), dict) else {}
    if not asamalar:
        return False
    if grinder_calisiyor(space):
        return False
    eksik = eksik_asamalar(space)
    if not eksik:
        return False
    try:
        upd = str(st.get("updated_at") or "").strip()
        if upd:
            t = datetime.fromisoformat(upd.replace("Z", "+00:00"))
            if t.tzinfo is None:
                t = t.astimezone()
            if (datetime.now().astimezone() - t).total_seconds() > 24 * 3600:
                return False
    except Exception:
        pass
    return True


def aktif_sorgu(space: Path) -> str | None:
    """Collecting'in aktif (yoksa en son arşiv) araştırma konusu — durum etiketi için."""
    kok = Path(space) / "outputs" / "collecting"
    d = _json_oku(kok / "arastirma.json", {})
    if isinstance(d, dict):
        a = d.get("aktif")
        if isinstance(a, dict) and a.get("konu"):
            return str(a["konu"])[:160]
        g = d.get("gunluk") if isinstance(d.get("gunluk"), list) else []
    gecmis = kok / "gecmis"
    if gecmis.is_dir():
        try:
            dosyalar = sorted(gecmis.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True)
        except OSError:
            dosyalar = []
        for p in dosyalar[:5]:
            x = _json_oku(p, {})
            if isinstance(x, dict) and isinstance(x.get("aktif"), dict) and x["aktif"].get("konu"):
                return str(x["aktif"]["konu"])[:160]
    return None


def tur_boyu(space) -> int:
    """Bu turda alınacak eser. Sabit 150'de turun değişmeyen yükü (dizin, kartlar, paket) korpusla birlikte büyürdü."""
    try:
        hazir = sum(1 for e in os.scandir(Path(space) / "cleaned") if e.is_dir())
    except OSError:
        hazir = 0
    return min(TUR_EN_COK, max(TUR_BASINA, hazir // TUR_PAYI))


def _son_korpus_zip(space: Path) -> dict | None:
    d = Path(space) / "outputs" / "korpus"
    if not d.is_dir():
        return None
    try:
        zips = sorted(d.glob("*korpus*.zip"), key=lambda p: p.stat().st_mtime, reverse=True)
    except OSError:
        return None
    if not zips:
        return None
    z = zips[0]
    try:
        st = z.stat()
        return {"ad": z.name, "boyut_mb": round(st.st_size / 1e6, 1),
                "zaman": datetime.fromtimestamp(st.st_mtime).astimezone().isoformat(timespec="seconds")}
    except OSError:
        return None


# --------------------------------------------------------------------------- sınıf

class OtonomIsleyici:
    """Petek kuyruğunu otomatik işleyen arka plan işleyicisi.

    space            : petek kökü
    poll             : boşta bekleme aralığı (sn)
    otomatik_korpus  : grind sonrası space_pack + korpus_paketi de çalışsın mı
    komut_calistir   : (komut: list[str], timeout: float) -> (rc: int, stdout: str, stderr: str)
                        (test enjeksiyonu; varsayılan subprocess.run sarmalayıcı)
    python           : alt süreçler için yorumlayıcı (varsayılan sys.executable)
    """

    def __init__(self, space, *, poll: float = VARSAYILAN_POLL, otomatik_korpus: bool = True,
                 komut_calistir=None, python: str | None = None, scripts_dir=None,
                 kilitle: bool = True, uyku=time.sleep, sira=None):
        self.space = Path(space)
        self.scripts_dir = Path(scripts_dir) if scripts_dir else Path(__file__).resolve().parent
        self.runtime = self.scripts_dir.parent
        self.logs = self.space / "outputs" / "logs"
        self.durum_yolu = self.logs / "otonom_isleyici.json"
        self.olay_yolu = self.logs / "otonom_isleyici.jsonl"
        self.kilit_yolu = self.logs / "otonom_isleyici.lock"
        self.poll = max(0.5, float(poll))
        self.otomatik_korpus = bool(otomatik_korpus)
        self._komut_calistir = komut_calistir
        self.python = python or sys.executable
        self.kilitle = bool(kilitle)
        self._uyku = uyku
        self._dur = threading.Event()
        self._sira = sira       # ortak kilit: birden çok korpusun işleyicisi ekran kartını sırayla kullanır
        self._is = None
        self._kilit = threading.RLock()
        self._kilit_benim = False
        self._ardisik_hata = 0
        self._bekleme_ani = None
        self._son_bekleyen = 0
        self._son_denenen_mtime = None
        self.v = {
            "surum": SURUM, "pid": os.getpid(), "aktif": False, "son_durum": "bekliyor",
            "asama": None, "bekleyen": bekleyen_say(self.space / "inbox"),
            "sorgu": aktif_sorgu(self.space), "guncelleme": _simdi(), "son_tur": None,
            "ardisik_hata": 0, "son_hata": None, "bekleme_sn": 0,
            "adimlar": {"grind": None, "pack": None, "korpus": None},
        }
        # Önceki süreçten kalan durum dosyasını devral (yeni süreç "bekliyor" ile başlayıp önceki
        # hata/kısmi durumunu unutmasın: ör. grind tamam, yalnız korpus hatası kalmışsa pack+korpus
        # yeniden denenir; geri çekilme sayacı korunur). "pasif" durumu devralınmaz.
        kayitli = _json_oku(self.durum_yolu, None)
        if isinstance(kayitli, dict) and kayitli.get("son_durum") not in (None, "", "pasif"):
            for k in ("son_durum", "asama", "ardisik_hata", "bekleme_sn", "son_hata", "son_tur", "sorgu", "adimlar"):
                if k in kayitli:
                    self.v[k] = kayitli[k]
            try:
                self._ardisik_hata = int(kayitli.get("ardisik_hata") or 0)
            except (TypeError, ValueError):
                self._ardisik_hata = 0
            self.v["aktif"] = False

    # ---- durum / kayıt
    def durum(self) -> dict:
        with self._kilit:
            d = json.loads(json.dumps(self.v, ensure_ascii=False))
        if self.kilitle and not self._kilit_benim:
            # Kilit başka bir canlı işleyicideyse onun durum dosyasını göster (pasif kopya onu ezmesin).
            kayitli = _json_oku(self.durum_yolu, None)
            if isinstance(kayitli, dict) and int(kayitli.get("pid") or 0) != os.getpid():
                birlesik = {**d, **kayitli}
                birlesik["baska_isleyici"] = True
                d = birlesik
        d["grinder_calisiyor"] = grinder_calisiyor(self.space)
        d["bekleyen"] = bekleyen_say(self.space / "inbox")
        d["kilidi_ben_tutuyorum"] = bool(self._kilit_benim) or not self.kilitle
        return d

    def _yaz(self) -> None:
        with self._kilit:
            self.v["guncelleme"] = _simdi()
            self.v["bekleyen"] = bekleyen_say(self.space / "inbox")
            self.v["sorgu"] = aktif_sorgu(self.space) or self.v.get("sorgu")
            self.v["grinder_calisiyor"] = grinder_calisiyor(self.space)
            # Pasif kopya (kilidi başkası tutuyor) durum dosyasını ezmez.
            if self.kilitle and not self._kilit_benim and self.v.get("son_durum") == "pasif":
                return
            try:
                if self.durum_yolu.parent.is_dir():
                    _json_yaz_atomik(self.durum_yolu, self.v)
            except OSError:
                pass

    def _olay(self, tur: str, **ek) -> None:
        kayit = {"zaman": _simdi(), "tur": tur, **ek}
        try:
            self.olay_yolu.parent.mkdir(parents=True, exist_ok=True)
            if self.olay_yolu.is_file() and self.olay_yolu.stat().st_size > 2 * 1024 * 1024:
                yedek = self.olay_yolu.with_suffix(".jsonl.1")
                try:
                    os.replace(self.olay_yolu, yedek)
                except OSError:
                    pass
            with open(self.olay_yolu, "a", encoding="utf-8") as f:
                f.write(json.dumps(kayit, ensure_ascii=False) + "\n")
        except OSError:
            pass

    def _guncelle(self, **alanlar) -> None:
        with self._kilit:
            self.v.update(alanlar)
            self._yaz()

    # ---- kilit (tek işleyici)
    def _kilit_al(self) -> bool:
        if not self.kilitle or self._kilit_benim:
            return True
        try:
            self.kilit_yolu.parent.mkdir(parents=True, exist_ok=True)
        except OSError:
            return True
        try:
            if self.kilit_yolu.is_file():
                d = _json_oku(self.kilit_yolu, {}) or {}
                pid = d.get("pid") if isinstance(d, dict) else None
                if pid and int(pid) != os.getpid() and pid_alive(pid):
                    return False
            _json_yaz_atomik(self.kilit_yolu, {"pid": os.getpid(), "zaman": _simdi()})
            self._kilit_benim = True
            return True
        except OSError:
            return True

    def _kilit_birak(self) -> None:
        if not self._kilit_benim:
            return
        try:
            d = _json_oku(self.kilit_yolu, {}) or {}
            if isinstance(d, dict) and int(d.get("pid") or 0) == os.getpid():
                self.kilit_yolu.unlink()
        except (OSError, ValueError):
            pass
        self._kilit_benim = False

    # ---- komut çalıştırma
    def _calistir(self, komut: list[str], timeout: float):
        if self._komut_calistir is not None:
            return self._komut_calistir(komut, timeout)
        ortam = dict(os.environ)
        ortam["PYTHONIOENCODING"] = "utf-8"
        try:
            cp = subprocess.run(komut, cwd=str(self.runtime), env=ortam, capture_output=True, text=True,
                                encoding="utf-8", errors="replace", timeout=timeout)
            return int(cp.returncode), cp.stdout or "", cp.stderr or ""
        except subprocess.TimeoutExpired as e:
            return 124, (e.stdout or "") if isinstance(e.stdout, str) else "", f"zaman aşımı ({timeout} sn)"
        except OSError as e:
            return 127, "", f"{type(e).__name__}: {e}"

    @staticmethod
    def _kisa(metin: str, n: int = 240) -> str:
        """Tek satır; uzunsa sonu kalır (hatanın asıl nedeni son satırdadır)."""
        s = " ".join(str(metin or "").split())
        return s if len(s) <= n else "…" + s[1 - n:]

    # ---- pack + korpus (ortak adımlar)
    def _pack_korpus(self, adimlar: dict) -> str | None:
        """space_pack + korpus_paketi (--eksikleri-atla) çalıştırır; adimlar['pack'|'korpus'] doldurur.

        Hata yoksa None, varsa 'pack: ...; korpus: ...' özeti döner.
        """
        self._guncelle(asama="pack")
        komut = [self.python, str(self.scripts_dir / "space_pack.py"), str(self.space)]
        rc, out, err = self._calistir(komut, _zaman_asimi("pack"))
        adimlar["pack"] = {"durum": "bitti" if rc == 0 else "hata", "rc": int(rc), "not": self._kisa(err or out)}
        son = _son_korpus_zip(self.space)
        if (adimlar["pack"]["durum"] == "bitti" and son and bekleyen_say(self.space / "inbox")
                and time.time() - datetime.fromisoformat(son["zaman"]).timestamp() < KORPUS_ARASI):
            adimlar["korpus"] = {"durum": "bitti", "rc": 0, "not": "sırada eser var; paket sonra yenilenecek", "zip": son}
            return None
        self._guncelle(asama="korpus")
        # --eksikleri-atla: henüz işlenmemiş (sıradaki) açık eserler korpusu engellemez.
        komut = [self.python, str(self.scripts_dir / "korpus_paketi.py"), "--space", str(self.space),
                 "--eksikleri-atla"]
        rc2, out2, err2 = self._calistir(komut, _zaman_asimi("korpus"))
        adimlar["korpus"] = {"durum": "bitti" if rc2 == 0 else "hata", "rc": int(rc2),
                             "not": self._kisa(err2 or out2), "zip": _son_korpus_zip(self.space)}
        if adimlar["pack"]["durum"] == "hata" or adimlar["korpus"]["durum"] == "hata":
            return "; ".join(f"{a}: {adimlar[a]['not']}" for a in ("pack", "korpus")
                             if adimlar[a]["durum"] == "hata")
        return None

    def _yeniden_pack_korpus(self) -> dict:
        """Grind'ı tekrarlamadan yalnız pack + korpus aşamalarını yeniden dener (korpus hatası sonrası)."""
        t0 = time.monotonic()
        onceki = (self.v.get("son_tur") or {}).get("adimlar") if isinstance(self.v.get("son_tur"), dict) else {}
        adimlar = {"grind": (onceki or {}).get("grind"), "pack": None, "korpus": None}
        self._guncelle(aktif=True, son_durum="suruyor", asama="pack", son_hata=None, bekleme_sn=0, baslangic=_simdi())
        self._olay("basladi", bekleyen=0, sorgu=self.v.get("sorgu"), sebep="yeniden-korpus")
        hata = self._pack_korpus(adimlar)
        if hata:
            self._hata_isle("korpus", hata)
            self._son_tur_yaz(t0, adimlar, "kismi")
            return {"tamam": False, "asama": "korpus", "adimlar": adimlar, "hata": hata}
        self._ardisik_hata = 0
        self._son_tur_yaz(t0, adimlar, "bitti")
        return {"tamam": True, "adimlar": adimlar, "sure_sn": round(time.monotonic() - t0, 1)}

    # ---- tek tur
    def tek_tur(self, zorla: bool = False, sebep: str | None = None) -> dict:
        """Bekleyen varsa (veya zorla=True ise: yarım kalmış turu sürdürmek için) grind+pack+korpus çalıştırır."""
        inbox = self.space / "inbox"
        bekleyen = bekleyen_say(inbox)
        with self._kilit:
            self.v["sorgu"] = aktif_sorgu(self.space) or self.v.get("sorgu")
        if bekleyen <= 0 and not zorla:
            self._guncelle(aktif=False, son_durum="bekliyor", asama=None, son_hata=None)
            return {"tamam": True, "atlandi": "bekleyen yok", "bekleyen": 0}
        if grinder_calisiyor(self.space):
            self._guncelle(aktif=False, son_durum="bekliyor", asama=None)
            return {"tamam": True, "atlandi": "öğütücü zaten çalışıyor", "bekleyen": bekleyen}
        onceden_kilitli = self._kilit_benim
        if not onceden_kilitli and not self._kilit_al():
            self._guncelle(aktif=False, son_durum="pasif", asama=None, son_hata="başka bir otonom işleyici çalışıyor")
            return {"tamam": False, "atlandi": "kilit başka süreçte", "bekleyen": bekleyen}

        t0 = time.monotonic()
        adimlar = {"grind": None, "pack": None, "korpus": None}
        try:
            self._guncelle(aktif=True, son_durum="suruyor", asama="grind", son_hata=None, bekleme_sn=0,
                           adimlar=adimlar, baslangic=_simdi())
            self._olay("basladi", bekleyen=bekleyen, sorgu=self.v.get("sorgu"), sebep=sebep or ("inbox" if bekleyen else "zorla"))
            # 1) grind (inbox'ta ilerleme oldukça en çok 2 ek tur). İndirme sürerken inbox'a yeni eser gelmesi hata
            #    değildir: yalnız turun başında duran öğelerin hiçbiri alınmadıysa işlenemeyen öğe var demektir.
            ilk_bekleyen = bekleyen
            grind_rc, kalan, ilerledi, tur = 0, 0, False, 0
            while tur < 3:
                tur += 1
                basta = bekleyen_adlar(inbox)
                self._guncelle(asama="grind")
                # --stage-timeout: KOVAN_OTONOM_GRIND_TIMEOUT içerideki aşama (özellikle convert) sınırını da
                # uzatsın; aksi halde dış süreç beklemesi artırılsa bile grind 10800 sn'de kesiliyordu.
                komut = [self.python, str(self.scripts_dir / "kovan_grind.py"), "--space", str(self.space),
                         "--inbox", str(inbox), "--once",
                         "--stage-timeout", str(int(_zaman_asimi("grind"))), "--intake-en-cok", str(tur_boyu(self.space))]
                # S-7: yarım kalmış turda yalnız eksik aşamalar koşar (eksik yoksa komut değişmez).
                # status: grind_status.json bu koşudan sonra da yazılsın (yoksa yarım tur algısı sürer).
                eksik = eksik_asamalar(self.space)
                onceki_asamalar = _grind_stages_oku(self.space) if eksik else {}
                if eksik:
                    komut += ["--stages", ",".join(eksik + ["status"])]
                rc, out, err = self._calistir(komut, _zaman_asimi("grind"))
                if eksik:
                    _grind_stages_birlestir(self.space, onceki_asamalar)
                grind_rc = int(rc)
                adimlar["grind"] = {"durum": "bitti" if rc == 0 else "hata", "rc": int(rc), "tur": tur,
                                    "not": self._kisa(err or out)}
                if rc != 0:
                    break
                simdi = bekleyen_adlar(inbox)
                alir = not eksik or "intake" in eksik   # yalnız eksik aşamaları koşan tur inbox'a bakmaz
                if alir and basta and basta <= simdi:   # hiçbiri alınmadı: döngüye girme
                    kalan = len(basta)
                    break
                ilerledi = ilerledi or not basta <= simdi
                if not simdi or not basta:
                    break
            if grind_rc != 0:
                self._hata_isle("grind", adimlar["grind"]["not"])
                self._son_tur_yaz(t0, adimlar, "hata")
                return {"tamam": False, "asama": "grind", "adimlar": adimlar, "hata": adimlar["grind"]["not"]}
            if kalan > 0:
                not_ = f"inbox'ta {kalan} öğe işlenmeden kaldı"
                adimlar["grind"]["durum"] = "hata"
                adimlar["grind"]["not"] = self._kisa(not_)

            # 2) pack + korpus: tur ilerlediyse kısmi kalsa bile üretilir (Paylaş/Korpus turun
            #    işlediklerini görsün); hiç ilerlemeyen turda (inbox'ta aynı öğeler duruyor) çalışmaz.
            #    --eksikleri-atla: henüz işlenmemiş (sıradaki) açık eserler korpusu engellemez.
            if self.otomatik_korpus and (kalan == 0 or ilk_bekleyen == 0 or ilerledi):
                hata = self._pack_korpus(adimlar)
                if hata:
                    self._hata_isle("korpus", hata)
                    self._son_tur_yaz(t0, adimlar, "kismi")
                    return {"tamam": False, "asama": "korpus", "adimlar": adimlar, "hata": hata}
            if kalan > 0:
                self._hata_isle("grind", not_)
                self._son_tur_yaz(t0, adimlar, "kismi")
                return {"tamam": False, "asama": "grind", "adimlar": adimlar, "hata": not_}
            self._ardisik_hata = 0
            self._son_tur_yaz(t0, adimlar, "bitti")
            return {"tamam": True, "adimlar": adimlar, "sure_sn": round(time.monotonic() - t0, 1)}
        finally:
            if not onceden_kilitli:
                self._kilit_birak()

    def _hata_isle(self, asama: str, hata: str) -> None:
        self._ardisik_hata += 1
        self._bekleme_ani = None
        bekleme = min(600, 30 * (2 ** min(4, self._ardisik_hata - 1)))
        self._guncelle(aktif=False, son_durum="hata", asama=asama, son_hata=self._kisa(hata), ardisik_hata=self._ardisik_hata,
                       bekleme_sn=bekleme, uyari=f"{asama} hatası; {bekleme} sn sonra yeniden denenecek")
        self._olay("hata", asama=asama, hata=self._kisa(hata), ardisik=self._ardisik_hata, bekleme_sn=bekleme)

    def _son_tur_yaz(self, t0: float, adimlar: dict, durum: str) -> None:
        son = {"zaman": _simdi(), "sure_sn": round(time.monotonic() - t0, 1), "durum": durum,
               "sorgu": self.v.get("sorgu"), "adimlar": adimlar}
        if durum == "bitti":
            self._guncelle(aktif=False, son_durum="bitti", asama=None, son_hata=None, ardisik_hata=0, bekleme_sn=0,
                           son_tur=son, adimlar=adimlar)
            self._olay("bitti", sure_sn=son["sure_sn"], sorgu=self.v.get("sorgu"))
        else:
            self._guncelle(aktif=False, son_durum=durum, son_tur=son, adimlar=adimlar)

    def _sirayla(self, fn) -> dict:
        """fn'i ortak kilitle çalıştırır; beklerken durdurulursa çalıştırmaz."""
        if self._sira is None:
            return fn()
        while not self._sira.acquire(timeout=0.5):
            if self._dur.is_set():
                return {"tamam": False, "atlandi": "durduruldu"}
        try:
            return {"tamam": False, "atlandi": "durduruldu"} if self._dur.is_set() else fn()
        finally:
            self._sira.release()

    # ---- döngü
    def _geri_cekiliyor(self) -> bool:
        """Hata sonrası bekleme sürüyor mu? Kalandan gerçekten geçen süre düşülür: dosya yazımı yavaşsa döngü uzar, bekleme uzamaz."""
        kalan = float(self.v.get("bekleme_sn") or 0)
        if not self._ardisik_hata or kalan <= 0:
            self._bekleme_ani = None
            return False
        simdi = time.monotonic()
        gecen = self.poll if self._bekleme_ani is None else simdi - self._bekleme_ani
        self._bekleme_ani = simdi
        self._guncelle(bekleme_sn=round(max(0, kalan - gecen), 1))
        return True

    def _dongu(self) -> None:
        self._olay("dongu_basladi", poll=self.poll)
        while not self._dur.is_set():
            bekle = self.poll
            try:
                if not self._kilit_benim and not self._kilit_al():
                    if self.v.get("son_durum") != "pasif":
                        self._guncelle(aktif=False, son_durum="pasif", asama=None, son_hata="başka bir otonom işleyici çalışıyor")
                    self._dur.wait(self.poll)
                    continue
                if self.v.get("son_durum") == "pasif":
                    self._guncelle(son_durum="bekliyor", son_hata=None)
                inbox = self.space / "inbox"
                n = bekleyen_say(inbox)
                if n > 0 and not grinder_calisiyor(self.space):
                    self._guncelle(bekleyen=n)
                    if not self._geri_cekiliyor():
                        r = self._sirayla(self.tek_tur)
                        if r.get("tamam") and not r.get("atlandi"):
                            bekle = min(self.poll, 1.0)
                elif n <= 0 and not grinder_calisiyor(self.space) and yarim_kalmis_mi(self.space):
                    # Süreç yarıda kalmış (ör. convert sırasında öldü ya da zaman aşımına uğradı): inbox boş
                    # olsa da kalan aşamaları otomatik sürdür. Önceki deneme hata verdiyse geri çekilme
                    # süresi (bekleme_sn) dolunca yeniden denenir; hata sonrası sonsuza dek takılı kalmaz.
                    if not self._geri_cekiliyor():
                        self._guncelle(bekleyen=0)
                        self._sirayla(lambda: self.tek_tur(zorla=True, sebep="yarim"))
                elif (n <= 0 and not grinder_calisiyor(self.space) and not yarim_kalmis_mi(self.space)
                      and self.v.get("son_durum") in ("kismi", "hata")
                      and self.v.get("asama") in ("pack", "korpus") and self.otomatik_korpus):
                    # Grind tamam (grind_status temiz); yalnız pack/korpus hatası kaldı (ör. korpus doğrulaması).
                    # Geri çekilme süresi dolunca grind tekrarlanmadan pack + korpus yeniden denenir.
                    if not self._geri_cekiliyor():
                        self._sirayla(self._yeniden_pack_korpus)
                elif self.v.get("son_durum") in ("suruyor",):
                    self._guncelle(aktif=False, son_durum="bekliyor", asama=None)
            except Exception as e:  # döngü asla çökmesin
                self._olay("dongu_hatasi", hata=f"{type(e).__name__}: {e}")
                bekle = max(self.poll, 30.0)
            self._dur.wait(bekle)
        self._kilit_birak()
        self._olay("dongu_bitti")

    def basla(self) -> bool:
        """Arka plan thread'ini başlat (idempotent)."""
        with self._kilit:
            if self._is is not None and self._is.is_alive():
                return True
            self._kilit_al()  # denenir; başka canlı işleyici varsa döngü pasif başlar ve sonra devralır
            self._dur.clear()
            self._is = threading.Thread(target=self._dongu, name="kovan-otonom-isleyici", daemon=True)
            self._is.start()
            return True

    def durdur(self, zaman_asimi: float = 5.0) -> None:
        self._dur.set()
        if self._is is not None and self._is.is_alive():
            self._is.join(timeout=zaman_asimi)
        self._kilit_birak()

    def bekle(self, sn: float = 10.0) -> None:
        if self._is is not None:
            self._is.join(timeout=sn)


# --------------------------------------------------------------------------- CLI

def _cli(argv=None) -> int:
    ap = argparse.ArgumentParser(description="KOVAN otonom işleyici — inbox → grind → pack → korpus")
    ap.add_argument("--space", required=True, help="petek kökü (ör. D:\\kovan\\spaces\\aero-control)")
    ap.add_argument("--poll", type=float, default=VARSAYILAN_POLL, help="boşta bekleme (sn; varsayılan 5)")
    ap.add_argument("--tek-tur", action="store_true", help="tek tur çalıştır ve çık")
    ap.add_argument("--durum", action="store_true", help="durum JSON'unu yazdır ve çık")
    ap.add_argument("--korpus-yok", action="store_true", help="pack + korpus aşamalarını atla (yalnız grind)")
    ap.add_argument("--json", action="store_true", help="JSON çıktı")
    a = ap.parse_args(argv)
    space = Path(a.space).expanduser()
    if not (space / "inbox").is_dir() and not a.durum:
        print(f"HATA: inbox bulunamadı: {space / 'inbox'}", file=sys.stderr)
        return 2
    if a.durum:
        o = OtonomIsleyici(space, poll=a.poll, otomatik_korpus=not a.korpus_yok, kilitle=False)
        d = o.durum()
        kayitli = _json_oku(space / "outputs" / "logs" / "otonom_isleyici.json")
        if isinstance(kayitli, dict):  # kayıtlı gerçek durum (aktif işleyicinin yazdığı) esastır
            d = {**d, **kayitli}
            d["bekleyen"] = bekleyen_say(space / "inbox")
            d["grinder_calisiyor"] = grinder_calisiyor(space)
        print(json.dumps(d, ensure_ascii=False, indent=1))
        return 0
    o = OtonomIsleyici(space, poll=a.poll, otomatik_korpus=not a.korpus_yok)
    if a.tek_tur:
        r = o.tek_tur()
        print(json.dumps(r, ensure_ascii=False, indent=1) if a.json else
              ("Tur: " + ("atlandı: " + r["atlandi"] if r.get("atlandi") else
                          ("tamam" if r.get("tamam") else "HATA: " + str(r.get("hata"))))))
        return 0 if (r.get("tamam") or r.get("atlandi")) else 1
    print(f"Otonom işleyici: {space} (poll={a.poll} sn) — Ctrl+C ile çık", flush=True)
    try:
        o.basla()
        while True:
            time.sleep(1.0)
    except KeyboardInterrupt:
        o.durdur()
        print("Durduruldu.", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(_cli())

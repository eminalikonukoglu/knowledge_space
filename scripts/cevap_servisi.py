"""KOVAN — cevap servisi: modelleri açık tutan alt süreç + yöneticisi (panel soru kutusu).

Komut satırında her soru modelleri yeniden yükler. Burada tek bir alt süreç ilk soruda açılır, modelleri
ve indeksi bellekte tutar, boşta kalınca (KOVAN_SERVIS_BOSTA_SN, varsayılan 900 sn) kapanıp RAM/VRAM'i
geri verir. Ağ portu AÇMAZ: panel ile stdin/stdout üzerinden satır başına bir JSON konuşur.

  yönetici: CevapServisi(space).sor("phugoid nedir?") -> sonuç sözlüğü (yalnız stdlib)
  işçi    : python cevap_servisi.py --isci   (panel başlatır; elle çalıştırmaya gerek yok)
"""
import json
import os
import queue
import subprocess
import sys
import threading
import time
from pathlib import Path

SORU_MAX_KAR = 2000
BOSTA_VARSAYILAN_SN = 900.0
ZAMAN_ASIMI_SN = 900.0
ALANLAR = ("motor", "etiket", "text", "sources", "sources_note", "best_rr", "ret", "uyari", "hata",
           "motor_uyari", "ret_s", "gen_s", "wall_s", "tur")


class ServisMesgul(RuntimeError):
    """Başka bir soru cevaplanıyor."""


class ServisHatasi(RuntimeError):
    """Alt süreç açılamadı, kapandı ya da zaman aşımına uğradı."""


def _bosta_env():
    try:
        x = float(os.environ.get("KOVAN_SERVIS_BOSTA_SN") or BOSTA_VARSAYILAN_SN)
        return x if x > 0 else BOSTA_VARSAYILAN_SN
    except ValueError:
        return BOSTA_VARSAYILAN_SN


class CevapServisi:
    def __init__(self, space, bosta_sn=None, zaman_asimi=ZAMAN_ASIMI_SN, komut=None):
        self.space = Path(space)
        self.bosta_sn = float(bosta_sn) if bosta_sn is not None else _bosta_env()
        self.zaman_asimi = float(zaman_asimi)
        self.komut = list(komut) if komut else [sys.executable, "-u", str(Path(__file__).resolve()), "--isci"]
        self._soru_kilidi = threading.Lock()  # aynı anda tek soru; ikincisi hemen reddedilir
        self._kilit = threading.Lock()        # alt süreç işlemleri; soru, süren kapanmayı bekler
        self._surec = None
        self._satirlar = None
        self._durum = "kapali"
        self._zamanlayici = None

    # ---- durum
    def durum(self):
        p = self._surec
        if p is not None and p.poll() is not None and not self._soru_kilidi.locked():
            return {"durum": "kapali", "pid": None, "bosta_sn": self.bosta_sn}
        return {"durum": self._durum, "pid": p.pid if p is not None else None, "bosta_sn": self.bosta_sn}

    # ---- alt süreç
    def _baslat(self):
        env = dict(os.environ)
        env.update({"KOVAN_SPACE": str(self.space), "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1"})
        log = None
        try:
            yol = self.space / "outputs" / "logs" / "cevap_servisi.log"
            yol.parent.mkdir(parents=True, exist_ok=True)
            log = open(yol, "w", encoding="utf-8")
        except OSError:
            pass
        try:
            self._surec = subprocess.Popen(
                self.komut, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                stderr=log if log is not None else subprocess.DEVNULL, env=env,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except OSError as e:
            raise ServisHatasi(f"cevap servisi başlatılamadı: {e}")
        finally:
            if log is not None:
                log.close()
        kuyruk = self._satirlar = queue.Queue()
        cikis = self._surec.stdout

        def _oku():
            for satir in iter(cikis.readline, b""):
                try:
                    d = json.loads(satir.decode("utf-8"))
                except ValueError:
                    continue
                if isinstance(d, dict):
                    kuyruk.put(d)
            kuyruk.put(None)                # süreç kapandı
            cikis.close()

        threading.Thread(target=_oku, daemon=True, name="kovan-servis-oku").start()

    def _kapat(self):
        p = self._surec
        if self._zamanlayici is not None:
            self._zamanlayici.cancel()
            self._zamanlayici = None
        try:
            if p is None:
                return
            try:
                p.stdin.close()             # EOF -> işçi kendiliğinden çıkar
            except OSError:
                pass
            try:
                p.wait(timeout=5)
            except subprocess.TimeoutExpired:
                p.kill()
                p.wait(timeout=10)
        finally:
            self._surec, self._durum = None, "kapali"

    def kapat(self):
        """Boştaysa alt süreci kapatır (RAM/VRAM boşalır). Meşgulse False döner."""
        if not self._kilit.acquire(blocking=False):
            return False
        try:
            self._kapat()
            return True
        finally:
            self._kilit.release()

    def _bosta_kur(self):
        def _bak():
            if not self._kilit.acquire(blocking=False):
                return                      # soru sürüyor; bitince yeniden kurulur
            try:
                # yeni soru geldiyse zamanlayıcı değişmiştir; süre karşılaştırması saat çözünürlüğüne takılır
                if self._zamanlayici is z:
                    self._kapat()
            finally:
                self._kilit.release()
        if self._zamanlayici is not None:
            self._zamanlayici.cancel()
        z = self._zamanlayici = threading.Timer(self.bosta_sn, _bak)
        z.daemon = True
        z.start()

    def _bekle(self, son_an):
        try:
            d = self._satirlar.get(timeout=max(0.01, son_an - time.monotonic()))
        except queue.Empty:
            raise ServisHatasi(f"zaman aşımı ({self.zaman_asimi:g} sn)")
        if d is None:
            raise ServisHatasi("cevap servisi beklenmedik biçimde kapandı (outputs/logs/cevap_servisi.log)")
        if d.get("olay") == "hata":
            raise ServisHatasi(str(d.get("hata") or "bilinmeyen hata"))
        return d

    def sor(self, soru):
        soru = str(soru or "").strip()
        if not soru:
            raise ValueError("soru boş")
        if len(soru) > SORU_MAX_KAR:
            raise ValueError(f"soru çok uzun (en fazla {SORU_MAX_KAR} karakter)")
        if not self._soru_kilidi.acquire(blocking=False):
            raise ServisMesgul("başka bir soru cevaplanıyor")
        self._kilit.acquire()
        try:
            son_an = time.monotonic() + self.zaman_asimi
            try:
                if self._surec is None or self._surec.poll() is not None:
                    self._kapat()
                    self._durum = "yukleniyor"
                    self._baslat()
                    while self._bekle(son_an).get("olay") != "hazir":
                        pass
                self._durum = "mesgul"
                try:
                    self._surec.stdin.write((json.dumps({"soru": soru}) + "\n").encode("utf-8"))
                    self._surec.stdin.flush()
                except OSError as e:
                    raise ServisHatasi(f"cevap servisine yazılamadı: {e}")
                while True:
                    d = self._bekle(son_an)
                    if d.get("olay") == "cevap":
                        break
            except BaseException:
                self._kapat()               # yarım kalan cevap sonraki soruya karışmasın
                raise
            self._durum = "hazir"
            self._bosta_kur()
            return d.get("sonuc") or {}
        finally:
            self._kilit.release()
            self._soru_kilidi.release()


# ------------------------------------------------------------------ işçi
def isci():
    cikis = os.fdopen(os.dup(sys.stdout.fileno()), "w", encoding="utf-8", newline="\n")
    sys.stdout = sys.stderr                 # kütüphane çıktıları protokole karışmasın

    def gonder(d):
        cikis.write(json.dumps(d, ensure_ascii=False) + "\n")
        cikis.flush()

    sys.path.insert(0, str(Path(__file__).resolve().parent))
    try:
        import kovan_paths as kp
        uygun, mesaj = kp.agir_is_denetimi("cevap servisi", bekle_sn=0)
        if not uygun:
            gonder({"olay": "hata", "hata": mesaj})
            return 3
        import ask_kovan as ak
        import hybrid_ask as ha
        ak.emb_model()
        ak.rerank_model()
        ak.indeks_yukle()
    except Exception as e:
        gonder({"olay": "hata", "hata": f"yüklenemedi: {type(e).__name__}: {e}"})
        return 1
    gonder({"olay": "hazir"})
    for satir in sys.stdin.buffer:
        try:
            r = ha.ask_hibrit(json.loads(satir.decode("utf-8"))["soru"])
            sonuc = {k: r.get(k) for k in ALANLAR}
        except Exception as e:
            sonuc = {"motor": "HATA", "text": "", "sources": [], "hata": f"{type(e).__name__}: {e}"}
        gonder({"olay": "cevap", "sonuc": json.loads(json.dumps(sonuc, default=str))})
    return 0


if __name__ == "__main__":
    if "--isci" in sys.argv[1:]:
        raise SystemExit(isci())
    print("Bu modülü panel başlatır: python scripts/kovan_panel.py")

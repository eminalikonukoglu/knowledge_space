# -*- coding: utf-8 -*-
"""KOVAN - kaynak indirici: onayli liste (kaynak_listesi.csv) -> gelen/<id>.pdf.

ESKI SURUMUN KOK NEDENI (H1): eski betik web aramasiyla PDF adayi buluyor, yalnizca
sayfa orani esigine (pdf/beklenen >= 0.55) bakiyor ve dosyayi aradigi kitabin adiyla
kaydediyordu. Baslik/yazar dogrulanmadigi icin 48 eserin 21'i baska kitap cikti.
Bu surum web aramasi YAPMAZ (arama motoru ya da harici dizin sorgusu yoktur);
girdi, plan tablolarindan uretilen onayli `kaynak_listesi.csv` dosyasidir.

Akis (her satir icin):
 1. Satir dogrulanir: id, kategori, http(s) url, beklenen_sayfa, oncelik, kosul, durum
    (sema: scripts/kaynak_veri.py).
 2. Hedef `gelen/<id>.pdf` varsa: SHA'si listedekiyle uyumluysa atlanir. Uyumlu degilse
    mevcut dosya dogrulanir; gecerliyse yeniden indirilmeden kabul edilir, bozuksa
    `gelen/_red/` altina tasinip yeniden indirilir.
 3. Indirme `<id>.part` dosyasina akisla yapilir. Mevcut `.part` varsa `Range: bytes=N-`
    gonderilir: sunucu 206 + dogru `Content-Range` dondururse kalan eklenir; 200 dondururse
    (veya Accept-Ranges yoksa) dosya bastan yazilir; 416 ise .part sifirlanip bastan inilir.
 4. Ayni host'a (siteye) en cok 2 eszamanli istek (host basina threading.Semaphore(2));
    farkli hostlar paralel isci thread'lerde (varsayilan 4 isci) indirilir.
 5. 403 -> zorlama ve tekrar deneme YOK: durum=elle, not "HTTP 403". 404/410 ve diger
    kalici 4xx -> durum=basarisiz. Zaman asimi / baglanti kopmasi / 5xx / 429 -> sinirli
    retry (1 + --tekrar; varsayilan 2 = 3 deneme; her deneme host kapisindan gecer).
 6. Inen dosya dogrulanir: ilk 5 bayt `%PDF-`, pypdf sayfa sayisi == beklenen_sayfa,
    ilk sayfalardan baslik/yazar kimligi (Ajan 1'in `scripts/kimlik.py` modulu varsa
    `kimlik.kimlik_karari`, yoksa kaynak_veri.basit_kimlik_karari). Reddedilen dosya
    `gelen/_red/<id>__<neden>.pdf` altina tasinir (SILME YOK), durum=basarisiz.
 7. Kopya eleme: kabul edilmis bir eserle SHA-256 ayni ya da metin parmak izi (ilk ~5
    sayfa + govdeden ornek sayfalar: %25/%50/%75/%90) kelime Jaccard'i >= 0.9 ise
    durum=kopya, dosya `gelen/_red/<id>__kopya-<diger>.pdf`. Govde ornekleri, ayni
    onsozu paylasan ayri ciltlerin (orn. ESA GNSS cilt 1 ve 2) yanlislikla kopya
    sayilmasini onler.
 8. `kaynak_listesi.csv` her satirdan sonra atomik guncellenir (durum, sha256, sayfa,
    dosya_adi, not); ozet ve istenirse --rapor <json> yazilir.

Guvenlik: TLS dogrulamasi `ssl.create_default_context(cafile=certifi.where())` ile yapilir;
dogrulamayi kapatan bir secenek yoktur (kodda sertifika denetimini devre disi birakan
cagri bulunmaz). Bu makinenin sistem kok listesi eski oldugundan certifi sarttir.
Yalniz `gelen` dizinine ve `gelen/_red` altina yazilir;
`spaces`/`raw` klasorlerine kopyalama YAPILMAZ (intake ayri is: Ajan 4).

Kullanim:
  python scripts/pdf_bul_ve_indir.py --kuru                  # plan; indirme/CSV/rapor YAZMAZ
  python scripts/pdf_bul_ve_indir.py --limit 3               # ilk 3 planli eser
  python scripts/pdf_bul_ve_indir.py --yalniz caughey,talay  # yalniz bu id'ler
  python scripts/pdf_bul_ve_indir.py --gelen-dir <dir> --rapor rapor.json
  python scripts/pdf_bul_ve_indir.py --kuyruk kaynak_listesi.csv --isci 4
"""
import argparse
import concurrent.futures as cf
import http.client
import json
import os
import re
import socket
import ssl
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import certifi  # noqa: E402
import kaynak_veri as kv  # noqa: E402
import kovan_paths as kp  # noqa: E402

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/126.0.0.0 Safari/537.36")
BASLIKLAR = {
    "User-Agent": UA,
    "Accept": "application/pdf,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9,tr;q=0.8",
    "Accept-Encoding": "identity",
}
HOST_PARALEL = 2            # ayni host'a eszamanli en fazla istek
ISCI_SAYISI = 4             # paralel hedef (farkli hostlar)
TEKRAR = 2                  # gecici hatalarda ek deneme (toplam 1 + TEKRAR)
ZAMAN_ASIMI = 45.0          # okuma zaman asimi (sn)
BEKLEME = 0.5               # denemeler arasi bekleme carpani (sn)
PARCALAR = 1 << 16          # akis parca boyu (64 KB)
MAKS_BAYT = 500 * 1024 * 1024   # tek dosya ust siniri (en buyuk planli eser ~288 MB)
KOPYA_ESIK = 0.9            # parmak izi (ilk ~5 sayfa + govde ornekleri) kelime Jaccard esigi
RED_KLASORU = "_red"
YENIDEN_DENENEBILIR_HTTP = (408, 425, 429, 500, 502, 503, 504)


# --------------------------------------------------------------------------- TLS / yollar

def ssl_baglami():
    """certifi kok sertifikalariyla TLS baglami. Dogrulama ASLA kapatilmaz."""
    return ssl.create_default_context(cafile=certifi.where())


def gelen_dizini(arg=None):
    """Teslim alani: --gelen-dir > KOVAN_GELEN_DIR > <veri-koku>/gelen.

    Veri koku: kovan_paths.spaces_dir()'in gercek yolu (runtime/spaces junction'i veri
    diskindeki spaces klasorunu gosterir) bir ust dizini. Betikte gomulu makine yolu yok.
    """
    if arg:
        return Path(arg).expanduser()
    ortam = os.environ.get("KOVAN_GELEN_DIR", "").strip()
    if ortam:
        return Path(ortam).expanduser()
    try:
        gercek = Path(os.path.realpath(str(kp.spaces_dir())))
        if gercek.name.lower() == "spaces":
            return gercek.parent / "gelen"
    except Exception:
        pass
    return kp.RUNTIME_ROOT / "gelen"


# --------------------------------------------------------------------------- eszamanlilik / kopya

class HostKapisi:
    """Host adi basina en fazla `sinir` eszamanli HTTP istegi (varsayilan 2)."""

    def __init__(self, sinir=HOST_PARALEL):
        self.sinir = int(sinir)
        self._kilit = threading.Lock()
        self._kapilar = {}

    def semafor(self, host):
        with self._kilit:
            sem = self._kapilar.get(host)
            if sem is None:
                sem = threading.Semaphore(self.sinir)
                self._kapilar[host] = sem
            return sem


class KopyaDenetimi:
    """Kabul edilmis eserlerin SHA-256 + parmak izi (ilk ~5 sayfa + govde ornekleri) kaydi.

    Kopya olan aday kaydedilmez; boylece ucuncu bir eser yalniz gercek kabul edilmis
    eserlerle kiyaslanir.
    """

    def __init__(self, esik=KOPYA_ESIK):
        self.esik = float(esik)
        self._kilit = threading.Lock()
        self._kayit = {}  # id -> {"sha", "kelimeler", "dosya"}

    def onceden_ekle(self, rid, sha, kelimeler=None, dosya=None):
        if not sha and kelimeler is None:
            return
        with self._kilit:
            self._kayit[rid] = {"sha": (sha or "").lower(), "kelimeler": kelimeler, "dosya": dosya}

    def _kelimeler(self, kayit):
        if kayit["kelimeler"] is None and kayit["dosya"] is not None:
            try:
                kayit["kelimeler"] = kv.pdf_bilgi(kayit["dosya"])["parmak_izi"]
            except Exception:
                kayit["kelimeler"] = frozenset()
        return kayit["kelimeler"] or frozenset()

    def _bul_kilitli(self, rid, sha, kelimeler):
        sha = (sha or "").lower()
        if sha:
            for diger, k in self._kayit.items():
                if diger != rid and k["sha"] == sha:
                    return (diger, "sha", 1.0)
        en_id, en_oran = None, 0.0
        for diger, k in self._kayit.items():
            if diger == rid:
                continue
            kume = self._kelimeler(k)
            if not kume or not kelimeler:
                continue
            oran = kv.jaccard(kelimeler, kume)
            if oran > en_oran:
                en_id, en_oran = diger, oran
        if en_id is not None and en_oran >= self.esik:
            return (en_id, "metin", en_oran)
        return None

    def bul_ve_ekle(self, rid, sha, kelimeler):
        """Kopyaysa (diger_id, 'sha'|'metin', oran) dondurur ve kaydetmez; degilse kaydeder."""
        with self._kilit:
            kopya = self._bul_kilitli(rid, sha, kelimeler)
            if kopya:
                return kopya
            self._kayit[rid] = {"sha": (sha or "").lower(), "kelimeler": kelimeler, "dosya": None}
            return None


# --------------------------------------------------------------------------- kimlik / dogrulama

def kimlik_karari(baslik, yazar, ilk3, ilk8, kimlik_fn=None):
    """(karar, kaynak) dondurur: dogrulandi | reddedildi | insan-baksin.

    Once Ajan 1'in `scripts/kimlik.py` modulu aranir (`kimlik.kimlik_karari`); varsa once
    ilk 3 sayfayla, karar kesinlesmezse ilk 8 sayfayla cagrilir. Modul yoksa (veya hata
    verirse) kaynak_veri.basit_kimlik_karari kullanilir. `kimlik_fn` test enjeksiyonu icindir.
    """
    if kimlik_fn is not None:
        return str(kimlik_fn(baslik, yazar, ilk3, ilk8)), "ozel"
    try:
        import kimlik as _kimlik  # Ajan 1 modulu (bu worktree'de olmayabilir)
    except Exception:
        _kimlik = None
    if _kimlik is not None and callable(getattr(_kimlik, "kimlik_karari", None)):
        try:
            karar = str(_kimlik.kimlik_karari(baslik, yazar, ilk3))
            if karar != "dogrulandi" and ilk8 and ilk8 != ilk3:
                karar2 = str(_kimlik.kimlik_karari(baslik, yazar, ilk8))
                if karar2:
                    karar = karar2
            return karar, "kimlik"
        except Exception:
            pass
    return kv.basit_kimlik_karari(baslik, yazar, ilk3, ilk8), "basit"


def _pdf_dogrula(row, yol, kimlik_fn=None):
    """Yerel dosyayi dogrular; karar: ok | pdf-degil | okunamaz | sayfa | kimlik."""
    if not kv.pdf_basligi_gecerli(yol):
        return {"karar": "pdf-degil", "not": "PDF değil (%PDF- başlığı yok)"}
    try:
        bilgi = kv.pdf_bilgi(yol)
    except Exception as e:
        return {"karar": "okunamaz", "not": "pypdf okuyamadı: %s" % _kisa(e)}
    try:
        sha = kv.dosya_sha256(yol)
    except OSError as e:
        return {"karar": "okunamaz", "not": "dosya okunamadı: %s" % _kisa(e)}
    sayfa = int(bilgi["sayfa"])
    beklenen = int(row["beklenen_sayfa"])
    if sayfa != beklenen:
        return {"karar": "sayfa", "sayfa": sayfa, "sha": sha, "kelimeler": bilgi["parmak_izi"],
                "not": "sayfa sayısı %d, beklenen %d" % (sayfa, beklenen)}
    karar, kaynak = kimlik_karari(row["baslik"], row.get("yazar", ""), bilgi["ilk3"],
                                  bilgi["ilk8"], kimlik_fn)
    if karar != "dogrulandi":
        return {"karar": "kimlik", "sayfa": sayfa, "sha": sha, "kelimeler": bilgi["parmak_izi"],
                "kimlik": karar, "kimlik_kaynak": kaynak,
                "not": "kimlik %s (%s): başlık/yazar ilk sayfalarda doğrulanamadı" % (karar, kaynak)}
    return {"karar": "ok", "sayfa": sayfa, "sha": sha, "kelimeler": bilgi["parmak_izi"],
            "kimlik": karar, "kimlik_kaynak": kaynak, "not": ""}


# --------------------------------------------------------------------------- HTTP indirme

def _kisa(e, n=160):
    if isinstance(e, str):
        s = e
    else:
        s = "%s: %s" % (type(e).__name__, e)
    s = re.sub(r"\s+", " ", s).strip()
    return s[:n]


def _boyut_uzunlugu(deger):
    try:
        return int(str(deger).split(",")[0].strip())
    except Exception:
        return None


def _yaniti_yaz(yanit, part, mevcut, ayar):
    """Yaniti .part dosyasina yazar. Dondurur: dict(ok, tur, http, not, yeniden)."""
    try:
        kod = int(getattr(yanit, "status", None) or yanit.getcode())
        basliklar = yanit.headers
        if kod == 206 and mevcut > 0:
            cr = basliklar.get("Content-Range", "") or ""
            m = re.match(r"\s*bytes\s+(\d+)-(\d+)/(\d+|\*)\s*$", cr, re.I)
            if not m or int(m.group(1)) != mevcut:
                return {"ok": False, "tur": "yeniden", "http": 206, "yeniden": True,
                        "not": "beklenmeyen Content-Range: %r" % cr}
            kip = "ab"
            toplam = int(m.group(3)) if m.group(3) != "*" else None
        elif kod == 200:
            kip = "wb"          # sunucu Range'i yok saydi (veya Accept-Ranges yok): bastan yaz
            mevcut = 0
            toplam = _boyut_uzunlugu(basliklar.get("Content-Length"))
        else:
            return {"ok": False, "tur": "kalici-hata", "http": kod, "yeniden": False,
                    "not": "beklenmeyen HTTP %d" % kod}
        yazilan = 0
        with open(part, kip) as f:
            while True:
                parca = yanit.read(PARCALAR)
                if not parca:
                    break
                if mevcut + yazilan + len(parca) > ayar.maks_bayt:
                    try:
                        f.truncate(0)
                    except OSError:
                        pass
                    return {"ok": False, "tur": "kalici-hata", "http": kod, "yeniden": False,
                            "not": "boyut sınırı aşıldı (>%d bayt)" % ayar.maks_bayt}
                f.write(parca)
                yazilan += len(parca)
            f.flush()
        if toplam is not None and mevcut + yazilan != toplam:
            return {"ok": False, "tur": "eksik", "http": kod, "yeniden": True,
                    "not": "eksik indirme: %d/%d bayt" % (mevcut + yazilan, toplam)}
        return {"ok": True, "tur": "ok", "http": kod, "not": "", "yeniden": False}
    except (http.client.IncompleteRead, socket.timeout, TimeoutError, ConnectionError,
            http.client.HTTPException, OSError) as e:
        return {"ok": False, "tur": "kesildi", "http": None, "yeniden": True,
                "not": "aktarım koptu: %s" % _kisa(e)}
    finally:
        try:
            yanit.close()
        except Exception:
            pass


def _indir(url, part, ayar, kapi, basliklar=None):
    """url -> part (surdurme destekli). Dondurur: dict(ok, tur, http, not).

    tur: ok | elle (403) | kalici-hata (4xx vb.) | gecici-hata (retry bitti) | ssl

    `basliklar` verilirse varsayilan BASLIKLAR'in uzerine yazilir (ör. Collecting'in HAL icin
    kendi bildirdigi toplayici UA'si: bazi siteler tarayici taklidi UA'ya bot dogrulama sayfasi doner).
    """
    url = url.strip().replace(" ", "%20")
    host = (urllib.parse.urlsplit(url).hostname or "").lower()
    toplam_deneme = 1 + max(0, int(ayar.tekrar))
    son_hata = "bilinmeyen hata"
    for deneme in range(1, toplam_deneme + 1):
        try:
            mevcut = part.stat().st_size if part.exists() else 0
        except OSError:
            mevcut = 0
        istek_basliklari = dict(BASLIKLAR)
        if basliklar:
            istek_basliklari.update(basliklar)
        if mevcut > 0:
            istek_basliklari["Range"] = "bytes=%d-" % mevcut
        istek = urllib.request.Request(url, headers=istek_basliklari)
        sonuc = None
        with kapi.semafor(host):   # ayni hosta en cok 2 eszamanli istek
            try:
                yanit = urllib.request.urlopen(istek, timeout=ayar.zaman_asimi, context=ssl_baglami())
            except urllib.error.HTTPError as e:
                kod = int(e.code)
                try:
                    e.close()
                except Exception:
                    pass
                if kod == 403:
                    return {"ok": False, "tur": "elle", "http": 403,
                            "not": "HTTP 403 (elle indir; zorlanmadı, tekrar denenmedi)"}
                if kod == 416 and mevcut > 0:
                    try:
                        part.unlink()
                    except OSError:
                        pass
                    sonuc = {"ok": False, "tur": "yeniden", "http": 416, "yeniden": True,
                             "not": "HTTP 416 (.part sıfırlandı)"}
                elif kod in YENIDEN_DENENEBILIR_HTTP:
                    sonuc = {"ok": False, "tur": "gecici", "http": kod, "yeniden": True,
                             "not": "HTTP %d" % kod}
                else:
                    return {"ok": False, "tur": "kalici-hata", "http": kod, "not": "HTTP %d" % kod}
            except urllib.error.URLError as e:
                if isinstance(e.reason, ssl.SSLError):
                    return {"ok": False, "tur": "ssl", "http": None,
                            "not": "SSL doğrulama hatası (certifi; doğrulama kapatılmadı): %s"
                                   % _kisa(e.reason)}
                sonuc = {"ok": False, "tur": "gecici", "http": None, "yeniden": True, "not": _kisa(e)}
            except ssl.SSLError as e:
                return {"ok": False, "tur": "ssl", "http": None,
                        "not": "SSL doğrulama hatası (certifi; doğrulama kapatılmadı): %s" % _kisa(e)}
            except (socket.timeout, TimeoutError, ConnectionError, http.client.HTTPException,
                    OSError) as e:
                sonuc = {"ok": False, "tur": "gecici", "http": None, "yeniden": True, "not": _kisa(e)}
            else:
                sonuc = _yaniti_yaz(yanit, part, mevcut, ayar)
        if sonuc["ok"]:
            return sonuc
        if not sonuc.get("yeniden"):
            return sonuc
        if sonuc["tur"] == "yeniden" and sonuc.get("http") == 206:
            try:
                part.unlink()   # beklenmeyen 206: .part sifirla, bastan dene
            except OSError:
                pass
        son_hata = sonuc["not"]
        if deneme < toplam_deneme and ayar.bekleme > 0:
            time.sleep(min(2.0, ayar.bekleme * deneme))
    return {"ok": False, "tur": "gecici-hata", "http": None,
            "not": "%s (%d deneme)" % (son_hata, toplam_deneme)}


# --------------------------------------------------------------------------- hedef isleme

def _tasi(kaynak, hedef):
    hedef.parent.mkdir(parents=True, exist_ok=True)
    kv.replace_dayanikli(kaynak, hedef)   # Windows'ta gecici kilit icin kisa retry


def _red_yolu(gelen, ad):
    """gelen/_red/<ad>; ayni ad varsa uzerine yazmaz, zaman damgasi ekler."""
    d = gelen / RED_KLASORU
    d.mkdir(parents=True, exist_ok=True)
    hedef = d / ad
    if hedef.exists():
        kok = hedef.stem
        son = hedef.suffix
        hedef = d / ("%s__%d%s" % (kok, int(time.time() * 1000) % 100000000, son))
    return hedef


def _kopya_aciklama(tur, oran):
    if tur == "sha":
        return "sha256 aynı"
    return "metin Jaccard=%.2f" % oran


def _sonuc(row, durum, islem, **ek):
    d = {"id": row["id"], "durum": durum, "islem": islem, "sha256": "", "sayfa": "",
         "dosya_adi": "", "not": ""}
    if "not_" in ek:          # 'not' Python anahtar kelimesi: kwarg adi not_
        ek["not"] = ek.pop("not_")
    d.update(ek)
    return d


def _bir_hedef_isle(row, ayar, kapi, kopya_denetimi):
    """Tek satiri isler (isci thread'de): indir/surdur -> dogrula -> kopya -> kabul/red."""
    rid = row["id"]
    gelen = ayar.gelen_dir
    hedef = gelen / ("%s.pdf" % rid)
    part = gelen / ("%s.part" % rid)
    notlar = []

    def _red(ad, kaynak):
        try:
            hedef_red = _red_yolu(gelen, ad)
            _tasi(kaynak, hedef_red)
            return hedef_red.name
        except OSError as e:
            notlar.append("_red taşınamadı: %s" % _kisa(e))
            return ""

    # 1) Mevcut hedef dosya
    if hedef.exists():
        try:
            mevcut_sha = kv.dosya_sha256(hedef)
        except OSError as e:
            return _sonuc(row, "basarisiz", "basarisiz",
                          not_="mevcut hedef okunamadı: %s" % _kisa(e))
        csv_sha = (row.get("sha256") or "").strip().lower()
        if csv_sha and mevcut_sha == csv_sha:
            kopya_denetimi.onceden_ekle(rid, csv_sha, None)
            return _sonuc(row, "dogrulandi", "atlandi", sha256=csv_sha,
                          sayfa=(row.get("sayfa") or ""),
                          dosya_adi=(row.get("dosya_adi") or hedef.name),
                          not_=(row.get("not") or ""))
        dog = _pdf_dogrula(row, hedef, ayar.kimlik_fn)
        if dog["karar"] == "ok":
            kopya = kopya_denetimi.bul_ve_ekle(rid, dog["sha"], dog["kelimeler"])
            if kopya:
                diger, tur, oran = kopya
                tasinan = _red("%s__kopya-%s.pdf" % (rid, diger), hedef)
                return _sonuc(row, "kopya", "kopya",
                              not_="kopya: %s (%s); dosya _red/%s"
                                  % (diger, _kopya_aciklama(tur, oran), tasinan))
            return _sonuc(row, "dogrulandi", "mevcut-dogrulandi", sha256=dog["sha"],
                          sayfa=str(dog["sayfa"]), dosya_adi=hedef.name,
                          not_="mevcut dosya doğrulandı (yeniden indirilmedi)")
        # Mevcut dosya gecersiz: silme yok, _red'e tasi
        if dog["karar"] == "sayfa":
            neden_ad = "mevcut-sayfa-%s-beklenen-%s" % (dog.get("sayfa"), row["beklenen_sayfa"])
        elif dog["karar"] == "kimlik":
            neden_ad = "mevcut-kimlik-%s" % dog.get("kimlik")
        else:
            neden_ad = "bozuk-mevcut"
        tasinan = _red("%s__%s.pdf" % (rid, neden_ad), hedef)
        if dog["karar"] in ("sayfa", "kimlik"):
            return _sonuc(row, "basarisiz", "basarisiz",
                          not_="mevcut dosya: %s; dosya _red/%s" % (dog["not"], tasinan))
        notlar.append("bozuk mevcut dosya _red/%s altına taşındı; yeniden indiriliyor" % tasinan)

    # 2) Indir (.part, surdurme destekli)
    try:
        gelen.mkdir(parents=True, exist_ok=True)
    except OSError as e:
        return _sonuc(row, "basarisiz", "basarisiz", not_="gelen klasörü açılamadı: %s" % _kisa(e))
    ind = _indir(row["url"], part, ayar, kapi)
    if not ind["ok"]:
        neden = ind["not"]
        if notlar:
            neden = "; ".join(notlar + [neden])
        if ind["tur"] == "elle":
            return _sonuc(row, "elle", "elle", not_=neden)
        return _sonuc(row, "basarisiz", "basarisiz", not_=neden)

    # 3) Inen dosyayi dogrula (.part uzerinde)
    dog = _pdf_dogrula(row, part, ayar.kimlik_fn)
    if dog["karar"] != "ok":
        if dog["karar"] == "sayfa":
            ad = "%s__sayfa-%s-beklenen-%s.pdf" % (rid, dog["sayfa"], row["beklenen_sayfa"])
        elif dog["karar"] == "kimlik":
            ad = "%s__kimlik-%s.pdf" % (rid, dog["kimlik"])
        elif dog["karar"] == "pdf-degil":
            ad = "%s__pdf-degil.pdf" % rid
        else:
            ad = "%s__pdf-bozuk.pdf" % rid
        tasinan = _red(ad, part)
        return _sonuc(row, "basarisiz", "basarisiz",
                      not_="%s; dosya _red/%s" % (dog["not"], tasinan))

    # 4) Kopya eleme (SHA ayni veya parmak izi kelime Jaccard'i >= 0.9)
    kopya = kopya_denetimi.bul_ve_ekle(rid, dog["sha"], dog["kelimeler"])
    if kopya:
        diger, tur, oran = kopya
        tasinan = _red("%s__kopya-%s.pdf" % (rid, diger), part)
        return _sonuc(row, "kopya", "kopya",
                      not_="kopya: %s (%s); dosya _red/%s"
                          % (diger, _kopya_aciklama(tur, oran), tasinan))

    # 5) Kabul: .part -> <id>.pdf
    try:
        kv.replace_dayanikli(part, hedef)
    except OSError as e:
        return _sonuc(row, "basarisiz", "basarisiz", not_="dosya taşınamadı: %s" % _kisa(e))
    not_ = "indirildi ve doğrulandı"
    if notlar:
        not_ = "; ".join(notlar + [not_])
    return _sonuc(row, "dogrulandi", "indirildi", sha256=dog["sha"], sayfa=str(dog["sayfa"]),
                  dosya_adi=hedef.name, not_=not_)


# --------------------------------------------------------------------------- kuyruk / kosu

class Ayarlar:
    def __init__(self, gelen_dir=None, isci=ISCI_SAYISI, tekrar=TEKRAR, zaman_asimi=ZAMAN_ASIMI,
                 bekleme=BEKLEME, maks_bayt=MAKS_BAYT, kimlik_fn=None):
        self.gelen_dir = gelen_dizini(gelen_dir)
        self.isci = max(1, int(isci))
        self.tekrar = max(0, int(tekrar))
        if isinstance(zaman_asimi, (tuple, list)):
            zaman_asimi = zaman_asimi[-1]
        self.zaman_asimi = float(zaman_asimi)
        self.bekleme = max(0.0, float(bekleme))
        self.maks_bayt = int(maks_bayt)
        self.kimlik_fn = kimlik_fn


def hedefleri_sec(rows, yalniz=None, limit=0):
    """Islenecek satirlari secer: (secili, atlanan_kayitlari).

    - yalniz yoksa: yalniz durum == 'planlandi' satirlari (elle/dogrulandi/basarisiz/kopya
      satirlarina dokunulmaz; 403 almis 'elle' satiri otomatik kosuda zorlanmaz).
    - yalniz varsa: adi gecen satirlar; kategori == 'elle' olanlar atlanir, planli
      satirlar onceki durumlari ne olursa olsun acik istekle islenir.
    - limit > 0 ise secili listenin ilk `limit` satiri alinir.
    """
    idler = {r["id"] for r in rows}
    atlanan = []
    if yalniz:
        istenen = [x.strip() for x in str(yalniz).split(",") if x.strip()]
        yok = [x for x in istenen if x not in idler]
        if yok:
            raise kv.ListeHatasi("Bilinmeyen id: %s" % ", ".join(yok))
        secili = []
        for r in rows:
            if r["id"] in istenen:
                if r["kategori"] == "elle":
                    atlanan.append({"id": r["id"], "durum": r["durum"], "islem": "atlandi",
                                    "not": "elle indirilecekler listesinde; otomatik indirilmez"})
                else:
                    secili.append(r)
        if limit and limit > 0:
            secili = secili[:limit]
        return secili, atlanan
    secili = [r for r in rows if r["durum"] == "planlandi"]
    if limit and limit > 0:
        secili = secili[:limit]
    return secili, atlanan


def _satir_yaz(s):
    etiket = {"indirildi": "indirildi", "atlandi": "atlandi", "mevcut-dogrulanmis": "mevcut",
              "mevcut-dogrulandi": "mevcut", "elle": "elle", "basarisiz": "basarisiz",
              "kopya": "kopya", "kuru": "kuru"}.get(s["islem"], s["islem"])
    ek = ""
    if s.get("sha256"):
        ek = " sha=%s… %s s" % (s["sha256"][:12], s.get("sayfa", ""))
    not_ = (" - " + s["not"]) if s.get("not") else ""
    return "[%s] %s (%s)%s%s" % (etiket, s["id"], s.get("durum", ""), ek, not_)


def calistir(kuyruk=None, gelen_dir=None, yalniz=None, limit=0, kuru=False, rapor=None,
             isci=ISCI_SAYISI, tekrar=TEKRAR, zaman_asimi=ZAMAN_ASIMI, bekleme=BEKLEME,
             maks_bayt=MAKS_BAYT, kimlik_fn=None, yazdir=True):
    """Kuyrugu isler ve rapor sozlugu dondurur. --kuru: hicbir dosya/CSV/rapor yazilmaz."""
    kuyruk = Path(kuyruk) if kuyruk else (Path(__file__).resolve().parents[1] / "kaynak_listesi.csv")
    rows = kv.oku(kuyruk)
    hatalar = kv.kuyruk_dogrula(rows)
    if hatalar:
        raise kv.ListeHatasi("Kuyruk doğrulanamadı (%s):\n  %s"
                             % (kuyruk, "\n  ".join(hatalar[:20])))
    ayar = Ayarlar(gelen_dir=gelen_dir, isci=isci, tekrar=tekrar, zaman_asimi=zaman_asimi,
                   bekleme=bekleme, maks_bayt=maks_bayt, kimlik_fn=kimlik_fn)
    secili, atlanan = hedefleri_sec(rows, yalniz=yalniz, limit=limit)
    rapor_d = {"zaman": time.strftime("%Y-%m-%d %H:%M:%S"), "kuyruk": str(kuyruk),
               "gelen_dir": str(ayar.gelen_dir), "kuru": bool(kuru),
               "yalniz": yalniz or "", "limit": int(limit or 0),
               "ozet": {}, "sonuclar": []}

    if kuru:
        sonuclar = []
        for r in secili:
            hedef = ayar.gelen_dir / ("%s.pdf" % r["id"])
            eylem = ("mevcut hedef doğrulanacak (indirme yok)" if hedef.exists()
                     else "indirilecek -> %s" % hedef.name)
            sonuclar.append({"id": r["id"], "durum": r["durum"], "islem": "kuru",
                             "not": "", "eylem": eylem, "url": r["url"]})
        sonuclar.extend(atlanan)
        rapor_d["sonuclar"] = sonuclar
        rapor_d["ozet"] = {"toplam": len(secili) + len(atlanan), "kuru": True,
                           "planlandi": sum(1 for r in secili if r["durum"] == "planlandi"),
                           "elle": len(atlanan), "gelen_dir": str(ayar.gelen_dir)}
        if yazdir:
            for x in sonuclar:
                print("[kuru] %-24s %s" % (x["id"], x.get("eylem") or x.get("not", "")))
            print("ÖZET (kuru): %d hedef; hiçbir dosya/CSV/rapor yazılmadı." % len(secili))
        return rapor_d

    try:
        ayar.gelen_dir.mkdir(parents=True, exist_ok=True)
    except OSError as e:
        raise kv.ListeHatasi("gelen klasörü açılamadı (%s): %s" % (ayar.gelen_dir, _kisa(e)))
    kapi = HostKapisi(HOST_PARALEL)
    kopya_denetimi = KopyaDenetimi(KOPYA_ESIK)
    for r in rows:
        if r["durum"] == "dogrulandi" and r["sha256"]:
            dosya = ayar.gelen_dir / ((r.get("dosya_adi") or "").strip() or ("%s.pdf" % r["id"]))
            kopya_denetimi.onceden_ekle(r["id"], r["sha256"], None,
                                        dosya if dosya.is_file() else None)

    satir_no = {r["id"]: r for r in rows}
    sonuclar = list(atlanan)
    sayac = {"indirilen": 0, "atlanan": len(atlanan), "elle": 0, "basarisiz": 0, "kopya": 0}

    def _isle(sonuc):
        rid = sonuc["id"]
        if rid in satir_no:
            r = satir_no[rid]
            r["durum"] = sonuc["durum"]
            if sonuc["durum"] == "dogrulandi":
                r["sha256"] = sonuc.get("sha256", "")
                r["sayfa"] = sonuc.get("sayfa", "")
                r["dosya_adi"] = sonuc.get("dosya_adi", "")
            else:
                r["sha256"] = ""
                r["sayfa"] = ""
                r["dosya_adi"] = ""
            r["not"] = sonuc.get("not", "")
            kv.yaz_atomik(kuyruk, rows)
        islem = sonuc["islem"]
        if islem == "indirildi":
            sayac["indirilen"] += 1
        elif islem in ("atlandi", "mevcut-dogrulanmis"):
            sayac["atlanan"] += 1
        elif islem == "elle":
            sayac["elle"] += 1
        elif islem == "kopya":
            sayac["kopya"] += 1
        elif islem == "basarisiz":
            sayac["basarisiz"] += 1
        sonuclar.append(sonuc)
        if yazdir:
            print(_satir_yaz(sonuc))

    if yazdir:
        print("Kuyruk: %s | gelen: %s | seçili: %d | işçi: %d (host başına en çok %d istek)"
              % (kuyruk, ayar.gelen_dir, len(secili), ayar.isci, HOST_PARALEL))
    if secili:
        with cf.ThreadPoolExecutor(max_workers=ayar.isci) as havuz:
            gelecek = {havuz.submit(_bir_hedef_isle, r, ayar, kapi, kopya_denetimi): r
                       for r in secili}
            for g in cf.as_completed(gelecek):
                r = gelecek[g]
                try:
                    sonuc = g.result()
                except Exception as e:   # isci icinde beklenmeyen hata: kosuyu dusurme
                    sonuc = {"id": r["id"], "durum": "basarisiz", "islem": "basarisiz",
                             "sha256": "", "sayfa": "", "dosya_adi": "",
                             "not": "beklenmeyen hata: %s" % _kisa(e)}
                _isle(sonuc)

    rapor_d["sonuclar"] = sonuclar
    rapor_d["ozet"] = {"toplam": len(sonuclar), "indirilen": sayac["indirilen"],
                       "atlanan": sayac["atlanan"], "elle": sayac["elle"],
                       "basarisiz": sayac["basarisiz"], "kopya": sayac["kopya"],
                       "liste": kv.ozet(rows)}
    if rapor:
        rp = Path(rapor)
        rp.parent.mkdir(parents=True, exist_ok=True)
        rp.write_text(json.dumps(rapor_d, ensure_ascii=False, indent=2), encoding="utf-8")
    if yazdir:
        o = rapor_d["ozet"]
        l = o["liste"]
        print("ÖZET: indirilen=%d atlanan=%d elle=%d basarisiz=%d kopya=%d | liste: "
              "dogrulandi=%d planlandi=%d elle=%d basarisiz=%d kopya=%d"
              % (o["indirilen"], o["atlanan"], o["elle"], o["basarisiz"], o["kopya"],
                 l["dogrulandi"], l["planlandi"], l["elle"], l["basarisiz"], l["kopya"]))
    return rapor_d


def main(argv=None):
    for akis in (sys.stdout, sys.stderr):
        try:
            akis.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    ap = argparse.ArgumentParser(
        description="KOVAN kaynak indirici: onaylı kaynak_listesi.csv -> gelen/<id>.pdf (web araması yok)")
    ap.add_argument("--kuyruk", default=None,
                    help="kaynak listesi CSV (varsayılan: <depo>/kaynak_listesi.csv)")
    ap.add_argument("--gelen-dir", default=None,
                    help="teslim klasörü (varsayılan: KOVAN_GELEN_DIR veya <veri-kökü>/gelen)")
    ap.add_argument("--limit", type=int, default=0, help="en fazla N hedef işle (0 = sınırsız)")
    ap.add_argument("--yalniz", default=None,
                    help="virgülle ayrılmış id listesi; yalnız bunlar işlenir")
    ap.add_argument("--kuru", action="store_true",
                    help="planı göster; indirme yapma, hiçbir dosya/CSV/rapor yazma")
    ap.add_argument("--rapor", default=None, help="JSON rapor dosyası (--kuru ile yazılmaz)")
    ap.add_argument("--isci", type=int, default=ISCI_SAYISI,
                    help="işçi thread sayısı (varsayılan %d; host başına en çok %d istek)"
                         % (ISCI_SAYISI, HOST_PARALEL))
    ap.add_argument("--tekrar", type=int, default=TEKRAR,
                    help="geçici hatalarda ek deneme sayısı (varsayılan %d)" % TEKRAR)
    ap.add_argument("--zaman-asimi", type=float, default=ZAMAN_ASIMI,
                    help="okuma zaman aşımı sn (varsayılan %g)" % ZAMAN_ASIMI)
    ap.add_argument("--bekleme", type=float, default=BEKLEME,
                    help="denemeler arası bekleme çarpanı sn (varsayılan %g)" % BEKLEME)
    a = ap.parse_args(argv)
    try:
        calistir(kuyruk=a.kuyruk, gelen_dir=a.gelen_dir, yalniz=a.yalniz, limit=a.limit,
                 kuru=a.kuru, rapor=a.rapor, isci=a.isci, tekrar=a.tekrar,
                 zaman_asimi=a.zaman_asimi, bekleme=a.bekleme)
    except kv.ListeHatasi as e:
        print("HATA: %s" % e, file=sys.stderr)
        return 2
    except OSError as e:
        print("HATA: %s" % _kisa(e), file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())

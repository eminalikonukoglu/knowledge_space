# -*- coding: utf-8 -*-
"""KOVAN - kaynak listesi (kaynak_listesi.csv) semasi, dogrulama ve metin/PDF yardimcilari.

Indirici (`pdf_bul_ve_indir.py`) bu modulu kullanir. Yalniz stdlib + pypdf (pypdf tembel
yuklenir; modul importu pypdf istemez).

CSV semasi (13 sutun, sira sabit):
  id, kategori, baslik, yazar, url, beklenen_sayfa, oncelik, kosul, durum, sha256, sayfa,
  dosya_adi, not

  - kategori : planin 5 basligi veya "elle" (elle indirilecekler)
  - oncelik  : 1 = cekirdek ilk parti, 2 = destekleyici ikinci parti (elle satirlarinda bos)
  - kosul    : acik | kisisel | belirsiz  (plan eslemesi: NASA/FAA/CC BY 4.0/CC BY -> acik,
               "Kisisel" -> kisisel, "Belirsiz" -> belirsiz; kisisel/belirsiz eserler kullanici
               onayi gelene kadar yalniz yerel vektor+kelime indeksine girer)
  - durum    : planlandi | dogrulandi | elle | basarisiz | kopya
  - sha256/sayfa/dosya_adi : yalniz durum=dogrulandi iken dolu (dosya_adi <gelen>/<id>.pdf adi)
"""
import csv
import hashlib
import logging
import os
import re
import tempfile
import time
import unicodedata
from pathlib import Path

KOLONLAR = ["id", "kategori", "baslik", "yazar", "url", "beklenen_sayfa", "oncelik",
            "kosul", "durum", "sha256", "sayfa", "dosya_adi", "not"]

KATEGORILER = (
    "Uçuş dinamiği, aerodinamik ve sistem tanılama",
    "Kontrol, optimizasyon ve MPC",
    "Kestirim, navigasyon ve robotik",
    "Döner kanat, İHA ve güdüm",
    "FAA ve sistem mühendisliği",
    "elle",
)

KOSUL_DEGERLERI = ("acik", "kisisel", "belirsiz")
DURUMLAR = ("planlandi", "dogrulandi", "elle", "basarisiz", "kopya")
ONCELIKLER = ("1", "2")

# Plan tablolarindaki "Koşul" sutununun kaynak_listesi.csv `kosul` alanina eslemesi.
KOSUL_ESLEME = {
    "NASA": "acik",
    "FAA": "acik",
    "CC BY 4.0": "acik",
    "CC BY": "acik",
    "Kişisel": "kisisel",
    "Belirsiz": "belirsiz",
}

ID_DESENI = re.compile(r"^[a-z0-9][a-z0-9._-]{0,63}$")
SHA_DESENI = re.compile(r"^[0-9a-f]{64}$")
URL_DESENI = re.compile(r"^https?://[^\s]+$", re.I)

KIMLIK_ESIK = 0.8           # baslik ayirt edici kelime orani alt siniri
KIMLIK_SAYFA = 3            # birincil pencere: ilk 3 sayfa
KIMLIK_GENIS_SAYFA = 8      # kapanmayan karar icin genis pencere (4-8. sayfalar dahil)
KOPYA_SAYFA = 5             # kopya eleme: parmak izinin ilk ~5 sayfasi
# Ayni serinin ciltleri (orn. ESA GNSS cilt 1 ve 2) ilk 5 sayfada ayni onsozu/kunye
# listesini tasiyabildiginden parmak izi govdeden de ornek sayfa alir (ilk 5 sayfa +
# %25, %50, %75, %90 konumlarindaki sayfalar). Gercek kopya tum sayfalarda ortusur.
KOPYA_ORNEK_ORANLAR = (0.25, 0.5, 0.75, 0.9)


class ListeHatasi(ValueError):
    """kaynak_listesi.csv sema/dogrulama hatasi."""


# --------------------------------------------------------------------------- CSV G/Ç

def oku(yol):
    """CSV'yi satir listesi (dict) olarak okur; baslik satiri semaya esit olmali."""
    yol = Path(yol)
    with open(yol, newline="", encoding="utf-8") as f:
        okuyucu = csv.DictReader(f)
        if okuyucu.fieldnames != KOLONLAR:
            raise ListeHatasi("CSV başlığı beklenen şemayla uyuşmuyor (%s): %r" % (yol, okuyucu.fieldnames))
        satirlar = []
        for r in okuyucu:
            if None in r:  # fazla sutun
                raise ListeHatasi("CSV satırında fazla sütun var (%s): %r" % (yol, r.get(None)))
            satirlar.append({k: (r.get(k) or "") for k in KOLONLAR})
    return satirlar


# os.replace Windows'ta hedef dosya antivirus/dizinleyici tarafindan kisa sure tutuldugunda
# PermissionError (WinError 5/32/33) verebilir; kisa araliklarla yeniden denenir (~2,7 sn).
DENEME_ARALIKLARI = (0.0, 0.02, 0.05, 0.1, 0.2, 0.3, 0.5, 0.5, 0.5, 0.5)


def replace_dayanikli(kaynak, hedef, araliklar=None):
    """os.replace; gecici PermissionError'da kisa araliklarla yeniden dener."""
    araliklar = DENEME_ARALIKLARI if araliklar is None else tuple(araliklar)
    son = None
    for i, bekle in enumerate(araliklar):
        try:
            os.replace(str(kaynak), str(hedef))
            return
        except PermissionError as e:
            son = e
            if i < len(araliklar) - 1 and bekle:
                time.sleep(bekle)
    raise son


def yaz_atomik(yol, rows, araliklar=None):
    """CSV'yi ayni klasorde gecici dosyaya yazip os.replace ile atomik degistirir."""
    yol = Path(yol)
    yol.parent.mkdir(parents=True, exist_ok=True)
    fd, gecici = tempfile.mkstemp(prefix=yol.name + ".", suffix=".tmp", dir=str(yol.parent))
    try:
        with os.fdopen(fd, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=KOLONLAR, lineterminator="\n", extrasaction="raise")
            w.writeheader()
            for r in rows:
                w.writerow({k: (r.get(k) or "") for k in KOLONLAR})
            f.flush()
            os.fsync(f.fileno())
        replace_dayanikli(gecici, yol, araliklar)
    except BaseException:
        try:
            os.unlink(gecici)
        except OSError:
            pass
        raise


def satir_dogrula(row):
    """Tek satirin alan kurallarini denetler; hata metinleri listesi dondurur (bos = gecerli)."""
    hatalar = []

    def h(msg):
        hatalar.append("%s: %s" % (row.get("id") or "?", msg))

    rid = (row.get("id") or "").strip()
    if not rid or not ID_DESENI.match(rid):
        h("id geçersiz (küçük ASCII harf/rakam/._-, en fazla 64 karakter; yol ayırıcı yok)")
    kategori = (row.get("kategori") or "").strip()
    if kategori not in KATEGORILER:
        h("kategori bilinmiyor: %r" % kategori)
    kosul = (row.get("kosul") or "").strip()
    if kosul not in KOSUL_DEGERLERI:
        h("kosul geçersiz: %r (acik|kisisel|belirsiz)" % kosul)
    durum = (row.get("durum") or "").strip()
    if durum not in DURUMLAR:
        h("durum geçersiz: %r" % durum)
    if not (row.get("baslik") or "").strip():
        h("baslik boş")
    sayfa = (row.get("beklenen_sayfa") or "").strip()
    oncelik = (row.get("oncelik") or "").strip()
    url = (row.get("url") or "").strip()
    if kategori == "elle":
        if sayfa and not (sayfa.isdigit() and int(sayfa) > 0):
            h("beklenen_sayfa pozitif tam sayı olmalı")
        if oncelik and oncelik not in ONCELIKLER:
            h("oncelik 1 veya 2 olmalı")
    else:
        if not URL_DESENI.match(url):
            h("planlı satırda url http(s) olmalı")
        if not (sayfa.isdigit() and int(sayfa) > 0):
            h("beklenen_sayfa pozitif tam sayı olmalı")
        if oncelik not in ONCELIKLER:
            h("oncelik 1 veya 2 olmalı")
    if url and not URL_DESENI.match(url):
        h("url http(s) olmalı")
    sha = (row.get("sha256") or "").strip().lower()
    if sha and not SHA_DESENI.match(sha):
        h("sha256 64 haneli küçük hex olmalı")
    kabul_sayfa = (row.get("sayfa") or "").strip()
    if kabul_sayfa and not kabul_sayfa.isdigit():
        h("sayfa tam sayı olmalı")
    if durum == "dogrulandi":
        if not SHA_DESENI.match(sha):
            h("dogrulandi satırında sha256 zorunlu")
        if not (kabul_sayfa.isdigit() and int(kabul_sayfa) > 0):
            h("dogrulandi satırında sayfa zorunlu")
        if not (row.get("dosya_adi") or "").strip():
            h("dogrulandi satırında dosya_adi zorunlu")
    return hatalar


def kuyruk_dogrula(rows):
    """Tum kuyruk: satir kurallari + benzersiz id + benzersiz bos olmayan url."""
    hatalar = []
    idler = {}
    urller = {}
    for i, r in enumerate(rows, 2):  # 1. satir baslik
        hatalar.extend("satır %d: %s" % (i, x) for x in satir_dogrula(r))
        rid = (r.get("id") or "").strip()
        if rid:
            if rid in idler:
                hatalar.append("satır %d: id tekrarı: %s" % (i, rid))
            idler[rid] = i
        url = (r.get("url") or "").strip()
        if url:
            if url in urller:
                hatalar.append("satır %d: url tekrarı: %s" % (i, url))
            urller[url] = i
    return hatalar


def ozet(rows):
    """Liste durum ozeti (CSV icerigine gore)."""
    sayim = {d: 0 for d in DURUMLAR}
    for r in rows:
        d = (r.get("durum") or "").strip()
        if d in sayim:
            sayim[d] += 1
    planli = [r for r in rows if (r.get("kategori") or "").strip() != "elle"]
    return {
        "toplam": len(rows),
        "planli": len(planli),
        "elle_satir": len(rows) - len(planli),
        "planlandi": sayim["planlandi"],
        "dogrulandi": sayim["dogrulandi"],
        "elle": sayim["elle"],
        "basarisiz": sayim["basarisiz"],
        "kopya": sayim["kopya"],
        "beklenen_sayfa_toplam": sum(
            int(r["beklenen_sayfa"]) for r in planli if (r.get("beklenen_sayfa") or "").isdigit()),
        "dogrulanan_sayfa_toplam": sum(
            int(r["sayfa"]) for r in planli
            if r.get("durum") == "dogrulandi" and (r.get("sayfa") or "").isdigit()),
    }


# --------------------------------------------------------------------------- metin / kimlik

TR_HARF = str.maketrans({
    "ı": "i", "İ": "i", "ş": "s", "Ş": "s", "ğ": "g", "Ğ": "g",
    "ü": "u", "Ü": "u", "ö": "o", "Ö": "o", "ç": "c", "Ç": "c",
    "å": "a", "Å": "a", "ä": "a", "Ä": "a", "ø": "o", "Ø": "o", "æ": "ae", "Æ": "ae",
})

# Baslik karsilastirmasinda ayirt edici sayilmayan kelimeler (plan Ajan 1 DOLGU'su + genel
# baski/tur kelimeleri; "baskı" tr_katla sonrasi "baski" olur).
DOLGU = frozenset({
    "a", "an", "and", "the", "of", "for", "to", "in", "with", "on", "is", "ve",
    "introduction", "theory", "design", "systems", "system", "control",
    "baskı", "baski", "baskisi", "basim", "edition", "cilt", "volume", "vol",
    "taslak", "draft", "notes", "lecture", "lectures", "vd", "et", "al",
})


def tr_katla(s):
    """Turkce/Isvec harflerini ASCII'ye indirger, aksanlari (combining) atar."""
    s = (s or "").translate(TR_HARF)
    s = unicodedata.normalize("NFKD", s)
    return "".join(ch for ch in s if not unicodedata.combining(ch))


def norm_tokenler(s):
    return re.sub(r"[^a-z0-9]+", " ", tr_katla(s).lower()).split()


def norm_birlesik(tokenler):
    """Bosluksuz birlesik bicim: pypdf'in 'S¨arkk¨a' / 'Ba¸sar' / 'Sol`a' cikislarini tolere eder."""
    return "".join(tokenler)


def kelime_kumesi(metin, en_az=2):
    """Ilk sayfalarin karsilastirma kumesi: en az 2 harfli normalize kelimeler."""
    return frozenset(t for t in norm_tokenler(metin) if len(t) >= en_az)


def jaccard(a, b):
    if not a and not b:
        return 0.0
    birlesim = len(a | b)
    return (len(a & b) / birlesim) if birlesim else 0.0


def soyadlar(yazar):
    """'Maine ve Iliff' -> ['maine','iliff']; 'Boyd vd.' -> ['boyd']; 'Åström ve Murray' ->
    ['astrom','murray']. Virgul/&/; de ayirici sayilir; 'vd/et/al' atilir."""
    y = (yazar or "").replace("&", " ve ").replace(",", " ve ").replace(";", " ve ")
    parcalar = [p.strip() for p in re.split(r"\bve\b", y) if p.strip()]
    out = []
    for p in parcalar:
        kelimeler = [x for x in norm_tokenler(p) if x not in ("vd", "et", "al", "ve")]
        if kelimeler:
            out.append(kelimeler[-1])
    return out


def _baslik_kiyasla(baslik, metin_kume, metin_birlesik_str):
    """(ayirt edici kelime orani, tam baslik metinde mi, ayirt edici kelimeler)."""
    temiz = re.sub(r"\([^)]*\)", " ", baslik or "")  # (SP-367), (RP-1138), (31B) gibi kodlar
    toks = norm_tokenler(temiz)
    ayirt = [t for t in toks if t not in DOLGU and len(t) > 2 and not t.isdigit()]
    oran = sum(t in metin_kume for t in ayirt) / max(1, len(ayirt))
    tam = bool(toks) and (" ".join(toks) in metin_birlesik_str)
    return oran, tam, ayirt


def _tek_pencere(baslik, yazar, metin):
    mt = norm_tokenler(metin or "")
    mk = set(mt)
    ms = norm_birlesik(mt)
    oran, tam, _ = _baslik_kiyasla(baslik, mk, " ".join(mt))
    soy = soyadlar(yazar)
    yazar_var = any((s in ms) or (s in mk) for s in soy) if soy else None
    return oran, tam, yazar_var, bool(soy)


def _karar(oran, tam, yazar_var, yazarli):
    if yazarli:
        if yazar_var and (tam or oran >= KIMLIK_ESIK):
            return "dogrulandi"
        if not yazar_var and not tam and oran < 0.5:
            return "reddedildi"
        return "insan-baksin"
    # yazarsiz eser (or. arxiv notlari): karar yalniz basliktan verilir
    if tam or oran >= KIMLIK_ESIK:
        return "dogrulandi"
    return "reddedildi" if oran < 0.5 else "insan-baksin"


def basit_kimlik_karari(baslik, yazar, ilk_sayfalar, genis_sayfalar=None):
    """Ajan 1'in `kimlik.kimlik_karari` modulu yoksa kullanilan basit yedek kontrol.

    Once ilk 3 sayfaya bakar (`ilk_sayfalar`); sonuc "dogrulandi" degilse ve genis pencere
    (`genis_sayfalar`, ilk 8 sayfa) verilmisse karar orada yinelenir (künye sayfasi 4-8.
    sayfada olan kitaplar icin). Sonuc: dogrulandi | reddedildi | insan-baksin.
    """
    oran, tam, yv, yazarli = _tek_pencere(baslik, yazar, ilk_sayfalar)
    karar = _karar(oran, tam, yv, yazarli)
    if karar == "dogrulandi":
        return karar
    if genis_sayfalar and genis_sayfalar != ilk_sayfalar:
        oran2, tam2, yv2, yazarli2 = _tek_pencere(baslik, yazar, genis_sayfalar)
        return _karar(oran2, tam2, yv2, yazarli2)
    return karar


# --------------------------------------------------------------------------- PDF / dosya

def dosya_sha256(yol):
    h = hashlib.sha256()
    with open(yol, "rb") as f:
        for parca in iter(lambda: f.read(1 << 20), b""):
            h.update(parca)
    return h.hexdigest()


def pdf_basligi_gecerli(yol):
    """Ilk 5 bayt '%PDF-' mi?"""
    try:
        with open(yol, "rb") as f:
            return f.read(5) == b"%PDF-"
    except OSError:
        return False


def pdf_bilgi(yol, genis_sayfa=KIMLIK_GENIS_SAYFA, kopya_sayfa=KOPYA_SAYFA,
              ornek_oranlar=KOPYA_ORNEK_ORANLAR):
    """pypdf ile: sayfa sayisi, ilk 3 / ilk 8 sayfa metni, kopya parmak izi kelime kumesi.

    `parmak_izi`: ilk ~5 sayfa + govdeden ornek sayfalar (%25, %50, %75, %90) kelime kumesi.
    `ilk3` / `ilk8`: kimlik kontrolu icin ilk 3 ve ilk 8 sayfa metni.
    PDF bozuksa pypdf istisnasi yukari gider (cagiran yakalar).
    """
    from pypdf import PdfReader

    logging.getLogger("pypdf").setLevel(logging.ERROR)
    okuyucu = PdfReader(str(yol), strict=False)
    try:
        n = len(okuyucu.pages)
        ilk = list(range(min(kopya_sayfa, n)))
        ornek = []
        for oran in ornek_oranlar:
            i = min(n - 1, int(n * oran)) if n else 0
            if i not in ilk and i not in ornek:
                ornek.append(i)
        gerek = sorted(set(range(min(genis_sayfa, n))) | set(ornek))
        metin = {}
        for i in gerek:
            try:
                metin[i] = okuyucu.pages[i].extract_text() or ""
            except Exception:
                metin[i] = ""
    finally:
        try:  # Windows: dosya taniticiyi kapat ki os.replace/move basarili olsun
            okuyucu.close()
        except Exception:
            pass
    return {
        "sayfa": n,
        "ilk3": " ".join(metin.get(i, "") for i in range(min(KIMLIK_SAYFA, n))),
        "ilk8": " ".join(metin.get(i, "") for i in range(min(genis_sayfa, n))),
        "parmak_izi": kelime_kumesi(" ".join(metin.get(i, "") for i in ilk + ornek)),
    }

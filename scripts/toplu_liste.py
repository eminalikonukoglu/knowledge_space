# -*- coding: utf-8 -*-
"""Toplu araştırmanın kalıcı listesi (SQLite): anahtar kelimeler, sorgular ve bulunan bütün eserler.

On binlerce eser bellekte ya da durum JSON'unda taşınmaz. Her sorgunun sonucu sorguyla aynı işlemde yazılır:
panel ya da bilgisayar kapanırsa sorulmuş sorgu yeniden sorulmaz, bulunmuş eser kaybolmaz.

Tekrarlar üç düzeyde birleşir: aynı terim (adımlar arasında da) bir kez genişletilir, aynı sorgu bir kez aranır, aynı eser
tek satırdır. Birleşen terim listede "tekrar" olarak kalır ve bulunanları asıl terimden gösterir.

Eser durumu: ham (elenmedi) → aday | elendi → indiriliyor → teslim | elle | kontrol | elendi.
"""
import csv
import io
import json
import re
import sqlite3
import threading
from contextlib import closing, contextmanager
from pathlib import Path

import kimlik as km

LISTE = ("aday", "indiriliyor", "teslim", "elle", "kontrol")      # listede sayılan (konuya uyan) eserler
ONAY = ("aday", "elle", "kontrol")                                # kuyruk bitince kullanıcıya kalanlar
ARXIV = ("arXiv", "HuggingFace")                                  # lisansı indirmeden önce ayrıca okunan siteler
SAYFA = 100
_SEMA = """
CREATE TABLE IF NOT EXISTS terim(no INTEGER PRIMARY KEY, adim TEXT, terim TEXT, en TEXT, es TEXT, durum TEXT, asil INTEGER);
CREATE TABLE IF NOT EXISTS terim_ad(k TEXT PRIMARY KEY, no INTEGER) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS terim_sorgu(no INTEGER, sira INTEGER, s TEXT, k TEXT, PRIMARY KEY(no, k)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS sorulan(kaynak TEXT, s TEXT, sayi INTEGER, PRIMARY KEY(kaynak, s)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS eser(n TEXT PRIMARY KEY, id TEXT, adim TEXT, durum TEXT, puan INTEGER, kullanim TEXT,
                                indir INTEGER, ara TEXT, veri TEXT);
CREATE TABLE IF NOT EXISTS eser_kimlik(k TEXT PRIMARY KEY, n TEXT) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS bulan(s TEXT, n TEXT, PRIMARY KEY(s, n)) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS i_eser ON eser(adim, durum);
CREATE INDEX IF NOT EXISTS i_id ON eser(id);
CREATE INDEX IF NOT EXISTS i_sorgu ON terim_sorgu(k);
CREATE INDEX IF NOT EXISTS i_bulan ON bulan(n);
"""


def _soru(n) -> str:
    return ",".join("?" * n)


# ---- tekrar anahtarları
def _kelimeler(s) -> list:
    """Karşılaştırma kelimeleri: büyük/küçük harf, tire/boşluk ve çoğul eki fark etmez; #, + ve sürüm noktası korunur
    (QuIP ile QuIP#, b1.58 ile b158 ayrı kalır)."""
    k = re.findall(r"[\w#][\w#+.]*", re.sub(r"[-_/‐-―−]", " ", str(s or "").replace("İ", "i").lower()))
    k = [x.rstrip(".") for x in k]
    return [x[:-1] if len(x) > 3 and x.endswith("s") and not x.endswith(("ss", "us", "is")) else x for x in k if x]


def sorgu_anahtari(s) -> str:
    """Kelime sırası arama sonucunu değiştirmez: "QuIP# quantization" ile "Quantization QuIP#" aynı sorgudur."""
    return " ".join(sorted(set(_kelimeler(s))))


def _kisaltma_mi(kisa, uzun) -> bool:
    """`kisa` gerçekten `uzun`un kısaltması mı: TTT ↔ Test-Time Training; "Quantization (LLM)" değildir."""
    h = re.sub(r"[^a-z]", "", kisa.lower())
    if len(kisa.split()) != 1 or len(h) < 2 or sum(c.isupper() for c in kisa) < 2 or not uzun.lower().startswith(h[0]):
        return False
    kalan = iter(uzun.lower())
    return all(c in kalan for c in h)


def terim_anahtarlari(t) -> list:
    """Terimin tanındığı adlar: "Test-Time Training (TTT)" → test time training, ttt."""
    m = re.match(r"^(.*?\S)\s*\(([^()]*)\)$", str(t or "").strip())
    if not m:
        return [x for x in [" ".join(_kelimeler(t))] if x]
    a, b = m.groups()
    adlar = [a, b] if _kisaltma_mi(b, a) or _kisaltma_mi(a, b) else [t]
    return [x for x in dict.fromkeys(" ".join(_kelimeler(x)) for x in adlar) if x]


def _kimlikler(a) -> list:
    """Eserin başlıktan bağımsız kimlikleri (arXiv no, DOI, dosya adresi): başlığı farklı yazılmış aynı eser yakalanır."""
    adres, out = " ".join(str(a.get(k) or "") for k in ("sayfa_url", "url")), []
    for x in re.findall(r"arxiv\.org/(?:abs|pdf|html)/([a-z.-]*/?\d[\d.]*\d)|10\.48550/arxiv\.(\d[\d.]*\d)", adres, re.I):
        out.append("arxiv:" + (x[0] or x[1]).lower())
    out += ["doi:" + x.lower().rstrip(".") for x in re.findall(r"doi\.org/(10\.\d{4,}/[^\s?#]+)", adres, re.I)
            if "arxiv" not in x.lower()]
    return list(dict.fromkeys(out + ["url:" + str(a.get("url") or "").split("#")[0].lower()]))


def _baska_yazar(x, y) -> bool:
    """İki kaydın yazarları biliniyor ve hiç ortak soyadı yok: aynı adlı ama ayrı eserler (ör. iki farklı "Introduction")."""
    x, y = ({k for k in km.norm(z).split() if len(k) > 2} for z in (x, y))
    return bool(x and y and not x & y)


def teslim_puanlari(spaces) -> dict:
    """Kitaplıkların araştırma listelerinden {teslim edilen dosyanın SHA-256'sı: konu puanı}; listelere yazmaz."""
    puan = {}
    for yol in sorted(Path(spaces).resolve().glob("*/outputs/collecting/toplu/*.sqlite")):
        try:
            with closing(sqlite3.connect(f"{yol.as_uri()}?mode=ro", uri=True, timeout=10)) as c:
                for sha, p in c.execute("SELECT json_extract(veri, '$.sha256'), puan FROM eser WHERE durum='teslim'"):
                    if sha:
                        puan[sha] = max(p or 0, puan.get(sha, 0))
        except sqlite3.Error:
            continue        # okunamayan liste yalnızca sırayı etkiler
    return puan


class Liste:
    def __init__(self, yol):
        self.yol = Path(yol)
        self._kilit = threading.RLock()
        self._acik = None

    # ---- bağlantı: iş sürerken açık kalır; dışarıdan okuma kısa ömürlü bağlantı kullanır
    def _yeni(self):
        self.yol.parent.mkdir(parents=True, exist_ok=True)
        c = sqlite3.connect(str(self.yol), timeout=30, check_same_thread=False)
        c.execute("PRAGMA journal_mode=WAL")
        c.execute("PRAGMA synchronous=FULL")          # elektrik kesilse de yazılmış sonuç kalır
        c.executescript(_SEMA)
        return c

    def ac(self):
        with self._kilit:
            if self._acik is None:
                self._acik = self._yeni()

    def kapat(self):
        with self._kilit:
            if self._acik is not None:
                self._acik.close()
                self._acik = None

    @contextmanager
    def _bag(self):
        with self._kilit:
            c = self._acik or self._yeni()
            try:
                with c:
                    yield c
            finally:
                if c is not self._acik:
                    c.close()

    def var(self) -> bool:
        return self.yol.is_file()

    # ---- anahtar kelimeler ve sorgular
    def terim_ekle(self, adim, terimler) -> list:
        """Algılanan terimleri kuyruğa yazar → genişletilecek yeni terimlerin no'ları.

        Aynı adımda yineleneni atlar; başka adımda zaten geçen terim "tekrar" olur (yeniden genişletilmez, aranmaz).
        """
        out = []
        with self._bag() as c:
            var = {r[0] for r in c.execute("SELECT terim FROM terim WHERE adim=?", (adim,))}
            burada = {a for t in var for a in terim_anahtarlari(t)}
            for t in terimler:
                adlar = terim_anahtarlari(t)
                if not adlar or t in var or burada & set(adlar):
                    continue
                var.add(t)
                burada |= set(adlar)
                asil = c.execute(f"SELECT no FROM terim_ad WHERE k IN ({_soru(len(adlar))}) ORDER BY no", adlar).fetchone()
                no = c.execute("INSERT INTO terim(adim, terim, en, es, durum, asil) VALUES(?,?,'','[]',?,?)",
                               (adim, t, "tekrar" if asil else "ham", asil[0] if asil else None)).lastrowid
                c.executemany("INSERT OR IGNORE INTO terim_ad VALUES(?,?)", [(a, asil[0] if asil else no) for a in adlar])
                if not asil:
                    out.append(no)
        return out

    def ek_ekle(self, adim, ad, sorgular):
        """Bulunan eserlerden türetilen sorgular; her adımın kendi satırıdır, terim tekrarı sayılmaz."""
        with self._bag() as c:
            no = c.execute("INSERT INTO terim(adim, terim, en, es, durum) VALUES(?,?,'','[]','ek')", (adim, ad)).lastrowid
        self.terim_yaz(no, "", [], sorgular, "ek")

    def adim_cikar(self, adim) -> set:
        """Adımın terimlerini siler; başka adımda da geçen terim oraya devredilir → devralan adımlar."""
        devir = set()
        with self._bag() as c:
            for (no,) in c.execute("SELECT no FROM terim WHERE adim=? AND asil IS NULL", (adim,)).fetchall():
                r = c.execute("SELECT no, adim FROM terim WHERE asil=? AND adim<>? ORDER BY no", (no, adim)).fetchone()
                if r:
                    c.execute("DELETE FROM terim WHERE no=?", (r[0],))
                    c.execute("UPDATE terim SET adim=? WHERE no=?", (r[1], no))
                    devir.add(r[1])
                else:
                    c.execute("DELETE FROM terim_ad WHERE no=?", (no,))
                    c.execute("DELETE FROM terim_sorgu WHERE no=?", (no,))
            c.execute("DELETE FROM terim WHERE adim=?", (adim,))
        return devir

    def terim_yaz(self, no, en, es, sorgular, durum):
        """durum: tamam | basit (LLM'siz) | atla (araştırma konusu değil) | hata | ek (bulunanlardan türetildi)."""
        with self._bag() as c:
            c.execute("UPDATE terim SET en=?, es=?, durum=? WHERE no=?", (en, json.dumps(es, ensure_ascii=False), durum, no))
            c.execute("DELETE FROM terim_sorgu WHERE no=?", (no,))       # yeniden denenen terim eski sorgusunu bırakmaz
            c.executemany("INSERT OR IGNORE INTO terim_sorgu VALUES(?,?,?,?)",
                          [(no, i, s, sorgu_anahtari(s)) for i, s in enumerate(sorgular)])

    def terim_bekleyen(self) -> list:
        with self._bag() as c:
            return c.execute("SELECT no, adim, terim FROM terim WHERE durum IN ('ham','hata') ORDER BY no").fetchall()

    def terim_say(self, adim) -> dict:
        with self._bag() as c:
            d = dict(c.execute("SELECT durum, count(*) FROM terim WHERE adim=? AND durum<>'ek' GROUP BY durum", (adim,)))
            d["sorgu"] = c.execute("SELECT count(DISTINCT k) FROM terim_sorgu JOIN terim USING(no) WHERE adim=?",
                                   (adim,)).fetchone()[0]
        return d

    def sorgular(self, adim=None) -> list:
        """[(sorgu, adım)] tekrarsız; her terimden sırayla birer tane (yarıda kalırsa her terim aranmış olsun)."""
        kos, ar = ("WHERE t.adim=?", (adim,)) if adim else ("", ())
        with self._bag() as c:
            l = c.execute(f"SELECT q.k, q.s, t.adim FROM terim_sorgu q JOIN terim t USING(no) {kos} ORDER BY q.sira, t.no", ar).fetchall()
        out = {}
        for k, s, a in l:
            out.setdefault(k, (s, a))
        return list(out.values())

    def terimler(self, adim=None, ara="", sayfa=1, boy=SAYFA) -> dict:
        kos, ar = ["1"], []
        if adim:
            kos.append("adim=?")
            ar.append(adim)
        if ara:
            kos.append("(instr(lower(terim||' '||en||' '||es), ?) OR no IN (SELECT no FROM terim_sorgu WHERE instr(lower(s), ?)))")
            ar += [ara.lower()] * 2
        kos = " AND ".join(kos)
        with self._bag() as c:
            top = c.execute(f"SELECT count(*) FROM terim WHERE {kos}", ar).fetchone()[0]
            l = c.execute(f"SELECT no, adim, terim, en, es, durum, asil FROM terim WHERE {kos} ORDER BY no LIMIT ? OFFSET ?",
                          (*ar, boy, (max(1, sayfa) - 1) * boy)).fetchall()
            out = []
            for no, ad, t, en, es, durum, asil in l:
                asil_adim = None
                if asil:            # birleşen terim: çevirisi, sorguları ve bulunanları asıl terimindir
                    en, es, asil_adim = c.execute("SELECT en, es, adim FROM terim WHERE no=?", (asil,)).fetchone()
                ss = [r[0] for r in c.execute("SELECT s FROM terim_sorgu WHERE no=? ORDER BY sira", (asil or no,))]
                n = c.execute(f"""SELECT count(DISTINCT e.n) FROM terim_sorgu q JOIN bulan b ON b.s=q.k
                                  JOIN eser e ON e.n=b.n WHERE q.no=? AND e.durum IN ({_soru(len(LISTE))})""", (asil or no, *LISTE)).fetchone()[0]
                out.append({"no": asil or no, "asil_adim": asil_adim, "adim": ad, "terim": t, "en": en, "es": json.loads(es or "[]"), "durum": durum,
                            "sorgular": ss, "bulunan": n})
        return {"toplam": top, "sayfa": max(1, sayfa), "boy": boy, "kayitlar": out}

    # ---- arama sonuçları
    def sorulan(self, kaynak) -> dict:
        """Bu kaynakta cevabı alınmış sorgular: {anahtar: bulunan}."""
        with self._bag() as c:
            return dict(c.execute("SELECT s, sayi FROM sorulan WHERE kaynak=?", (kaynak,)))

    def ana_sorgular(self) -> dict:
        """{sorgu anahtarı: bağlı olduğu terimlerin kendi (genişletilmemiş) sorguları}."""
        out = {}
        with self._bag() as c:
            for k, ana in c.execute("SELECT q.k, a.k FROM terim_sorgu q JOIN terim t USING(no) JOIN terim_sorgu a ON a.no=q.no AND a.sira=0 "
                                    "WHERE t.durum<>'ek'"):
                out.setdefault(k, set()).add(ana)
        return out

    def yeniden_ele(self, kaynaklar, onceki) -> int:
        """Konu dışı sayılanlar, inmeyenler ve önceki sürümün seçtikleri yeniden puanlanır; `kaynaklar`daki boş aramalar yinelenir.

        Eklenen, kontrol bekleyen ve başka nedenle elenen eserlere dokunulmaz. → yeniden puanlanacak eser sayısı
        """
        with self._bag() as c:
            c.execute(f"DELETE FROM sorulan WHERE sayi=0 AND kaynak IN ({_soru(len(kaynaklar))})", list(kaynaklar))
            return c.execute("UPDATE eser SET durum='ham', puan=0, indir=0, veri=json_set(veri, '$.durum', 'ham', '$.puan', 0, '$.not', '') "
                             "WHERE (durum='elendi' AND json_extract(veri, '$.not')='Konu dışı') OR durum='elle' OR (durum='aday' AND puan>3) "
                             "OR (durum='aday' AND json_extract(veri, '$.sorgu') LIKE ?)", (onceki + " %",)).rowcount

    def kaynak_sayilari(self) -> dict:
        with self._bag() as c:
            return dict(c.execute("SELECT kaynak, sum(sayi) FROM sorulan GROUP BY kaynak"))

    def sonuc_yaz(self, kaynak, sorgu, adim, adaylar, kitaplik=()) -> int:
        """Bir sorgunun sonuçlarını sorguyla birlikte yazar → listeye yeni giren eser sayısı."""
        yeni, s = 0, sorgu_anahtari(sorgu)
        with self._bag() as c:
            c.execute("INSERT OR REPLACE INTO sorulan VALUES(?,?,?)", (kaynak, s, len(adaylar)))
            for a in adaylar:
                baslik = n = km.norm(a["eser"])
                if not n:
                    continue
                kim = _kimlikler(a)
                es = c.execute(f"SELECT n FROM eser_kimlik WHERE k IN ({_soru(len(kim))})", kim).fetchone()
                if es:
                    n = es[0]
                else:
                    # aynı adlı kayıtlar: yazarı uyan varsa odur; hepsi başka yazarınsa ayrı eserdir
                    ayni = c.execute("SELECT n, veri FROM eser WHERE n=? OR (n>? AND n<?) ORDER BY n",
                                     (n, n + " | ", n + " |~")).fetchall()
                    n = next((x for x, v in ayni if not _baska_yazar(json.loads(v).get("yazar"), a["yazar"])),
                             n + " | " + km.norm(a["yazar"])[:60] if ayni else n)
                c.executemany("INSERT OR IGNORE INTO eser_kimlik VALUES(?,?)", [(k, n) for k in kim])
                c.execute("INSERT OR IGNORE INTO bulan VALUES(?,?)", (s, n))
                r = c.execute("SELECT durum, kullanim, veri FROM eser WHERE n=?", (n,)).fetchone()
                if r is None:
                    a = {**a, "n": n, "sorgu": sorgu, "durum": "ham"}
                    if baslik in kitaplik:
                        a.update(durum="elendi", **{"not": "Kitaplıkta var"})
                    self._koy(c, n, adim, a)
                    yeni += 1
                elif r[0] in ("ham", "aday") and r[1] != "acik" and a["kullanim"] == "acik":
                    # aynı eserin açık lisanslı kopyası: adres ve lisans ondan alınır
                    v = json.loads(r[2])
                    v.update({k: a[k] for k in ("site", "url", "sayfa_url", "lisans", "kullanim", "izinli_hostlar") if k in a})
                    self._koy(c, n, None, v)
        return yeni

    @staticmethod
    def _koy(c, n, adim, a):
        indir = a["durum"] == "aday" and (a["kullanim"] == "acik" or (a["site"] in ARXIV and not a.get("lisans_bakildi")))
        ara = " ".join(str(a.get(k) or "") for k in ("eser", "yazar", "site")).lower()
        deger = (a["id"], a["durum"], int(a.get("puan") or 0), a["kullanim"], int(indir), ara, json.dumps(a, ensure_ascii=False))
        if adim is None:
            c.execute("UPDATE eser SET id=?, durum=?, puan=?, kullanim=?, indir=?, ara=?, veri=? WHERE n=?", (*deger, n))
        else:
            c.execute("INSERT INTO eser(id, durum, puan, kullanim, indir, ara, veri, n, adim) VALUES(?,?,?,?,?,?,?,?,?)",
                      (*deger, n, adim))

    def guncelle(self, eserler):
        with self._bag() as c:
            for a in eserler:
                self._koy(c, a.get("n") or km.norm(a["eser"]), None, a)

    def sifirla(self, kitaplik=()):
        """Yarıda kesilen indirmeler ve tarama sürerken inmeyenler yeniden sıraya girer; kitaplığa girmiş olan bir daha inmez."""
        self.guncelle([{**a, "durum": "teslim" if km.norm(a["eser"]) in kitaplik else "aday", "erken": False, "not": ""}
                       for a in self._sec("durum='indiriliyor' OR (durum='elle' AND json_extract(veri, '$.erken'))")])

    # ---- okuma
    def _sec(self, kos, ar=(), sinir=-1) -> list:
        with self._bag() as c:
            return [json.loads(r[0]) for r in c.execute(
                f"SELECT veri FROM eser WHERE {kos} ORDER BY puan DESC, kullanim<>'acik', rowid LIMIT ?", (*ar, sinir))]

    def ham(self, adim, sinir) -> list:
        return self._sec("adim=? AND durum='ham'", (adim,), sinir)

    def ham_adimlar(self) -> set:
        with self._bag() as c:
            return {r[0] for r in c.execute("SELECT DISTINCT adim FROM eser WHERE durum='ham'")}

    def indirilecek(self, adim, sinir) -> list:
        """Kendiliğinden inecek eserler, en uygunu önce; `adim` None ise bütün adımlardan."""
        kos, ar = ("adim=? AND ", (adim,)) if adim is not None else ("", ())
        return self._sec(kos + "durum='aday' AND indir=1", ar, sinir)

    def dogrudan(self, adim) -> list:
        """Doğrudan konudaki (puan 3) eserlerin adları; ikinci tur sorguları bunlardan türetilir."""
        return [a["eser"] for a in self._sec(f"adim=? AND puan>=3 AND durum IN ({_soru(len(LISTE))})", (adim, *LISTE))]

    def al(self, idler) -> list:
        idler, out = list(idler), []
        for i in range(0, len(idler), 500):
            p = idler[i:i + 500]
            out += self._sec(f"id IN ({_soru(len(p))})", p)
        return out

    def kontrol_bekleyen(self) -> list:
        return self._sec("durum='kontrol'")

    def onay_bekleyen(self) -> list:
        """Kullanıcı isterse toptan indirilecekler (dosyası inmiş "kontrol" kayıtları tek tek onaylanır)."""
        return self._sec("durum IN ('aday','elle')")

    def say(self, adim=None) -> dict:
        with self._bag() as c:
            return dict(c.execute("SELECT durum, count(*) FROM eser" + (" WHERE adim=?" if adim else "") + " GROUP BY durum",
                                  (adim,) if adim else ()))

    def say_adim(self) -> dict:
        out = {}
        with self._bag() as c:
            for a, d, n in c.execute("SELECT adim, durum, count(*) FROM eser GROUP BY adim, durum"):
                out.setdefault(a, {})[d] = n
        return out

    def sayfa(self, durum="", adim="", ara="", terim=None, sayfa=1, boy=SAYFA) -> dict:
        """Süzülmüş liste; durum boşsa konuya uyan bütün eserler."""
        durumlar = (durum,) if durum else LISTE
        kos, ar = [], []
        if adim:
            kos.append("adim=?")
            ar.append(adim)
        if ara:
            kos.append("instr(ara, ?)")
            ar.append(ara.lower())
        if terim:
            kos.append("n IN (SELECT b.n FROM terim_sorgu q JOIN bulan b ON b.s=q.k WHERE q.no=?)")
            ar.append(int(terim))
        ortak = " AND ".join(kos) or "1"
        with self._bag() as c:
            sayilar = dict(c.execute(f"SELECT durum, count(*) FROM eser WHERE {ortak} GROUP BY durum", ar))
            l = c.execute(f"""SELECT veri, adim FROM eser WHERE {ortak} AND durum IN ({_soru(len(durumlar))})
                              ORDER BY puan DESC, kullanim<>'acik', rowid LIMIT ? OFFSET ?""",
                          (*ar, *durumlar, boy, (max(1, sayfa) - 1) * boy)).fetchall()
        kayit = [{**{k: v.get(k) for k in ("id", "eser", "yazar", "yil", "site", "sayfa_url", "lisans", "kullanim", "durum",
                                           "not", "puan")}, "adim": a} for v, a in ((json.loads(x), a) for x, a in l)]
        return {"toplam": sum(sayilar.get(d, 0) for d in durumlar), "sayfa": max(1, sayfa), "boy": boy,
                "sayilar": sayilar, "kayitlar": kayit}

    def csv(self, adim_adlari, durum_adlari) -> bytes:
        """Konuya uyan bütün eserler; Türkçe Excel'in açtığı biçimde (noktalı virgül, UTF-8 BOM)."""
        def h(x):
            x = " ".join(str(x if x is not None else "").split())
            return "'" + x if x[:1] in "=+-@" else x        # hücre formül olarak çalışmasın
        f = io.StringIO()
        w = csv.writer(f, delimiter=";", lineterminator="\r\n")
        w.writerow(["Adım", "Eser", "Yazar", "Yıl", "Kaynak", "Lisans", "Durum", "Uygunluk", "Adres", "Anahtar kelimeler"])
        with self._bag() as c:
            gecen = {}
            for n, t in c.execute("""SELECT DISTINCT b.n, t.terim FROM bulan b JOIN terim_sorgu q ON q.k=b.s
                                     JOIN terim t USING(no) ORDER BY t.no"""):
                gecen.setdefault(n, []).append(t)
            for n, a, v in c.execute(f"""SELECT n, adim, veri FROM eser WHERE durum IN ({_soru(len(LISTE))})
                                         ORDER BY CAST(adim AS INTEGER), puan DESC, rowid""", LISTE):
                v = json.loads(v)
                w.writerow([h(x) for x in (adim_adlari.get(a, a), v["eser"], v.get("yazar"), v.get("yil"), v["site"], v.get("lisans"),
                                           durum_adlari.get(v["durum"], v["durum"]),
                                           "doğrudan" if (v.get("puan") or 0) >= 3 else "ilgili", v.get("sayfa_url"),
                                           ", ".join(gecen.get(n, [])[:12]))])
        return ("\ufeff" + f.getvalue()).encode("utf-8")

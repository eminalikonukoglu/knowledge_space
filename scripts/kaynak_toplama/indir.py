# -*- coding: utf-8 -*-
"""Güvenli indirme ve gelen/ teslimi (plan §8).

- Yalnız HTTPS, yalnız kara listede olmayan ve özel/loopback IP'ye çökmeyen hostlar.
- Yönlendirmeler elle izlenir (en fazla 5) ve her hedef yeniden denetlenir.
- .part + Range sürdürme; 403/401/451'de tekrar yok; 408/425/429/5xx'te sınırlı retry.
- Sihirli bayt + ayrıştırıcı doğrulaması; SHA-256; PDF metin parmak izi Jaccard ≥ 0,9 kopya.
- JATS/TEI XML → temiz Markdown olarak gelen/<id>.md; ham XML iş klasöründeki ham/ altına.
- Atomik teslim (os.replace); red → gelen/_red/<id>__<neden>.<uzantı>; silme yok.
"""
from __future__ import annotations

import hashlib
import ipaddress
import os
import shutil
import socket
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path

import kaynak_veri as kv
from . import kara_liste, politika
from .ayarlar import Ayarlar, maskele, maskele_metin
from .http import HostKapisi, ssl_baglami
from .jats import XmlHatasi, md_uret
from .kayit import Kayit, yil_bul

BICIM_ONCELIK = {"pdf": 0, "xml-jats": 1, "xml-tei": 1, "epub": 2, "txt": 3}
UZANTI = {"pdf": "pdf", "epub": "epub", "txt": "txt", "md": "md", "xml": "xml"}
_YENIDEN_DENENEN = {408, 425, 429, 500, 502, 503, 504}
_ELLE = {401, 403, 451}
_KALICI = {400, 404, 405, 410, 422}
_YONLENDIRME = {301, 302, 303, 307, 308}
_MAKS_YONLENDIRME = 5
_EPUB_MAKS_ACIK = 500 * 1024 * 1024
_EPUB_MAKS_UYE = 5000
_EPUB_MAKS_ORAN = 100.0


class _Yonlendirmesiz(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: D401
        return None  # yönlendirmeyi elle yönet


def sha256_dosya(yol: Path) -> str:
    h = hashlib.sha256()
    with open(yol, "rb") as f:
        for parca in iter(lambda: f.read(1 << 20), b""):
            h.update(parca)
    return h.hexdigest()


def _host_ip_guvenli(host: str, ayarlar: Ayarlar) -> tuple[bool, str | None]:
    h = (host or "").strip().lower().strip("[]")
    if not h:
        return False, "host-yok"
    if ayarlar.yerel_test_izin and h in ("127.0.0.1", "localhost", "::1"):
        return True, None
    try:
        bilgiler = socket.getaddrinfo(h, None, proto=socket.IPPROTO_TCP)
    except OSError:
        return False, "ad-cikarilamadi"
    if not bilgiler:
        return False, "ad-cikarilamadi"
    for bilgi in bilgiler:
        try:
            ip = ipaddress.ip_address(bilgi[4][0])
        except ValueError:
            return False, "ip-gecersiz"
        if (ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_multicast or ip.is_reserved
                or ip.is_unspecified or not ip.is_global):
            return False, "ozel-ip"
    return True, None


def url_guvenli(url: str, ayarlar: Ayarlar, ek_kara_liste=None) -> tuple[bool, str | None]:
    """(güvenli mi, neden). https zorunlu, kara liste + SSRF denetimi."""
    try:
        p = urllib.parse.urlsplit(str(url or "").strip())
    except Exception:
        return False, "url-gecersiz"
    if p.scheme.lower() != "https":
        return False, "http-desteklenmiyor" if p.scheme.lower() == "http" else "url-gecersiz"
    host = (p.hostname or "").lower()
    if not host:
        return False, "host-yok"
    yasak, _desen = kara_liste.host_yasakli_mi(host, ek_kara_liste)
    if yasak:
        return False, "politika-disi-alan-adi"
    return _host_ip_guvenli(host, ayarlar)


def _epub_dogrula(part: Path) -> tuple[bool, str | None]:
    try:
        if part.stat().st_size < 4:
            return False, "epub-bozuk"
        with open(part, "rb") as f:
            if f.read(2) != b"PK":
                return False, "epub-bozuk"
        with zipfile.ZipFile(part) as z:
            adlar = z.namelist()
            if len(adlar) > _EPUB_MAKS_UYE:
                return False, "epub-zip-bomb"
            if "META-INF/container.xml" not in adlar:
                return False, "epub-bozuk"
            toplam = 0
            for bilgi in z.infolist():
                toplam += max(0, bilgi.file_size)
                if toplam > _EPUB_MAKS_ACIK:
                    return False, "epub-zip-bomb"
                if bilgi.compress_size > 0 and bilgi.file_size / bilgi.compress_size > _EPUB_MAKS_ORAN and bilgi.file_size > 1024 * 1024:
                    return False, "epub-zip-bomb"
                if bilgi.compress_size == 0 and bilgi.file_size > 1024 * 1024:
                    return False, "epub-zip-bomb"
        return True, None
    except zipfile.BadZipFile:
        return False, "epub-bozuk"
    except OSError:
        return False, "epub-bozuk"


def _xml_dogrula(part: Path) -> tuple[bool, str | None, str | None]:
    try:
        veri = part.read_bytes()
    except OSError:
        return False, "xml-bozuk", None
    try:
        md = md_uret(veri, None)
    except XmlHatasi:
        return False, "xml-bozuk", None
    except Exception:
        return False, "xml-bozuk", None
    if not md or len(md.strip()) < 40:
        return False, "xml-bozuk", None
    return True, None, md


def _txt_dogrula(part: Path) -> tuple[bool, str | None]:
    try:
        veri = part.read_bytes()
    except OSError:
        return False, "metin-degil"
    if not veri.strip():
        return False, "bos"
    try:
        metin = veri.decode("utf-8-sig")
    except UnicodeDecodeError:
        return False, "metin-degil"
    bas = metin[:800].lower()
    if "<!doctype html" in bas or "<html" in bas:
        return False, "metin-degil"
    return True, None


def _baslik_uyumu(baslik: str, metin: str) -> bool:
    """PDF ilk sayfalardaki metinle başlık uyumu (bilgi amaçlı; zorunlu değil)."""
    if not baslik or not metin:
        return False
    try:
        kume = kv.kelime_kumesi(metin)
        tam = " ".join(kv.norm_tokenler(baslik))
        if tam and tam in " ".join(kv.norm_tokenler(metin)):
            return True
        ayirt = [t for t in kv.norm_tokenler(baslik) if len(t) > 2]
        if not ayirt:
            return False
        return sum(1 for t in ayirt if t in kume) / len(ayirt) >= 0.5
    except Exception:
        return False


class GuvenliIndirici:
    """Bir iş boyunca yeniden kullanılan indirici (host kapısı, kopya önbelleği)."""

    def __init__(self, ayarlar: Ayarlar, gelen_dir: Path | str | None = None, ham_dir: Path | str | None = None,
                 kisisel_dahil: bool = True, uyku=time.sleep, deneme: int = 3, zaman_asimi: int = 45,
                 kimlik_zorunlu: bool = False, ek_kara_liste=None, kapilar: HostKapisi | None = None,
                 yerel_test_izin: bool | None = None, url_denetci=None, acici=None):
        self.ayarlar = ayarlar
        if yerel_test_izin is not None:
            self.ayarlar = ayarlar.ile(yerel_test_izin=yerel_test_izin)
        self._acici = acici  # test enjeksiyonu; üretimde None → HTTPS + certifi + yönlendirmesiz opener
        self.gelen_dir = Path(gelen_dir or ayarlar.gelen_dir)
        self.gelen_dir.mkdir(parents=True, exist_ok=True)
        self.red_dir = self.gelen_dir / "_red"
        self.ham_dir = Path(ham_dir) if ham_dir else None
        self.kisisel_dahil = kisisel_dahil
        self._uyku = uyku
        self.deneme = max(1, int(deneme))
        self.zaman_asimi = int(zaman_asimi)
        self.kimlik_zorunlu = bool(kimlik_zorunlu)
        self.ek_kara_liste = ek_kara_liste
        self.url_denetci = url_denetci or (lambda u: url_guvenli(u, self.ayarlar, self.ek_kara_liste))
        self._kapilar = kapilar or HostKapisi(2)
        self._envanter_sha: dict[str, str] | None = None
        self._parmak_izleri: dict[str, frozenset] | None = None

    # ---- mevcut gelen envanteri (kopya denetimi)
    def _envanter(self):
        if self._envanter_sha is not None:
            return
        self._envanter_sha = {}
        self._parmak_izleri = {}
        try:
            dosyalar = sorted(p for p in self.gelen_dir.iterdir()
                              if p.is_file() and p.suffix.lower() in (".pdf", ".epub", ".txt", ".md")
                              and not p.name.startswith("_"))
        except OSError:
            dosyalar = []
        for p in dosyalar[:500]:
            try:
                self._envanter_sha[p.stem.lower()] = sha256_dosya(p)
            except OSError:
                pass

    def _pdf_parmak_izleri(self) -> dict[str, frozenset]:
        self._envanter()
        if self._parmak_izleri:
            return self._parmak_izleri
        for p in sorted(self.gelen_dir.glob("*.pdf"))[:300]:
            try:
                bilgi = kv.pdf_bilgi(p)
                self._parmak_izleri[p.stem.lower()] = bilgi["parmak_izi"]
            except Exception:
                continue
        return self._parmak_izleri

    def _kopya_bul(self, sha: str, pdf_parmak=None, kendi_id: str | None = None) -> tuple[str, str] | None:
        """(diğer_id, gerekçe) veya None. kendi_id: hedef dosyanın kendisi kopya sayılmaz."""
        self._envanter()
        kendi = (kendi_id or "").lower()
        for diger, s in (self._envanter_sha or {}).items():
            if diger == kendi:
                continue
            if s and s == sha:
                return diger, "sha256 ayni"
        if pdf_parmak:
            for diger, iz in self._pdf_parmak_izleri().items():
                if diger == kendi:
                    continue
                j = kv.jaccard(pdf_parmak, iz)
                if j >= 0.9:
                    return diger, f"metin Jaccard={j:.2f}"
        return None

    def _kaydet_envanter(self, stem: str, sha: str, pdf_parmak=None):
        self._envanter()
        (self._envanter_sha or {})[stem.lower()] = sha
        if pdf_parmak and self._parmak_izleri is not None:
            self._parmak_izleri[stem.lower()] = pdf_parmak

    # ---- _red
    def _red_yolu(self, kayit_id: str, neden: str, uzanti: str) -> Path:
        self.red_dir.mkdir(parents=True, exist_ok=True)
        kok = f"{kayit_id}__{neden}"
        aday = self.red_dir / f"{kok}.{uzanti}"
        n = 2
        while aday.exists():
            aday = self.red_dir / f"{kok}-{n}.{uzanti}"
            n += 1
        return aday

    def _reddet(self, part: Path, kayit: Kayit, neden: str, uzanti: str) -> str | None:
        if not part.exists():
            return None
        hedef = self._red_yolu(kayit.id or "kayit", neden, uzanti)
        try:
            os.replace(part, hedef)
            return str(hedef)
        except OSError:
            try:
                shutil.move(str(part), str(hedef))
                return str(hedef)
            except OSError:
                return None

    # ---- aday sıralama
    def adaylari_sirala(self, kayit: Kayit) -> list[dict]:
        adaylar = [f for f in (kayit.dosyalar or [])
                   if f.get("url") and f.get("bicim") in BICIM_ONCELIK and f.get("acik") is True]
        return sorted(adaylar, key=lambda f: BICIM_ONCELIK.get(f.get("bicim"), 9))

    # ---- tek aday indirme denemesi
    def _indir_ve_dogrula(self, kayit: Kayit, aday: dict) -> dict:
        bicim = aday.get("bicim")
        url = str(aday.get("url") or "")
        if aday.get("auth") == "openalex":
            key = self.ayarlar.openalex_key
            if not key:
                return {"durum": "planlandi", "neden": "anahtar-yok", "not": "OPENALEX_API_KEY yok"}
            try:
                u = urllib.parse.urlsplit(url)
                qs = urllib.parse.parse_qsl(u.query, keep_blank_values=True)
                qs = [(k, v) for k, v in qs if k != "api_key"] + [("api_key", key)]
                url = urllib.parse.urlunsplit((u.scheme, u.netloc, u.path, urllib.parse.urlencode(qs), u.fragment))
            except Exception:
                return {"durum": "basarisiz", "neden": "url-gecersiz", "not": "OpenAlex içerik URL'si geçersiz"}
        guvenli, neden = self.url_denetci(url)
        if not guvenli:
            if neden == "politika-disi-alan-adi":
                return {"durum": "planlandi", "neden": neden, "not": "kara liste: istek atılmadı"}
            if neden == "http-desteklenmiyor":
                return {"durum": "elle", "neden": "http-desteklenmiyor", "not": "http adresi otomatik indirilmez (elle)"}
            return {"durum": "basarisiz", "neden": neden or "url-guvenli-degil", "not": "adres güvenlik denetimi"}
        part = self.gelen_dir / f"{kayit.id}.part"
        ok, durum, notu, son_url, _bayt = self._akis_indir(url, part, bicim, aday.get("auth"))
        if ok:
            son_host = (urllib.parse.urlsplit(son_url).hostname or "")
            if kara_liste.host_yasakli_mi(son_host, self.ek_kara_liste)[0]:
                self._reddet(part, kayit, "politika-disi-alan-adi", UZANTI.get(bicim, "bin"))
                return {"durum": "planlandi", "neden": "politika-disi-alan-adi", "not": "yönlendirme kara listeye gitti"}
        if not ok:
            if durum == "politika-disi-alan-adi":
                return {"durum": "planlandi", "neden": "politika-disi-alan-adi", "not": "yönlendirme kara listeye gitti"}
            kod = int(durum) if str(durum).isdigit() else None
            if kod in _ELLE:
                return {"durum": "elle", "neden": str(kod), "not": f"HTTP {kod} (elle; zorlanmadı, tekrar denenmedi)"}
            if durum == "boyut":
                return {"durum": "basarisiz", "neden": "boyut", "not": notu or "boyut sınırı aşıldı"}
            return {"durum": "basarisiz", "neden": str(durum) if durum not in (None, "ag-hatasi") else "zaman-asimi",
                    "not": notu or "indirilemedi"}

        # ---- doğrulama
        uzanti = UZANTI.get(bicim, "bin")
        bilgi: dict = {}
        md_metin: str | None = None
        if bicim == "pdf":
            try:
                with open(part, "rb") as f:
                    bas = f.read(1024)
            except OSError:
                bas = b""
            if b"%PDF-" not in bas:
                red = self._reddet(part, kayit, "pdf-degil", "pdf")
                return {"durum": "basarisiz", "neden": "pdf-degil", "red_yolu": red, "not": "içerik PDF değil"}
            try:
                bilgi = kv.pdf_bilgi(part)
            except Exception:
                red = self._reddet(part, kayit, "pdf-bozuk", "pdf")
                return {"durum": "basarisiz", "neden": "pdf-bozuk", "red_yolu": red, "not": "PDF açılamadı"}
            if not bilgi.get("sayfa"):
                red = self._reddet(part, kayit, "pdf-bozuk", "pdf")
                return {"durum": "basarisiz", "neden": "pdf-bozuk", "red_yolu": red, "not": "PDF sayfası yok"}
            bilgi["kimlik_uyumu"] = _baslik_uyumu(kayit.baslik, bilgi.get("ilk8") or "")
            if self.kimlik_zorunlu and not bilgi["kimlik_uyumu"]:
                red = self._reddet(part, kayit, "kimlik-uyumsuz", "pdf")
                return {"durum": "basarisiz", "neden": "kimlik-uyumsuz", "red_yolu": red,
                        "not": "PDF içeriği başlıkla uyuşmuyor (kimlik zorunlu)"}
        elif bicim == "epub":
            ok_e, neden_e = _epub_dogrula(part)
            if not ok_e:
                red = self._reddet(part, kayit, neden_e or "epub-bozuk", "epub")
                return {"durum": "basarisiz", "neden": neden_e or "epub-bozuk", "red_yolu": red, "not": "EPUB doğrulanamadı"}
        elif bicim in ("xml-jats", "xml-tei"):
            ok_x, neden_x, md_metin = _xml_dogrula(part)
            if not ok_x:
                red = self._reddet(part, kayit, neden_x or "xml-bozuk", "xml")
                return {"durum": "basarisiz", "neden": neden_x or "xml-bozuk", "red_yolu": red, "not": "XML doğrulanamadı"}
        elif bicim == "txt":
            ok_t, neden_t = _txt_dogrula(part)
            if not ok_t:
                red = self._reddet(part, kayit, neden_t or "metin-degil", "txt")
                return {"durum": "basarisiz", "neden": neden_t or "metin-degil", "red_yolu": red, "not": "metin doğrulanamadı"}
        else:
            self._reddet(part, kayit, "bicim-desteklenmiyor", "bin")
            return {"durum": "basarisiz", "neden": "bicim-desteklenmiyor", "not": "biçim desteklenmiyor"}

        # ---- kopya denetimi
        sha = sha256_dosya(part)
        pdf_parmak = bilgi.get("parmak_izi") if bicim == "pdf" else None
        kopya = self._kopya_bul(sha, pdf_parmak, kayit.id)
        if kopya:
            diger, gerekce = kopya
            red = self._reddet(part, kayit, f"kopya-{diger}"[:80], uzanti)
            return {"durum": "kopya", "neden": "kopya", "red_yolu": red, "not": f"kopya: {diger} ({gerekce})"}

        # ---- teslim
        if bicim in ("xml-jats", "xml-tei") and md_metin is not None:
            teslim_id = kayit.id
            hedef = self.gelen_dir / f"{teslim_id}.md"
            ham_sha = sha
            md_gec = self.gelen_dir / f"{teslim_id}.md.part"
            md_gec.write_bytes(md_metin.encode("utf-8"))
            if self.ham_dir is not None:
                self.ham_dir.mkdir(parents=True, exist_ok=True)
                try:
                    os.replace(part, self.ham_dir / f"{teslim_id}.xml")
                except OSError:
                    shutil.copyfile(part, self.ham_dir / f"{teslim_id}.xml")
                    try:
                        part.unlink()
                    except OSError:
                        pass
            else:
                try:
                    part.unlink()
                except OSError:
                    pass
            part = md_gec
            teslim_bicim = "md"
            ek_bilgi = {"sayfa": None, "ham_sha256": ham_sha}
        else:
            hedef = self.gelen_dir / f"{kayit.id}.{uzanti}"
            teslim_bicim = bicim
            ek_bilgi = {"sayfa": bilgi.get("sayfa") if bicim == "pdf" else None}

        if hedef.exists():
            try:
                mevcut_sha = sha256_dosya(hedef)
            except OSError:
                mevcut_sha = ""
            if mevcut_sha == sha:
                try:
                    part.unlink()
                except OSError:
                    pass
                return {"durum": "mevcut", "neden": None, "dosya_adi": hedef.name, "sha256": sha,
                        "boyut": hedef.stat().st_size, "bicim": teslim_bicim,
                        "kaynak_url": maskele(url), "sayfa": ek_bilgi.get("sayfa"), "not": "mevcut dosya aynı (SHA uyumlu)"}
            # farklı içerik: mevcut dosya korunur, yeni dosya _red'e çakışma olarak gider
            red = self._reddet(part, kayit, f"cakisma-{sha[:8]}", hedef.suffix.lstrip(".") or uzanti)
            return {"durum": "kopya", "neden": "cakisma", "red_yolu": red,
                    "not": f"çakışma: gelen/{hedef.name} farklı içerikle zaten var"}

        try:
            os.replace(part, hedef)
        except OSError as e:
            return {"durum": "basarisiz", "neden": "yazilamadi", "not": f"dosya taşınamadı: {e}"}
        boyut = hedef.stat().st_size
        self._kaydet_envanter(kayit.id, sha, pdf_parmak)
        return {"durum": "dogrulandi", "neden": None, "dosya_adi": hedef.name, "sha256": sha, "boyut": boyut,
                "bicim": teslim_bicim, "kaynak_bicim": bicim, "kaynak_url": maskele(url),
                "sayfa": ek_bilgi.get("sayfa"), "kimlik_uyumu": bilgi.get("kimlik_uyumu"),
                "not": "indirildi ve doğrulandı" + (" (kimlik uyumu)" if bilgi.get("kimlik_uyumu") else "")}

    # ---- akışlı indirme (Range/.part, elle yönlendirme, retry)
    def _akis_indir(self, url: str, part: Path, bicim: str, auth: str | None):
        maks = self.ayarlar.max_bayt("pdf" if bicim == "pdf" else "diger")
        acici = self._acici or urllib.request.build_opener(
            _Yonlendirmesiz(), urllib.request.HTTPSHandler(context=ssl_baglami()))
        son_hata = (None, "ag-hatasi", "indirilemedi", None, 0)
        deneme = 0
        while deneme < self.deneme:
            deneme += 1
            mevcut = part.stat().st_size if part.exists() else 0
            istek_url = url
            yonlendirme = 0
            try:
                while True:
                    basliklar = {"User-Agent": self.ayarlar.user_agent(), "Accept": "*/*", "Accept-Encoding": "identity"}
                    if mevcut > 0:
                        basliklar["Range"] = f"bytes={mevcut}-"
                    istek = urllib.request.Request(istek_url, headers=basliklar, method="GET")
                    host = (urllib.parse.urlsplit(istek_url).hostname or "").lower()
                    kapi = self._kapilar.al(host)
                    try:
                        with kapi:
                            yanit = acici.open(istek, timeout=self.zaman_asimi)
                    except urllib.error.HTTPError as e:
                        kod = int(e.code)
                        if kod in _YONLENDIRME and e.headers.get("location"):
                            yeni = urllib.parse.urljoin(istek_url, e.headers.get("location"))
                            guvenli, neden = self.url_denetci(yeni)
                            if not guvenli:
                                return (False, neden or "url-guvenli-degil",
                                        f"yönlendirme güvenli değil: {neden}", yeni, mevcut)
                            yonlendirme += 1
                            if yonlendirme > _MAKS_YONLENDIRME:
                                return (False, "yonlendirme", "çok fazla yönlendirme", yeni, mevcut)
                            istek_url = yeni
                            continue
                        if kod == 416 and mevcut > 0:
                            try:
                                part.unlink()
                            except OSError:
                                pass
                            mevcut = 0
                            continue
                        retry_after = e.headers.get("retry-after") if e.headers else None
                        try:
                            e.close()
                        except Exception:
                            pass
                        if kod in _YENIDEN_DENENEN and deneme < self.deneme:
                            self._uyku(self._bekle(deneme, retry_after))
                            break  # dış döngüde yeni deneme
                        return (False, str(kod), f"HTTP {kod}", istek_url, mevcut)
                    except (urllib.error.URLError, TimeoutError, socket.timeout, ssl.SSLError, OSError) as e:
                        if deneme < self.deneme:
                            self._uyku(self._bekle(deneme, None))
                            break
                        return (False, "ag-hatasi", maskele_metin(f"bağlantı/zaman aşımı: {getattr(e, 'reason', e)}"),
                                istek_url, mevcut)
                    # 2xx yanıt
                    with yanit:
                        kod = int(getattr(yanit, "status", 200) or 200)
                        if kod == 206 and mevcut > 0:
                            cr = yanit.headers.get("Content-Range") or ""
                            if not cr.startswith(f"bytes {mevcut}-"):
                                try:
                                    part.unlink()
                                except OSError:
                                    pass
                                mevcut = 0
                                continue
                            mod = "ab"
                        elif kod == 200:
                            mevcut = 0
                            mod = "wb"
                        else:
                            return (False, str(kod), f"beklenmeyen HTTP {kod}", istek_url, mevcut)
                        toplam_yazilan = mevcut
                        try:
                            with open(part, mod) as f:
                                while True:
                                    parca = yanit.read(64 * 1024)
                                    if not parca:
                                        break
                                    toplam_yazilan += len(parca)
                                    if toplam_yazilan > maks:
                                        f.close()
                                        try:
                                            part.unlink()
                                        except OSError:
                                            pass
                                        return (False, "boyut", f"dosya boyut sınırı aşıldı ({maks} bayt)", yanit.geturl() or istek_url, 0)
                                    f.write(parca)
                                f.flush()
                        except (TimeoutError, socket.timeout, ssl.SSLError, OSError) as e:
                            if deneme < self.deneme:
                                self._uyku(self._bekle(deneme, None))
                                break
                            return (False, "aktarim", maskele_metin(f"aktarım koptu: {getattr(e, 'reason', e)}"),
                                    yanit.geturl() or istek_url, toplam_yazilan)
                        if toplam_yazilan == 0:
                            return (False, "bos", "boş yanıt", yanit.geturl() or istek_url, 0)
                        return (True, 200, "", yanit.geturl() or istek_url, toplam_yazilan)
            except Exception as e:  # beklenmeyen ağ hatası
                son_hata = (False, "ag-hatasi", maskele_metin(f"{type(e).__name__}: {e}"), istek_url, mevcut)
                if deneme < self.deneme:
                    self._uyku(self._bekle(deneme, None))
                    continue
                return son_hata
        return son_hata

    @staticmethod
    def _bekle(deneme: int, retry_after) -> float:
        if retry_after:
            try:
                return min(60.0, max(0.0, float(retry_after)))
            except ValueError:
                pass
        return min(10.0, 0.8 * deneme + 0.1)

    # ---- dışa açık: kayıt indir
    def indir_kayit(self, kayit: Kayit) -> dict:
        ind, neden = politika.indirilebilir_mi(kayit, self.kisisel_dahil)
        if not ind:
            return {"durum": "planlandi", "neden": neden or "lisans-bilinmiyor", "not": "politika indirmeye izin vermiyor"}
        adaylar = self.adaylari_sirala(kayit)
        if not adaylar:
            return {"durum": "planlandi", "neden": "dosya-yok", "not": "indirilebilir açık dosya adayı yok"}
        son: dict = {"durum": "basarisiz", "neden": "dosya-yok", "not": "denenen aday kalmadı"}
        for aday in adaylar:
            if not (kayit.id and kv.ID_DESENI.match(kayit.id)):
                return {"durum": "basarisiz", "neden": "kimlik-gecersiz", "not": "kayıt id'si dosya adı için geçersiz"}
            son = self._indir_ve_dogrula(kayit, aday)
            if son.get("durum") in ("dogrulandi", "mevcut"):
                return son
            if son.get("durum") == "elle" and son.get("neden") == "http-desteklenmiyor":
                continue  # başka aday (https) denenebilir
            if son.get("neden") == "politika-disi-alan-adi":
                return son
        return son

# -*- coding: utf-8 -*-
"""KOVAN — gizlilik tarayıcısı: gizli değer redaksiyonu + dosya ön denetimi (P0-4).

Yalnız stdlib kullanır. İki ana iş:
  1. Metindeki gizli değerleri (özel anahtar bloğu, AWS/OpenAI/GitHub/Slack/Google
     token'ları, JWT, URL kredensı, parola/token atamaları; isteğe bağlı IBAN/TCKN)
     `[REDACTED:<TUR>]` ile değiştirir. Ham değer bulguda, raporda veya stdout'ta
     ASLA yer almaz.
  2. Dosya adı reddi (`.env`, `id_rsa`, `*.pem` ...) ve dosya ön denetimi
     (şifreli/eski OLE, bozuk zip, zip-bomb, makro, harici formül, HTML script).

Kullanım:
  python scripts/gizlilik_tara.py <space> --tara <dosya>... [--pii]
  python scripts/gizlilik_tara.py <space> --kuru-kosu [--pii]

`--kuru-kosu` space içindeki `cleaned/` + `sources/raw/` metinlerini tarar, HİÇBİR
ŞEY YAZMAZ; stdout'a özet ve en fazla 10 örnek (`dosya:satir: TUR`) basar.
"""
from __future__ import annotations

import argparse
import csv
import re
import sys
import zipfile
from datetime import datetime
from pathlib import Path

# ---------------------------------------------------------------- sabitler
REDACTED_KALIBI = "[REDACTED:{}]"

#: Rapordaki sabit sütunlar (değer sütunu YOKTUR).
RAPOR_BASLIK = ["file", "slug", "tur", "satir", "adet", "at"]
RAPOR_ADI = "gizlilik_raporu.csv"

#: Zip tabanlı sayılan uzantılar (bozuk zip tespiti için).
ZIP_UZANTILARI = {
    ".zip", ".xlsx", ".xlsm", ".xltx", ".docx", ".dotx", ".pptx", ".potx",
    ".epub", ".odt", ".ods", ".odp", ".jar", ".apk",
}

#: Kuru koşuda taranacak metin uzantıları (ikili dosyalar atlanır).
METIN_UZANTILARI = {
    ".md", ".txt", ".json", ".jsonl", ".tsv", ".csv", ".py", ".html", ".htm",
    ".xml", ".yaml", ".yml", ".ini", ".cfg", ".log", ".rst", ".tex",
}

#: Harici formül / komut göstergeleri (`<f>` içeriğinde, büyük/küçük harf duyarsız).
HARICI_FORMUL_RE = re.compile(r"(?:WEBSERVICE\s*\(|DDE|CALL\s*\(|EXEC\s*\()", re.IGNORECASE)
FORMUL_RE = re.compile(r"<f\b[^>]*>(.*?)</f>", re.DOTALL | re.IGNORECASE)

#: XML'den ilk okunacak bayt (zip-bomb koruması: sınırsız açma yok).
XML_OKUMA_SINIRI = 3 * 1024 * 1024


# ---------------------------------------------------------------- istisnalar
def _istisna(deger: str) -> bool:
    """Örnek/şablon/hash değerleri eşleşme sayılmaz.

    - `example`, `changeme`, `placeholder`, `xxx` içerenler
    - `<...>` ve `${...}` şablonları
    - `os.environ`, `getenv` ifadeleri
    - saf hex hash (çift uzunlukta, >= 32 hex; örn. sha256 64 hex)
    - zaten `[REDACTED:...]` ile değiştirilmiş değerler (idempotentlik)
    """
    v = (deger or "").strip().strip("\"'`").casefold()
    if not v:
        return True
    if "[redacted:" in v:
        return True
    if v.startswith("<") and v.endswith(">"):
        return True
    if "${" in v:
        return True
    if "os.environ" in v or "getenv" in v:
        return True
    for kelime in ("example", "changeme", "placeholder", "xxx"):
        if kelime in v:
            return True
    if len(v) >= 32 and len(v) % 2 == 0 and re.fullmatch(r"[0-9a-f]+", v):
        return True
    return False


def _satir_no(metin: str, pos: int) -> int:
    """1-tabanlı satır numarası."""
    return metin.count("\n", 0, pos) + 1


def _kayit_ekle(kayitlar: dict, tur: str, satir: int, pos: int, adet: int = 1) -> None:
    anahtar = (tur, satir)
    if anahtar in kayitlar:
        kayitlar[anahtar]["adet"] += adet
    else:
        kayitlar[anahtar] = {"tur": tur, "adet": adet, "satir": satir, "_pos": pos}


# ---------------------------------------------------------------- desen kuralları
#: Token/desen kuralları: (TUR, derlenmiş desen). Değerin tamamı `[REDACTED:<TUR>]` olur.
TOKEN_KURALLARI = [
    ("PRIVATE_KEY", re.compile(
        r"-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z ]*PRIVATE KEY-----")),
    ("AWS_AKIA", re.compile(r"AKIA[0-9A-Z]{16}")),
    # `task-...` gibi kelime içi yanlış eşleşmeyi önlemek için sol sınır.
    ("OPENAI_SK", re.compile(r"(?<![A-Za-z0-9_])sk-[A-Za-z0-9_-]{20,}")),
    ("GITHUB", re.compile(r"(?:gh[pousr]_[A-Za-z0-9_]{20,}|github_pat_[A-Za-z0-9_]{20,})")),
    ("SLACK", re.compile(r"xox[baprs]-[A-Za-z0-9-]{10,}")),
    ("GOOGLE_API", re.compile(r"AIza[0-9A-Za-z_-]{35}")),
    ("JWT", re.compile(r"eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}")),
]

#: URL kredensı: `://kullanici:parola@` -> yalnız parola kısmı değişir.
URL_KREDENS_DESEN = re.compile(
    r"(?P<onek>://[^:/\s]+:)(?P<deger>[^@/\s]+)(?P<at>@)")

#: Parola/token ataması. Yalnız DEĞER kısmı değişir; anahtar adı, ayraç ve tırnak
#: yapısı korunur. Türkçe anahtar kelimeler (şifre/parola/anahtar) büyük/küçük harf
#: ve İ/ı varyantlarıyla eşleşir.
PAROLA_DESEN = re.compile(
    r"(?P<onek>(?:password|passwd|pwd|secret|token|api[_-]?key|access[_-]?key|"
    r"[şŞsS][iİıI][fF][rR][eE]|[pP][aA][rR][oO][lL][aA]|[aA][nN][aA][hH][tT][aA][rR])"
    r"\s*[:=]\s*)(?P<tirnak>[\"']?)"
    r"(?P<deger>(?(tirnak)[^\"'\r\n]{6,}|[^\s\"',;]{6,}))",
    re.IGNORECASE)

#: Opsiyonel PII (-pii): Türkiye IBAN (TR + 24 hane, boşluklu yazım dahil) ve TCKN.
IBAN_DESEN = re.compile(r"\bTR\d{2}(?: ?\d{4}){5} ?\d{2}\b")
TCKN_DESEN = re.compile(r"(?<!\d)[1-9]\d{10}(?!\d)")


def _token_kurali(metin: str, tur: str, desen: re.Pattern, kayitlar: dict) -> str:
    """Token/desen eşleşmelerini `[REDACTED:<TUR>]` ile değiştirir (yeni satır korunur)."""

    def _degistir(m: re.Match) -> str:
        ham = m.group(0)
        if _istisna(ham):
            return ham
        _kayit_ekle(kayitlar, tur, _satir_no(metin, m.start()), m.start())
        # Çok satırlı blokta satır sayısı korunur -> sonraki bulguların satır no'su kaymaz.
        return REDACTED_KALIBI.format(tur) + ("\n" * ham.count("\n"))

    return desen.sub(_degistir, metin)


def _url_kredens(metin: str, kayitlar: dict) -> str:
    def _degistir(m: re.Match) -> str:
        deger = m.group("deger")
        if _istisna(deger):
            return m.group(0)
        _kayit_ekle(kayitlar, "URL_KREDENS", _satir_no(metin, m.start()), m.start())
        return m.group("onek") + REDACTED_KALIBI.format("URL_KREDENS") + m.group("at")

    return URL_KREDENS_DESEN.sub(_degistir, metin)


def _parola_atama(metin: str, kayitlar: dict) -> str:
    def _degistir(m: re.Match) -> str:
        deger = m.group("deger")
        if _istisna(deger):
            return m.group(0)
        _kayit_ekle(kayitlar, "PAROLA_ATAMA", _satir_no(metin, m.start()), m.start())
        return (m.group("onek") + m.group("tirnak")
                + REDACTED_KALIBI.format("PAROLA_ATAMA"))

    return PAROLA_DESEN.sub(_degistir, metin)


def _iban_gecerli(iban: str) -> bool:
    """IBAN mod-97 doğrulaması (boşluklar atılmış, büyük harf)."""
    ham = re.sub(r"\s+", "", iban).upper()
    if not re.fullmatch(r"[A-Z]{2}\d{2}[A-Z0-9]{10,30}", ham):
        return False
    kaydirilmis = ham[4:] + ham[:4]
    sayisal = "".join(str(ord(ch) - 55) if ch.isalpha() else ch for ch in kaydirilmis)
    try:
        return int(sayisal) % 97 == 1
    except ValueError:
        return False


def _tckn_gecerli(tckn: str) -> bool:
    """TCKN 11 hane + iki kontrol hanesi doğrulaması."""
    if not re.fullmatch(r"[1-9]\d{10}", tckn):
        return False
    d = [int(ch) for ch in tckn]
    tek = (d[0] + d[2] + d[4] + d[6] + d[8]) * 7
    cift = d[1] + d[3] + d[5] + d[7]
    if (tek - cift) % 10 != d[9]:
        return False
    return sum(d[:10]) % 10 == d[10]


def _pii_redakte(metin: str, kayitlar: dict) -> str:
    def _iban(m: re.Match) -> str:
        ham = m.group(0)
        if not _iban_gecerli(ham):
            return ham
        _kayit_ekle(kayitlar, "PII_IBAN", _satir_no(metin, m.start()), m.start())
        return REDACTED_KALIBI.format("PII_IBAN")

    metin = IBAN_DESEN.sub(_iban, metin)

    def _tckn(m: re.Match) -> str:
        ham = m.group(0)
        if not _tckn_gecerli(ham):
            return ham
        _kayit_ekle(kayitlar, "PII_TCKN", _satir_no(metin, m.start()), m.start())
        return REDACTED_KALIBI.format("PII_TCKN")

    return TCKN_DESEN.sub(_tckn, metin)


def redakte(metin: str, pii: bool = False) -> dict:
    """Metindeki gizli değerleri `[REDACTED:<TUR>]` ile değiştirir.

    Dönüş: {"metin": str, "bulgular": [{"tur","adet","satir"}], "toplam": int}
      - `satir`: 1-tabanlı satır no (çok satırlı blokta başlangıç satırı).
      - Aynı (tur, satir) için eşleşmeler `adet` altında toplanır.
      - `pii=True` ise geçerli IBAN/TCKN da reddedilir (varsayılan kapalı).
      - Ham değer bulguda/çıktıda ASLA yer almaz. Fonksiyon idempotenttir:
        `[REDACTED:...]` ikinci koşuda yeniden eşleşmez.
    """
    if metin is None:
        metin = ""
    kayitlar: dict = {}
    yeni = metin
    for tur, desen in TOKEN_KURALLARI:
        yeni = _token_kurali(yeni, tur, desen, kayitlar)
    yeni = _url_kredens(yeni, kayitlar)
    yeni = _parola_atama(yeni, kayitlar)
    if pii:
        yeni = _pii_redakte(yeni, kayitlar)
    bulgular = [
        {"tur": k["tur"], "adet": k["adet"], "satir": k["satir"]}
        for k in sorted(kayitlar.values(), key=lambda x: (x["_pos"], x["tur"]))
    ]
    toplam = sum(b["adet"] for b in bulgular)
    return {"metin": yeni, "bulgular": bulgular, "toplam": toplam}


# ---------------------------------------------------------------- dosya adı reddi
def dosya_adi_reddi(path) -> tuple:
    """Dosya adına göre red kararı: (red: bool, neden: str).

    `.env`, `.env.*` (`.env.example` dahil — güvenli tarafta kalınır), `id_rsa`,
    `id_rsa.*`, `id_ed25519`, `id_ed25519.*`, `*.pem`, `*.key`, `*.p12`, `*.pfx`,
    `*.kdbx`, `credentials*.json`, `service_account*.json`.
    """
    ad = Path(path).name.casefold().rstrip(" .")
    if ad == ".env" or ad.startswith(".env."):
        return True, "env-dosyasi (.env/.env.*)"
    if ad == "id_rsa" or ad.startswith("id_rsa."):
        return True, "ozel-anahtar (id_rsa)"
    if ad == "id_ed25519" or ad.startswith("id_ed25519."):
        return True, "ozel-anahtar (id_ed25519)"
    uzanti = Path(ad).suffix.casefold()
    if uzanti in (".pem", ".key", ".p12", ".pfx"):
        return True, f"sertifika/anahtar dosyasi ({uzanti})"
    if uzanti == ".kdbx":
        return True, "parola kasasi (.kdbx)"
    if ad.startswith("credentials") and ad.endswith(".json"):
        return True, "kimlik bilgisi dosyasi (credentials*.json)"
    if ad.startswith("service_account") and ad.endswith(".json"):
        return True, "servis hesabi anahtari (service_account*.json)"
    return False, ""


# ---------------------------------------------------------------- dosya denetimi
def _metin_oku(path: Path, limit: int | None = None) -> str:
    """Dosyayı metin olarak okur (BOM'lu UTF-16 dahil); ikili artıklar yok sayılır."""
    if limit is None:
        data = path.read_bytes()
    else:
        with open(path, "rb") as f:
            data = f.read(limit)
    if data.startswith(b"\xef\xbb\xbf"):
        data = data[3:]
    if data[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return data.decode("utf-16", errors="replace")
    return data.decode("utf-8", errors="ignore")


def dosya_denetle(path, *, max_uye: int = 20000,
                  max_acik_bayt: int = 200 * 1024 * 1024,
                  max_oran: float = 100.0) -> dict:
    """Dosya ön denetimi: {"karar": "kabul"|"red", "neden": str, "uyarilar": [...]}.

    Red nedenleri:
      - OLE başlığı (`D0 CF 11 E0`) -> "şifreli/eski OLE"
      - bozuk zip -> "bozuk zip"
      - zip-bomb: açılmış toplam > 200 MB, sıkıştırma oranı > 100x, üye > 20.000
        veya `..`/mutlak yol içeren üye (güvenli yol ihlali)
      - zip içinde `vbaProject.bin` (herhangi bir yolda) -> "makro"
      - şifreli zip bayrağı
    Uyarılar (karar "kabul" kalır):
      - xlsx/docx/pptx XML'lerinde `<f>` formülünde WEBSERVICE(/DDE/CALL(/EXEC(
        -> `harici-formül:<üye>:<formül özeti>`
      - HTML'de `<script` veya ` on\w+\s*=` -> `html-script`
    """
    path = Path(path)
    try:
        with open(path, "rb") as f:
            bas = f.read(8192)
    except OSError as e:
        return {"karar": "red", "neden": f"dosya-okunamadi: {type(e).__name__}", "uyarilar": []}

    if bas[:4] == b"\xd0\xcf\x11\xe0":
        return {"karar": "red", "neden": "şifreli/eski OLE (D0 CF 11 E0 başlığı)",
                "uyarilar": []}

    uzanti = path.suffix.casefold()
    zip_aday = (zipfile.is_zipfile(path) or uzanti in ZIP_UZANTILARI
                or bas[:4] in (b"PK\x03\x04", b"PK\x05\x06", b"PK\x07\x08"))
    uyarilar: list = []

    if zip_aday:
        try:
            zf = zipfile.ZipFile(path)
        except Exception as e:
            return {"karar": "red", "neden": f"bozuk zip: {type(e).__name__}", "uyarilar": []}
        with zf:
            try:
                infolar = zf.infolist()
            except Exception as e:
                return {"karar": "red", "neden": f"bozuk zip: {type(e).__name__}", "uyarilar": []}
            red_nedenleri: list = []
            if len(infolar) > max_uye:
                red_nedenleri.append(f"zip-bomb: üye sayısı {len(infolar)} > {max_uye}")
            toplam_acik = 0
            for info in infolar:
                ad = info.filename.replace("\\", "/")
                parcalar = [p for p in ad.split("/") if p]
                if ad.startswith("/") or re.match(r"^[A-Za-z]:", ad) or ".." in parcalar:
                    red_nedenleri.append(f"zip-guvenlik: güvensiz üye yolu ({info.filename!r})")
                if info.flag_bits & 0x1:
                    red_nedenleri.append(f"şifreli zip üyesi ({info.filename!r})")
                if Path(ad).name.casefold() == "vbaproject.bin":
                    red_nedenleri.append(f"makro: vbaProject.bin ({info.filename})")
                toplam_acik += info.file_size
                if info.file_size > 0:
                    if info.compress_size <= 0:
                        red_nedenleri.append(
                            f"zip-bomb: sıkıştırma oranı sonsuz ({info.filename!r})")
                    elif info.file_size / info.compress_size > max_oran:
                        red_nedenleri.append(
                            f"zip-bomb: sıkıştırma oranı {info.file_size / info.compress_size:.0f}x > "
                            f"{max_oran:.0f}x ({info.filename!r})")
            if toplam_acik > max_acik_bayt:
                red_nedenleri.append(
                    f"zip-bomb: açılmış toplam {toplam_acik} bayt > {max_acik_bayt} bayt")
            if red_nedenleri:
                # tekrarları sırayla koru
                gorulen = set()
                essiz = []
                for n in red_nedenleri:
                    if n not in gorulen:
                        gorulen.add(n)
                        essiz.append(n)
                return {"karar": "red", "neden": "; ".join(essiz), "uyarilar": []}

            # Harici formül uyarıları: yalnız ofis XML'leri, üye başına en fazla 3 MB.
            for info in infolar:
                ad = info.filename.replace("\\", "/")
                alt = ad.casefold()
                if not alt.endswith(".xml"):
                    continue
                if not (alt.startswith("xl/") or alt.startswith("word/") or alt.startswith("ppt/")):
                    continue
                try:
                    with zf.open(info, "r") as uye:
                        ham = uye.read(XML_OKUMA_SINIRI)
                except Exception:
                    continue
                if b"<f" not in ham[:XML_OKUMA_SINIRI].lower():
                    continue
                metin = ham.decode("utf-8", errors="ignore")
                for fm in FORMUL_RE.finditer(metin):
                    icerik = fm.group(1)
                    if HARICI_FORMUL_RE.search(icerik):
                        ozet = re.sub(r"\s+", " ", icerik).strip()[:60]
                        uyari = f"harici-formül:{ad}:{ozet}"
                        if uyari not in uyarilar:
                            uyarilar.append(uyari)

        # zip'ler HTML sayılmaz
        return {"karar": "kabul", "neden": "", "uyarilar": uyarilar}

    # HTML: <script veya on* olay özniteliği -> uyarı (karar kabul).
    html_aday = (uzanti in (".html", ".htm", ".xhtml")
                 or bas.lstrip()[:9].lower().startswith(b"<!doctype")
                 or b"<html" in bas[:2048].lower())
    if html_aday:
        try:
            metin = _metin_oku(path, 2 * 1024 * 1024).casefold()
        except OSError:
            metin = bas.decode("utf-8", errors="ignore").casefold()
        if re.search(r"<\s*script\b", metin) or re.search(r"\son\w+\s*=", metin):
            uyarilar.append("html-script")

    return {"karar": "kabul", "neden": "", "uyarilar": uyarilar}


# ---------------------------------------------------------------- rapor
def rapor_yaz(space, kayitlar) -> Path:
    """`outputs/logs/gizlilik_raporu.csv` dosyasına bulgu satırları ekler.

    Başlık: file,slug,tur,satir,adet,at — DEĞER sütunu yoktur; kayıt dict'lerinde
    fazladan alanlar (örn. ham değer) olsa bile yazılmaz. Dosya yoksa başlık yazılır.
    """
    p = Path(space) / "outputs" / "logs" / RAPOR_ADI
    p.parent.mkdir(parents=True, exist_ok=True)
    yeni = (not p.exists()) or p.stat().st_size == 0
    at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with open(p, "a", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        if yeni:
            w.writerow(RAPOR_BASLIK)
        for k in kayitlar or []:
            if not isinstance(k, dict):
                continue
            satir = k.get("satir", 0)
            adet = k.get("adet", 0)
            try:
                satir = int(satir if satir is not None else 0)
            except (TypeError, ValueError):
                satir = 0
            try:
                adet = int(adet if adet is not None else 0)
            except (TypeError, ValueError):
                adet = 0
            w.writerow([str(k.get("file", "")), str(k.get("slug", "")), str(k.get("tur", "")),
                        satir, adet, str(k.get("at") or at)])
    return p


# ---------------------------------------------------------------- CLI yardımcıları
def _slug(path: Path) -> str:
    """cleaned/<slug>/<slug>.md -> slug; aksi halde dosya kok adi."""
    ebeveyn = path.parent.name
    if ebeveyn and ebeveyn.casefold() == path.stem.casefold():
        return ebeveyn
    return path.stem


def _ozet(dosya_sayisi: int, toplam: int, tur_sayilari: dict) -> str:
    detay = ", ".join(f"{t}={n}" for t, n in sorted(tur_sayilari.items())) or "temiz"
    return f"GIZLILIK: {dosya_sayisi} dosya, {toplam} bulgu ({detay})"


def cmd_tara(space, dosyalar, pii: bool = False) -> int:
    """`--tara <dosya>...`: dosyaları tarar, raporu yazar, özeti basar."""
    kayitlar = []
    ornekler = []
    tur_sayilari: dict = {}
    taranan = 0
    for ds in dosyalar:
        p = Path(ds)
        if not p.is_file():
            print(f"UYARI: dosya yok: {p}")
            continue
        red, neden = dosya_adi_reddi(p)
        if red:
            print(f"RED: {p.name} ({neden})")
            continue
        denetim = dosya_denetle(p)
        for u in denetim.get("uyarilar", []):
            print(f"UYARI {p.name}: {u}")
        if denetim["karar"] == "red":
            print(f"RED: {p.name} ({denetim['neden']})")
            continue
        metin = _metin_oku(p)
        sonuc = redakte(metin, pii=pii)
        taranan += 1
        slug = _slug(p)
        for b in sonuc["bulgular"]:
            kayitlar.append({"file": p.name, "slug": slug, "tur": b["tur"],
                             "satir": b["satir"], "adet": b["adet"]})
            tur_sayilari[b["tur"]] = tur_sayilari.get(b["tur"], 0) + b["adet"]
            if len(ornekler) < 10:
                ornekler.append(f"{p.name}:{b['satir']}: {b['tur']}")
    rapor_yaz(space, kayitlar)
    for o in ornekler:
        print(o)
    print(_ozet(taranan, sum(tur_sayilari.values()), tur_sayilari))
    return 0


def _kuru_dosyalar(space: Path) -> list:
    """cleaned/ + sources/raw/ altındaki taranabilir metin dosyaları (salt okunur)."""
    out = []
    for alt in ("cleaned", "sources/raw"):
        kok = space / alt
        if not kok.is_dir():
            continue
        for p in sorted(kok.rglob("*")):
            if not p.is_file():
                continue
            goreli = p.relative_to(space).parts
            if any(par.casefold() in ("rejected", "__pycache__") for par in goreli):
                continue
            if p.suffix.casefold() not in METIN_UZANTILARI:
                continue
            out.append(p)
    return out


def cmd_kuru_kosu(space, pii: bool = False) -> int:
    """`--kuru-kosu`: cleaned/ + sources/raw/ taranır; HİÇBİR ŞEY YAZILMAZ."""
    kok = Path(space)
    dosyalar = _kuru_dosyalar(kok)
    ornekler = []
    tur_sayilari: dict = {}
    taranan = 0
    atlanan_gizli = 0
    for p in dosyalar:
        red, _neden = dosya_adi_reddi(p)
        if red:
            atlanan_gizli += 1          # gizli adlı dosya okunmaz
            continue
        try:
            metin = _metin_oku(p)
        except OSError as e:
            print(f"UYARI: okunamadi: {p.name} ({type(e).__name__})")
            continue
        sonuc = redakte(metin, pii=pii)
        taranan += 1
        goreli = p.relative_to(kok).as_posix()
        for b in sonuc["bulgular"]:
            tur_sayilari[b["tur"]] = tur_sayilari.get(b["tur"], 0) + b["adet"]
            if len(ornekler) < 10:
                ornekler.append(f"{goreli}:{b['satir']}: {b['tur']}")
    for o in ornekler:
        print(o)
    print(_ozet(taranan, sum(tur_sayilari.values()), tur_sayilari))
    if atlanan_gizli:
        print(f"NOT: {atlanan_gizli} gizli adlı dosya okunmadı (dosya adı reddi)")
    print("kuru-kosu: yazma yok")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(
        prog="gizlilik_tara.py",
        description="KOVAN gizlilik tarayıcısı: gizli değer redaksiyonu + dosya ön denetimi.")
    ap.add_argument("space", help="KOVAN space kökü (rapor outputs/logs altına yazılır)")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--tara", nargs="+", metavar="DOSYA", help="taranacak dosyalar")
    g.add_argument("--kuru-kosu", action="store_true",
                   help="cleaned/ + sources/raw/ tara; hiçbir şey yazma")
    ap.add_argument("--pii", action="store_true", help="IBAN/TCKN da reddet (varsayılan kapalı)")
    args = ap.parse_args(argv)
    if args.kuru_kosu:
        return cmd_kuru_kosu(args.space, pii=args.pii)
    return cmd_tara(args.space, args.tara, pii=args.pii)


if __name__ == "__main__":
    sys.exit(main())

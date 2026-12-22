# -*- coding: utf-8 -*-
"""KOVAN - gizlilik tarayicisi (scripts/gizlilik_tara.py) testleri - P0-4.

Torch/model/ag GEREKTIRMEZ; tum dosyalar gecici dizinlerde sentetik uretilir.
Sahte anahtarlar parca birlestirilerek yazilir (gercek anahtar seklinde literal yok).
Gercek .env dosyasina dokunulmaz.

Kosu (runtime kokunden):
  python -m unittest tests.test_gizlilik -v
"""
import csv
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

RUNTIME = Path(__file__).resolve().parent.parent
SCRIPTS = RUNTIME / "scripts"
SCRIPT = SCRIPTS / "gizlilik_tara.py"
PY = sys.executable
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import gizlilik_tara as gt  # noqa: E402


# ---------------------------------------------------------------- sahte degerler (parca birlestirme)
def sahte_aws() -> str:
    return "AKIA" + "Z7Q2LMN4PQR8STUV"


def sahte_openai() -> str:
    return "sk-" + "proj-" + "A1b2C3d4E5f6G7h8I9j0K1l2"


def sahte_github() -> str:
    return "ghp_" + "aB3dE5fG7hI9jK1lM3nO5pQ7rS9tU1vW3xY5"


def sahte_slack() -> str:
    return "xoxb-" + "1234567890-ABCDEFGHIJ"


def sahte_google() -> str:
    return "AIza" + ("A1b2C3d4E5" * 3) + "A1b2C"


def sahte_jwt() -> str:
    return ("eyJ" + "hbGciOiJIUzI1NiJ9" + "." + "eyJzdWIiOiIxMjM0NTY3ODkwIn0"
            + "." + "SflKxwRJSMeKKF2QT4fwpMeJf36POk6yJV_adQssw5c")


def sahte_ozel_anahtar() -> str:
    return ("-----BEGIN RSA PRIVATE KEY-----\n"
            + "MIIE" + "fakebody" + "QWERTY" + "\n"
            + "-----END RSA PRIVATE KEY-----")


def sahte_parola() -> str:
    return "hunter" + "2secret"


def _clean_env(**extra):
    env = dict(os.environ)
    for k in ("KOVAN_HOME", "KOVAN_SPACE", "KOVAN_SPACES_DIR", "KOVAN_SPACE_NAME",
              "KOVAN_RAM_LIMIT_BEKCI"):
        env.pop(k, None)
    env["PYTHONIOENCODING"] = "utf-8"
    env["KOVAN_RAM_LIMIT_BEKCI"] = "0"
    env.update({k: str(v) for k, v in extra.items()})
    return env


class RedakteDesenTestleri(unittest.TestCase):
    def test_token_desenleri_redakte_edilir(self):
        degerler = {
            "AWS_AKIA": sahte_aws(),
            "OPENAI_SK": sahte_openai(),
            "GITHUB": sahte_github(),
            "SLACK": sahte_slack(),
            "GOOGLE_API": sahte_google(),
            "JWT": sahte_jwt(),
        }
        satirlar = ["duz satir"]
        for tur, deger in degerler.items():
            satirlar.append(f"{tur} -> {deger}")
        metin = "\n".join(satirlar)
        r = gt.redakte(metin)
        for tur, deger in degerler.items():
            self.assertNotIn(deger, r["metin"], tur)
            self.assertNotIn(deger, str(r["bulgular"]), tur)
            self.assertIn(f"[REDACTED:{tur}]", r["metin"], tur)
        turler = {b["tur"]: b for b in r["bulgular"]}
        self.assertEqual(set(turler), set(degerler))
        self.assertEqual(r["toplam"], 6)
        for i, tur in enumerate(degerler, start=2):
            self.assertEqual(turler[tur]["satir"], i)
            self.assertEqual(turler[tur]["adet"], 1)

    def test_private_key_blogu_satir_no_ve_ham_deger(self):
        anahtar = sahte_ozel_anahtar()
        metin = "baslik\n" + anahtar + "\nson satir " + sahte_aws()
        r = gt.redakte(metin)
        self.assertIn("[REDACTED:PRIVATE_KEY]", r["metin"])
        self.assertNotIn("fakebody", r["metin"])
        self.assertNotIn("BEGIN RSA PRIVATE KEY", r["metin"])
        bulgular = {b["tur"]: b for b in r["bulgular"]}
        self.assertEqual(bulgular["PRIVATE_KEY"]["satir"], 2)      # blok baslangic satiri
        self.assertEqual(bulgular["AWS_AKIA"]["satir"], 5)         # yeni satir sayisi korundu
        self.assertEqual(r["toplam"], 2)

    def test_parola_atamasi_yalniz_deger_degisir(self):
        parola = sahte_parola()
        metin = (f'password = "{parola}"\n'
                 'DB_PASSWORD: S3cr3tParola!\n'
                 f"şifre: '{parola}'\n"
                 f"ŞİFRE = \"{parola}\"\n"
                 "api_key=abcd1234efgh\n")
        r = gt.redakte(metin)
        self.assertNotIn(parola, r["metin"])
        self.assertNotIn("S3cr3tParola!", r["metin"])
        self.assertNotIn("abcd1234efgh", r["metin"])
        satirlar = r["metin"].splitlines()
        self.assertEqual(satirlar[0], 'password = "[REDACTED:PAROLA_ATAMA]"')
        self.assertEqual(satirlar[1], "DB_PASSWORD: [REDACTED:PAROLA_ATAMA]")
        self.assertEqual(satirlar[2], "şifre: '[REDACTED:PAROLA_ATAMA]'")
        self.assertEqual(satirlar[3], 'ŞİFRE = "[REDACTED:PAROLA_ATAMA]"')
        self.assertEqual(satirlar[4], "api_key=[REDACTED:PAROLA_ATAMA]")
        self.assertEqual(r["toplam"], 5)
        self.assertTrue(all(b["tur"] == "PAROLA_ATAMA" for b in r["bulgular"]))

    def test_parola_atamasi_tirnakli_bosluklu_deger_tamamen_gizlenir(self):
        metin = 'password = "cok gizli parola 123"\napi_key: "anahtar degeri uzun"\n'
        r = gt.redakte(metin)
        self.assertNotIn("cok gizli", r["metin"])
        self.assertNotIn("gizli parola", r["metin"])
        self.assertNotIn("anahtar degeri", r["metin"])
        self.assertEqual(r["metin"].splitlines()[0], 'password = "[REDACTED:PAROLA_ATAMA]"')
        self.assertEqual(r["metin"].splitlines()[1], 'api_key: "[REDACTED:PAROLA_ATAMA]"')

    def test_url_kredensi_parola_kismi(self):
        gizli = "Super" + "Gizli123"
        metin = f"postgres://admin:{gizli}@db.local:5432/kovan"
        r = gt.redakte(metin)
        self.assertEqual(r["metin"], "postgres://admin:[REDACTED:URL_KREDENS]@db.local:5432/kovan")
        self.assertNotIn(gizli, r["metin"])
        self.assertEqual(r["bulgular"], [{"tur": "URL_KREDENS", "adet": 1, "satir": 1}])

    def test_istisnalar_eslesmez(self):
        hex64 = "a1b2c3d4" * 4 + "e5f60718" * 4       # 64 hex (sha256 benzeri)
        metin = "\n".join([
            'password = "example123"',
            'api_key = "changeme123"',
            'secret = "placeholder-value"',
            'token = "xxxxxx"',
            'parola = "<sizin-parolaniz>"',
            'anahtar = "${API_KEY}"',
            'password = os.environ["PW"]',
            'token = getenv("TOKEN")',
            f'api_key = "{hex64}"',
            "AKIA" + "IOSFODNN7EXAMPLE",
            "sk-" + "example" + "0000000000000000000000",
        ])
        r = gt.redakte(metin)
        self.assertEqual(r["toplam"], 0, r["bulgular"])
        self.assertEqual(r["bulgular"], [])
        self.assertEqual(r["metin"], metin)

    def test_idempotent_ikinci_kosu_eslesmez(self):
        metin = (f"aws={sahte_aws()}\n"
                 f'password="{sahte_parola()}"\n'
                 f"url=mysql://kullanici:GizliParola9@host/db\n"
                 + sahte_ozel_anahtar())
        r1 = gt.redakte(metin)
        self.assertGreater(r1["toplam"], 0)
        r2 = gt.redakte(r1["metin"])
        self.assertEqual(r2["toplam"], 0, r2["bulgular"])
        self.assertEqual(r2["bulgular"], [])
        self.assertEqual(r2["metin"], r1["metin"])

    def test_ayni_satirda_coklu_eslesme_adet(self):
        a = sahte_aws()
        b = "AKIA" + "Z7Q2LMN4PQR8STUW"
        metin = f"x\nanahtarlar: {a} ve {b}"
        r = gt.redakte(metin)
        self.assertEqual(r["bulgular"], [{"tur": "AWS_AKIA", "adet": 2, "satir": 2}])
        self.assertEqual(r["toplam"], 2)
        self.assertNotIn(a, r["metin"])
        self.assertNotIn(b, r["metin"])

    def test_normal_metin_ve_kelime_ici_sk_yanlis_pozitif_degil(self):
        metin = ("Bu normal bir metindir. task-management-system-architecture plani.\n"
                 "Disk-alani hesaplandi; risk-degerlendirmesi yapildi.")
        r = gt.redakte(metin)
        self.assertEqual(r["toplam"], 0)
        self.assertEqual(r["metin"], metin)

    def test_pii_opsiyonel_iban_tckn(self):
        tckn = "12345678950"                         # gecerli sentetik TCKN
        iban = "TR330006100519786457841326"          # gecerli ornek TR IBAN
        metin = f"TCKN: {tckn}\nIBAN: {iban}\ngecersiz: 12345678901"
        varsayilan = gt.redakte(metin)
        self.assertEqual(varsayilan["toplam"], 0)

        r = gt.redakte(metin, pii=True)
        self.assertNotIn(tckn, r["metin"])
        self.assertNotIn(iban, r["metin"])
        self.assertIn("[REDACTED:PII_TCKN]", r["metin"])
        self.assertIn("[REDACTED:PII_IBAN]", r["metin"])
        self.assertIn("gecersiz: 12345678901", r["metin"])   # kontrol hanesi gecersiz -> dokunulmaz
        turler = {b["tur"] for b in r["bulgular"]}
        self.assertEqual(turler, {"PII_TCKN", "PII_IBAN"})
        self.assertNotIn(tckn, str(r["bulgular"]))
        self.assertEqual(gt.redakte(r["metin"], pii=True)["toplam"], 0)   # idempotent


class DosyaAdiReddiTestleri(unittest.TestCase):
    def test_reddedilen_adlar(self):
        reddedilen = [
            ".env", ".env.local", ".env.production", ".env.example",
            "id_rsa", "id_rsa.pub", "ID_RSA", "id_ed25519", "id_ed25519.pub",
            "foo.pem", "server.KEY", "cert.p12", "cert.pfx", "vault.kdbx",
            "credentials.json", "credentials-prod.json",
            "service_account.json", "service_account_dev.json",
        ]
        for ad in reddedilen:
            red, neden = gt.dosya_adi_reddi(Path("C:/x/y") / ad)
            self.assertTrue(red, ad)
            self.assertTrue(neden, ad)

    def test_normal_adlar_kabul(self):
        for ad in ("normal.py", "notes.md", "data.json", "env.txt",
                   "credentials.txt", "service_account.yaml", "kitap.pdf", "code.key.txt"):
            red, neden = gt.dosya_adi_reddi(Path(ad))
            self.assertFalse(red, ad)
            self.assertEqual(neden, "")


class DosyaDenetleTestleri(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="kovan_gizlilik_"))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _yaz(self, ad, veri):
        p = self.tmp / ad
        p.write_bytes(veri) if isinstance(veri, bytes) else p.write_text(veri, encoding="utf-8")
        return p

    def _zip(self, ad, uyeler):
        p = self.tmp / ad
        with zipfile.ZipFile(p, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            for yol, veri in uyeler.items():
                zf.writestr(yol, veri)
        return p

    def test_ole_basligi_red(self):
        p = self._yaz("eski.doc", b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\x00" * 64)
        r = gt.dosya_denetle(p)
        self.assertEqual(r["karar"], "red")
        self.assertIn("OLE", r["neden"])

    def test_makrolu_zip_red(self):
        p = self._zip("makrolu.xlsm", {
            "[Content_Types].xml": "<Types/>",
            "xl/workbook.xml": "<workbook/>",
            "xl/vbaProject.bin": b"FAKE-MAKRO-ICERIK",
        })
        r = gt.dosya_denetle(p)
        self.assertEqual(r["karar"], "red")
        self.assertIn("makro", r["neden"])
        self.assertIn("vbaProject.bin", r["neden"])

    def test_bozuk_zip_red(self):
        p = self._yaz("bozuk.xlsx", b"PK\x03\x04" + b"\x00" * 16 + b"bozuk")
        r = gt.dosya_denetle(p)
        self.assertEqual(r["karar"], "red")
        self.assertIn("bozuk zip", r["neden"])

    def test_zip_bomb_oran_red(self):
        # 5 MB tekrarli icerik cok kucuk sikisir -> oran > 100x (dosya bellekte dev degil)
        p = self._zip("bomb.xlsx", {
            "[Content_Types].xml": "<Types/>",
            "xl/worksheets/sheet1.xml": b"0" * (5 * 1024 * 1024),
        })
        self.assertLess(p.stat().st_size, 1024 * 1024)
        r = gt.dosya_denetle(p)
        self.assertEqual(r["karar"], "red")
        self.assertIn("zip-bomb", r["neden"])
        self.assertIn("oran", r["neden"])

    def test_zip_bomb_uye_sayisi_red(self):
        p = self._zip("cok.xlsx", {"a.txt": "a", "b.txt": "b", "c.txt": "c"})
        r = gt.dosya_denetle(p, max_uye=2)
        self.assertEqual(r["karar"], "red")
        self.assertIn("üye sayısı", r["neden"])

    def test_zip_bomb_toplam_boyut_red(self):
        p = self._zip("buyuk.xlsx", {"a.txt": "0123456789" * 10})
        r = gt.dosya_denetle(p, max_acik_bayt=50)
        self.assertEqual(r["karar"], "red")
        self.assertIn("açılmış toplam", r["neden"])

    def test_zip_guvensiz_yol_red(self):
        for ad, uye in (("ust.zip", "../kotu.txt"), ("mutlak.zip", "/etc/kotu.txt"),
                        ("surucu.zip", "C:/kotu.txt")):
            p = self._zip(ad, {uye: "x", "iyi.txt": "y"})
            r = gt.dosya_denetle(p)
            self.assertEqual(r["karar"], "red", ad)
            self.assertIn("güvensiz", r["neden"], ad)

    def test_harici_formul_uyarisi_xlsx_kabul(self):
        p = self._zip("formul.xlsx", {
            "[Content_Types].xml": "<Types/>",
            "xl/workbook.xml": "<workbook/>",
            "xl/worksheets/sheet1.xml": (
                '<worksheet><sheetData><row r="1">'
                '<c r="A1"><f>WEBSERVICE("http://example.invalid/x")</f><v>0</v></c>'
                '<c r="A2"><f>EXEC("calc.exe")</f><v>0</v></c>'
                '<c r="A3"><f>SUM(B1:B2)</f><v>3</v></c>'
                '</row></sheetData></worksheet>'),
        })
        r = gt.dosya_denetle(p)
        self.assertEqual(r["karar"], "kabul")
        self.assertTrue(any(u.startswith("harici-formül:") for u in r["uyarilar"]), r["uyarilar"])
        self.assertTrue(any("WEBSERVICE" in u for u in r["uyarilar"]))
        self.assertTrue(any("EXEC" in u for u in r["uyarilar"]))
        self.assertFalse(any("SUM" in u for u in r["uyarilar"]))

    def test_temiz_xlsx_uyarisiz_kabul(self):
        p = self._zip("temiz.xlsx", {
            "[Content_Types].xml": "<Types/>",
            "xl/workbook.xml": "<workbook/>",
            "xl/worksheets/sheet1.xml": (
                '<worksheet><sheetData><row r="1">'
                '<c r="A1"><f>SUM(B1:B2)</f><v>3</v></c>'
                '</row></sheetData></worksheet>'),
        })
        r = gt.dosya_denetle(p)
        self.assertEqual(r["karar"], "kabul")
        self.assertEqual(r["uyarilar"], [])
        self.assertEqual(r["neden"], "")

    def test_html_script_uyarisi(self):
        p = self._yaz("sayfa.html", "<html><body><script>alert(1)</script></body></html>")
        r = gt.dosya_denetle(p)
        self.assertEqual(r["karar"], "kabul")
        self.assertEqual(r["uyarilar"], ["html-script"])

        p2 = self._yaz("olay.html", '<html><body><img src="x.png" onerror="alert(1)"></body></html>')
        r2 = gt.dosya_denetle(p2)
        self.assertEqual(r2["karar"], "kabul")
        self.assertIn("html-script", r2["uyarilar"])

        p3 = self._yaz("temiz.html", "<html><body><p>Merhaba</p></body></html>")
        r3 = gt.dosya_denetle(p3)
        self.assertEqual(r3["karar"], "kabul")
        self.assertEqual(r3["uyarilar"], [])

    def test_temiz_metin_kabul(self):
        p = self._yaz("not.txt", "sade metin dosyasi")
        r = gt.dosya_denetle(p)
        self.assertEqual(r, {"karar": "kabul", "neden": "", "uyarilar": []})


class RaporTestleri(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="kovan_gizlilik_rapor_"))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_rapor_yaz_baslik_sema_ve_deger_yok(self):
        gizli = sahte_aws()
        kayitlar = [
            {"file": "kitap.md", "slug": "kitap", "tur": "AWS_AKIA", "satir": 3, "adet": 2,
             "deger": gizli, "metin": gizli, "ham": gizli},
            {"file": "not.txt", "slug": "not", "tur": "PAROLA_ATAMA", "satir": 1, "adet": 1},
        ]
        p = gt.rapor_yaz(self.tmp, kayitlar)
        self.assertEqual(p, self.tmp / "outputs" / "logs" / "gizlilik_raporu.csv")
        self.assertTrue(p.is_file())
        icerik = p.read_text(encoding="utf-8")
        self.assertNotIn(gizli, icerik)
        satirlar = list(csv.reader(icerik.splitlines()))
        self.assertEqual(satirlar[0], ["file", "slug", "tur", "satir", "adet", "at"])
        self.assertEqual(len(satirlar), 3)
        self.assertEqual(satirlar[1][:5], ["kitap.md", "kitap", "AWS_AKIA", "3", "2"])
        self.assertEqual(satirlar[2][:5], ["not.txt", "not", "PAROLA_ATAMA", "1", "1"])
        for s in satirlar[1:]:
            self.assertRegex(s[5], r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}$")
        # ikinci yazim: baslik tekrarlanmaz, satir eklenir
        gt.rapor_yaz(self.tmp, [{"file": "x.md", "slug": "x", "tur": "JWT", "satir": 9, "adet": 1}])
        satirlar2 = list(csv.reader(p.read_text(encoding="utf-8").splitlines()))
        self.assertEqual(satirlar2[0], ["file", "slug", "tur", "satir", "adet", "at"])
        self.assertEqual(len(satirlar2), 4)
        self.assertEqual(satirlar2[3][:5], ["x.md", "x", "JWT", "9", "1"])

    def test_rapor_yoksa_yalniz_baslik(self):
        p = gt.rapor_yaz(self.tmp, [])
        self.assertEqual(p.read_text(encoding="utf-8").strip().split(","),
                         ["file", "slug", "tur", "satir", "adet", "at"])


class CliTestleri(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="kovan_gizlilik_cli_"))
        self.space = self.tmp / "space"
        (self.space / "cleaned" / "kitap").mkdir(parents=True)
        (self.space / "sources" / "raw").mkdir(parents=True)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _calistir(self, *args):
        return subprocess.run([PY, str(SCRIPT)] + [str(a) for a in args],
                              env=_clean_env(), cwd=str(RUNTIME), capture_output=True,
                              text=True, encoding="utf-8", errors="replace", timeout=120)

    def _anlik(self):
        return sorted((str(p.relative_to(self.space)), p.stat().st_size, p.stat().st_mtime_ns)
                      for p in self.space.rglob("*") if p.is_file())

    def test_kuru_kosu_yazma_yapmaz_ve_ozet_basar(self):
        aws = sahte_aws()
        parola = sahte_parola()
        md = self.space / "cleaned" / "kitap" / "kitap.md"
        md.write_text(f"# kitap\n\n<!-- s.1 -->\nanahtar {aws}\npassword = \"{parola}\"\n",
                      encoding="utf-8")
        raw = self.space / "sources" / "raw" / "not.txt"
        raw.write_text(f"jwt: {sahte_jwt()}\n", encoding="utf-8")
        # taranmayacak ikili: pdf
        (self.space / "sources" / "raw" / "x.pdf").write_bytes(b"%PDF-1.4\n")
        once = self._anlik()
        r = self._calistir(self.space, "--kuru-kosu")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertRegex(r.stdout, r"GIZLILIK: 2 dosya, 3 bulgu \(")
        self.assertIn("AWS_AKIA=1", r.stdout)
        self.assertIn("PAROLA_ATAMA=1", r.stdout)
        self.assertIn("JWT=1", r.stdout)
        self.assertRegex(r.stdout, r"kitap\.md:\d+: PAROLA_ATAMA")
        self.assertLessEqual(len([ln for ln in r.stdout.splitlines()
                                  if re.match(r"^\S+:\d+: [A-Z0-9_]+$", ln)]), 10)
        for gizli in (aws, parola, sahte_jwt()):
            self.assertNotIn(gizli, r.stdout)
            self.assertNotIn(gizli, r.stderr)
        sonra = self._anlik()
        self.assertEqual(once, sonra, "kuru-kosu hicbir dosya olusturmamali/degistirmemeli")
        self.assertFalse((self.space / "outputs").exists())

    def test_kuru_kosu_ornek_siniri_on(self):
        # ayni token her satirda tekrar eder -> 15 bulgu (satir basina 1); ornek en fazla 10
        p = self.space / "cleaned" / "kitap" / "kitap.md"
        p.write_text("\n".join(f"{sahte_aws()} {i}" for i in range(15)), encoding="utf-8")
        r = self._calistir(self.space, "--kuru-kosu")
        self.assertEqual(r.returncode, 0, r.stderr)
        ornekler = [ln for ln in r.stdout.splitlines() if re.match(r"^\S+:\d+: [A-Z0-9_]+$", ln)]
        self.assertLessEqual(len(ornekler), 10)
        self.assertIn("15 bulgu", r.stdout)

    def test_tara_rapor_yazar_ham_deger_sizmaz(self):
        aws = sahte_aws()
        parola = sahte_parola()
        hedef = self.tmp / "girdi.txt"
        hedef.write_text(f"satir1\nanahtar: {aws}\npassword=\"{parola}\"\n", encoding="utf-8")
        r = self._calistir(self.space, "--tara", hedef)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertRegex(r.stdout, r"GIZLILIK: 1 dosya, 2 bulgu \(")
        for gizli in (aws, parola):
            self.assertNotIn(gizli, r.stdout)
        rapor = self.space / "outputs" / "logs" / "gizlilik_raporu.csv"
        self.assertTrue(rapor.is_file())
        icerik = rapor.read_text(encoding="utf-8")
        for gizli in (aws, parola):
            self.assertNotIn(gizli, icerik)
        satirlar = list(csv.reader(icerik.splitlines()))
        self.assertEqual(satirlar[0], ["file", "slug", "tur", "satir", "adet", "at"])
        self.assertEqual(satirlar[1][:5], ["girdi.txt", "girdi", "AWS_AKIA", "2", "1"])
        self.assertEqual(satirlar[2][:5], ["girdi.txt", "girdi", "PAROLA_ATAMA", "3", "1"])

    def test_tara_reddedilen_dosya_taranmaz(self):
        gizli = sahte_aws()
        env_dosya = self.tmp / ".env"
        env_dosya.write_text(f"ANAHTAR={gizli}\n", encoding="utf-8")
        r = self._calistir(self.space, "--tara", env_dosya)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("RED: .env", r.stdout)
        self.assertRegex(r.stdout, r"GIZLILIK: 0 dosya, 0 bulgu")
        rapor = self.space / "outputs" / "logs" / "gizlilik_raporu.csv"
        icerik = rapor.read_text(encoding="utf-8")
        self.assertNotIn(gizli, icerik)
        self.assertEqual(len(icerik.strip().splitlines()), 1)      # yalniz baslik

    def test_tara_harici_formul_uyarisi_stdout(self):
        p = self.tmp / "f.xlsx"
        with zipfile.ZipFile(p, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("[Content_Types].xml", "<Types/>")
            zf.writestr("xl/worksheets/sheet1.xml",
                        "<worksheet><sheetData><row><c><f>WEBSERVICE(\"http://x\")</f></c>"
                        "</row></sheetData></worksheet>")
        r = self._calistir(self.space, "--tara", p)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("harici-formül:", r.stdout)
        self.assertRegex(r.stdout, r"GIZLILIK: 1 dosya, 0 bulgu")


if __name__ == "__main__":
    unittest.main(verbosity=2)

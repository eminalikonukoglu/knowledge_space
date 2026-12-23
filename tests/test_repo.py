# -*- coding: utf-8 -*-
"""KOVAN hafif repo dönüştürücü (scripts/repo_donustur.py) + space_kod.cmd_repo testleri.

Torch/model/GPU/ağ GEREKTİRMEZ; sentetik repo klasörleri geçici dizinlerde üretilir.
Git'li test `git` yoksa atlanır (skipTest).
Kapsam: git'siz klasör (os.walk + .gitignore, gizli dosya reddi, ikili/boyut/limit atlama,
.py sembolleri, metin sayfaları, kopyalama), files.tsv, repos/<slug>.json, repo_map.md ≤ 6 KB,
çoklu repo, git ls-files + hot files, space_kod.cmd_repo (harita/tree/hot/file/symbols/hata).
7. tur: geniş metin/kod kapsamı (js/ts/c/yaml/log/svg/jsonl/.npmrc/Makefile...; png/min.js atlanır,
metin listesi ikiliyi yener, metin_donustur sabitleriyle birleşme) + güvenli zip_coz (normal, tek kök
kırpma, yol güvenliği/__MACOSX, bozuk zip, üye/boyut/bomb limitleri, şifreli bayrak, üzerine yazmama)
+ zip uçtan uca (zip_coz → sources/repos/<slug> → isle(space) → cleaned/symbols/files/repo_map).

Koşu (runtime kökünden):
  python -m unittest discover -s tests -p "test_repo.py" -v
"""
import contextlib
import importlib.util
import io
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import types
import unittest
import zipfile
from pathlib import Path

RUNTIME = Path(__file__).resolve().parent.parent
SCRIPTS = RUNTIME / "scripts"

_env_tmp = os.environ.get("KOVAN_TEST_TMP", "")
if _env_tmp and Path(_env_tmp).is_dir():
    _temp_base = Path(_env_tmp)
else:
    _temp_base = Path(tempfile.gettempdir())

MARKER = re.compile(r"^<!--\s*s\.(\d+)\s*-->$", re.M)
FILES_BASLIK = "path\tlang\tloc\tsha256\tkind\tconverted"
SYM_KEYS = {"no", "path", "name", "type", "container", "line_start", "line_end",
            "signature", "doc_chars", "doc"}
REPO_KEYS = {"slug", "files", "loc", "langs", "entry_points", "top_symbols", "hot_files",
             "imports", "generated_at"}

# Sahte gizli değer parça birleştirilerek (repoyu taramada tetiklememek için)
GIZLI_DEGER = "GIZLI_" + "DEGER_" + "TOKEN_123"

APP_PY = '''"""Uygulama girisi."""
import os
from pathlib import Path

def main():
    """Ana fonksiyon."""
    return 1

if __name__ == "__main__":
    main()
'''

UTIL_PY = '''import json
import os

def yardim(x: int) -> int:
    """Yardim eder."""
    return x + 1

class Hesap:
    """Hesap sinifi."""
    def ekle(self, a, b):
        return a + b
'''

BOZUK_PY = "def kirik(:\n    pass\n"
README_MD = "# Ornek Repo\n\n" + ("Uzun satir " * 300) + "\n"
CONFIG_YAML = "ad: ornek\nsayi: 3\n"
NOTLAR_TXT = "Türkçe notlar: ğüşiöç\n"
IGNORE = "gizli_klasor/\n*.log\n"


def load_mod(ad: str, dosya: Path):
    spec = importlib.util.spec_from_file_location(ad, str(dosya))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def make_temp_dir(prefix="repo_test_"):
    return Path(tempfile.mkdtemp(prefix=prefix, dir=str(_temp_base)))


def make_space(root: Path) -> Path:
    for sub in ("sources/raw", "sources/repos", "cleaned", "outputs/logs", "index"):
        (root / sub).mkdir(parents=True, exist_ok=True)
    return root


def page_markers(md: str):
    parts = MARKER.split(md)
    return [(int(parts[i]), parts[i + 1].strip()) for i in range(1, len(parts) - 1, 2)]


def loc(text: str) -> int:
    return len(text.splitlines())


def repo_kur(kok: Path, ad: str = "ornek-repo") -> Path:
    """Sentetik git'siz repo: 3 .py + README + yaml + txt + .gitignore + ikili + .env + atlananlar."""
    repo = kok / ad
    (repo / "src").mkdir(parents=True)
    (repo / "node_modules" / "pkg").mkdir(parents=True)
    (repo / "src" / "__pycache__").mkdir(parents=True)
    (repo / "gizli_klasor").mkdir(parents=True)
    (repo / "src" / "app.py").write_text(APP_PY, encoding="utf-8")
    (repo / "src" / "util.py").write_text(UTIL_PY, encoding="utf-8")
    (repo / "src" / "bozuk.py").write_text(BOZUK_PY, encoding="utf-8")
    (repo / "README.md").write_text(README_MD, encoding="utf-8")
    (repo / "config.yaml").write_text(CONFIG_YAML, encoding="utf-8")
    (repo / "notlar.txt").write_text(NOTLAR_TXT, encoding="utf-8")
    (repo / ".gitignore").write_text(IGNORE, encoding="utf-8")
    (repo / "veri.bin").write_bytes(b"\x00\x01\x02BINARY_MARKER_XYZ")
    (repo / ".env").write_text("API_KEY=" + GIZLI_DEGER + "\n", encoding="utf-8")
    (repo / "node_modules" / "pkg" / "x.py").write_text("NODE_MODULE_MARKER = 1\n", encoding="utf-8")
    (repo / "src" / "__pycache__" / "util.cpython-311.pyc").write_bytes(b"PYC_MARKER")
    (repo / "gizli_klasor" / "sir.py").write_text("GIZLI_KLASOR_MARKER = 1\n", encoding="utf-8")
    (repo / "hata.log").write_text("LOG_MARKER\n", encoding="utf-8")
    return repo


def git_calistir(repo: Path, *args) -> bool:
    r = subprocess.run(["git", "-C", str(repo), *args], stdout=subprocess.PIPE,
                       stderr=subprocess.PIPE, timeout=60)
    return r.returncode == 0


def git_repo_kur(kok: Path, ad: str = "git-repo"):
    """Küçük git reposu: 3 commit (a.py 2, b.py 2 değişiklik). git yoksa None."""
    if shutil.which("git") is None:
        return None
    repo = kok / ad
    repo.mkdir(parents=True)
    if not git_calistir(repo, "init", "-q"):
        return None
    git_calistir(repo, "config", "user.email", "test@example.com")
    git_calistir(repo, "config", "user.name", "Test")
    git_calistir(repo, "config", "commit.gpgsign", "false")
    (repo / "a.py").write_text("import os\n\ndef bir():\n    return 1\n", encoding="utf-8")
    (repo / "b.py").write_text("def iki():\n    return 2\n", encoding="utf-8")
    if not git_calistir(repo, "add", "-A") or not git_calistir(repo, "commit", "-q", "-m", "ilk"):
        return None
    (repo / "a.py").write_text(
        "import os\nimport json\n\ndef bir():\n    return 1\n\ndef bir_b():\n    return 3\n",
        encoding="utf-8")
    git_calistir(repo, "add", "-A")
    git_calistir(repo, "commit", "-q", "-m", "ikinci")
    (repo / "b.py").write_text("def iki():\n    return 22\n", encoding="utf-8")
    git_calistir(repo, "add", "-A")
    git_calistir(repo, "commit", "-q", "-m", "ucuncu")
    # takip edilmeyen dosyalar (commit'lerden SONRA)
    (repo / "untracked.py").write_text("UNTRACKED_MARKER = 1\n", encoding="utf-8")
    (repo / ".env").write_text("API_KEY=" + GIZLI_DEGER + "\n", encoding="utf-8")
    return repo


class RepoTestBase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rd = load_mod("repo_donustur_under_test", SCRIPTS / "repo_donustur.py")
        cls.si = load_mod("sembol_indeksi_repo_under_test", SCRIPTS / "sembol_indeksi.py")
        cls.sk = load_mod("space_kod_repo_under_test", SCRIPTS / "space_kod.py")

    def setUp(self):
        self.tmp = make_temp_dir()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.space = make_space(self.tmp / "space")

    def _files_tsv(self) -> dict:
        p = self.space / "index" / "files.tsv"
        satirlar = p.read_text(encoding="utf-8").splitlines()
        self.assertEqual(satirlar[0], FILES_BASLIK)
        out = {}
        for s in satirlar[1:]:
            parts = s.split("\t")
            self.assertEqual(len(parts), 6, s)
            out[parts[0]] = {"lang": parts[1], "loc": parts[2], "sha256": parts[3],
                             "kind": parts[4], "converted": parts[5]}
        return out


# --------------------------------------------------------------------------- #
# Git'siz repo: os.walk + .gitignore + filtreler + md + index
# --------------------------------------------------------------------------- #
class GitlessRepoTests(RepoTestBase):
    def _isle(self):
        repo = repo_kur(self.tmp)
        return repo, self.rd.isle(self.space, repo_dir=repo, slug="test-repo", sessiz=True)

    def test_meta_md_symbols(self):
        repo, sonuc = self._isle()
        self.assertEqual(sonuc["durum"], "ok")
        self.assertEqual(sonuc["slug"], "test-repo")
        self.assertEqual((sonuc["files"], sonuc["atlanan"], sonuc["secret"], sonuc["symbols"]),
                         (7, 1, 1, 4))
        self.assertFalse(sonuc["git"])
        d = self.space / "cleaned" / "test-repo"
        for ad in ("test-repo.md", "_meta.json", "symbols.jsonl"):
            self.assertTrue((d / ad).is_file(), ad)
        meta = json.loads((d / "_meta.json").read_text(encoding="utf-8"))
        beklenen_loc = (loc(APP_PY) + loc(UTIL_PY) + loc(BOZUK_PY) + loc(README_MD)
                        + loc(CONFIG_YAML) + loc(NOTLAR_TXT) + loc(IGNORE))
        self.assertEqual(meta, {"kind": "repo", "redacted": 0, "files": 7,
                                "langs": {"py": 3, "md": 1, "text": 1, "txt": 1, "yaml": 1},
                                "loc": beklenen_loc, "symbols": 4})
        self.assertEqual(sonuc["loc"], beklenen_loc)

        md = (d / "test-repo.md").read_text(encoding="utf-8")
        self.assertTrue(md.startswith("# test-repo\n\n<!-- s.1 -->\n"))
        bloklar = page_markers(md)
        self.assertEqual([n for n, _ in bloklar], list(range(1, len(bloklar) + 1)))
        self.assertEqual(md.count("<!-- s."), len(bloklar))
        for n, b in bloklar:
            self.assertLessEqual(len(b), 2400, f"s.{n}: {len(b)}")
            self.assertEqual(b.count("```") % 2, 0, f"s.{n} çit dengesiz")
        for beklenen in ("## src/app.py", "## src/util.py", "## src/bozuk.py", "## README.md",
                         "## README.md (devam)", "## def main", "## class Hesap",
                         "## method Hesap.ekle", "## def yardim", "dosya: src/app.py",
                         "## config.yaml", "## notlar.txt", "## .gitignore",
                         "AST çözümlenemedi", "def kirik(:"):
            self.assertIn(beklenen, md, beklenen)
        # gizli/atlanan dosyaların içeriği md'de ASLA yok
        for yasak in (GIZLI_DEGER, "NODE_MODULE_MARKER", "GIZLI_KLASOR_MARKER", "LOG_MARKER",
                      "BINARY_MARKER_XYZ", "PYC_MARKER", "## .env", "## veri.bin",
                      "## node_modules", "## gizli_klasor", "## hata.log"):
            self.assertNotIn(yasak, md, yasak)

        rows = [json.loads(s) for s in (d / "symbols.jsonl").read_text(encoding="utf-8").splitlines() if s.strip()]
        self.assertEqual(len(rows), 4)
        self.assertEqual({r["path"] for r in rows}, {"src/app.py", "src/util.py"})
        for r in rows:
            self.assertEqual(set(r.keys()), SYM_KEYS)
            self.assertIn(r["path"], {"src/app.py", "src/util.py"})
        by = {(r["path"], r["name"]): r for r in rows}
        m = by[("src/app.py", "main")]
        self.assertEqual((m["type"], m["container"], m["line_start"], m["line_end"], m["doc"]),
                         ("def", "", 5, 7, "Ana fonksiyon."))
        self.assertEqual((m["signature"], m["doc_chars"]), ("def main()", len("Ana fonksiyon.")))
        h = by[("src/util.py", "Hesap")]
        self.assertEqual((h["type"], h["line_start"], h["line_end"], h["doc"]),
                         ("class", 8, 11, "Hesap sinifi."))
        e = by[("src/util.py", "ekle")]
        self.assertEqual((e["type"], e["container"], e["line_start"], e["line_end"]), ("method", "Hesap", 10, 11))
        y = by[("src/util.py", "yardim")]
        self.assertEqual((y["line_start"], y["line_end"]), (4, 6))
        nolar = [r["no"] for r in rows]
        self.assertEqual(nolar, sorted(set(nolar)))
        satirlar = dict(bloklar)
        for r in rows:
            etiket = f"{r['container']}.{r['name']}" if r["container"] else r["name"]
            self.assertIn(f"## {r['type']} {etiket} (L{r['line_start']}-L{r['line_end']})", satirlar[r["no"]])
            self.assertIn(f"dosya: {r['path']}", satirlar[r["no"]])
            self.assertTrue(satirlar[r["no"]].endswith("```"))
        self.assertIn("```python\n" + util_kod("yardim"), md)

    def test_kopya_ve_index_dosyalari(self):
        repo, _sonuc = self._isle()
        # kaynak kopyası: sources/repos/test-repo (gizli/atlanan/.git hariç)
        kopya = self.space / "sources" / "repos" / "test-repo"
        self.assertTrue((kopya / "src" / "app.py").is_file())
        self.assertTrue((kopya / ".gitignore").is_file())
        self.assertFalse((kopya / ".env").exists())          # gizli dosya kopyalanmaz
        self.assertFalse((kopya / "node_modules").exists())  # atlanan dizin kopyalanmaz
        self.assertFalse((kopya / "src" / "__pycache__").exists())

        # index/repos/test-repo.json
        rp = self.space / "index" / "repos" / "test-repo.json"
        self.assertTrue(rp.is_file())
        rm = json.loads(rp.read_text(encoding="utf-8"))
        self.assertEqual(set(rm.keys()), REPO_KEYS)
        self.assertEqual(rm["slug"], "test-repo")
        self.assertEqual(rm["files"], 7)
        self.assertEqual(rm["loc"], _sonuc["loc"])
        self.assertEqual(rm["langs"], {"py": 3, "md": 1, "text": 1, "txt": 1, "yaml": 1})
        self.assertEqual(rm["entry_points"], ["src/app.py"])
        self.assertEqual(rm["top_symbols"][0], {"path": "src/util.py", "count": 3})
        self.assertEqual(rm["top_symbols"][1], {"path": "src/app.py", "count": 1})
        self.assertEqual(rm["hot_files"], [])
        self.assertEqual(rm["imports"], {"os": 2, "json": 1, "pathlib": 1})
        self.assertIsInstance(rm["generated_at"], str)
        self.assertNotIn(GIZLI_DEGER, rp.read_text(encoding="utf-8"))

        # index/repo_map.md ≤ 6 KB
        harita = (self.space / "index" / "repo_map.md").read_text(encoding="utf-8")
        self.assertLessEqual(len((self.space / "index" / "repo_map.md").read_bytes()), 6144)
        for beklenen in ("# Repo haritası", "## test-repo", "src/app.py", "src/util.py",
                         "py 3", "giriş noktaları: src/app.py", "importlar:", "sıcak dosyalar: yok"):
            self.assertIn(beklenen, harita, beklenen)
        self.assertNotIn(GIZLI_DEGER, harita)

        # index/files.tsv (path = slug/önekli; book sütunu yok)
        ft = self._files_tsv()
        self.assertEqual(len(ft), 9)
        self.assertEqual(list(ft.keys()), sorted(ft.keys(), key=lambda s: (s.lower(), s)))
        app = ft["test-repo/src/app.py"]
        self.assertEqual((app["lang"], app["loc"], app["kind"], app["converted"]),
                         ("py", "10", "code", "1"))
        self.assertRegex(app["sha256"], r"^[0-9a-f]{64}$")
        self.assertEqual(ft["test-repo/src/util.py"]["lang"], "py")
        self.assertEqual(ft["test-repo/README.md"]["kind"], "text")
        self.assertEqual(ft["test-repo/README.md"]["converted"], "1")
        self.assertEqual(ft["test-repo/config.yaml"]["lang"], "yaml")
        self.assertEqual(ft["test-repo/notlar.txt"]["lang"], "txt")
        self.assertEqual(ft["test-repo/src/bozuk.py"]["kind"], "text")
        self.assertEqual(ft["test-repo/src/bozuk.py"]["lang"], "py")
        self.assertEqual(ft["test-repo/.gitignore"]["kind"], "text")
        env = ft["test-repo/.env"]
        self.assertEqual((env["kind"], env["converted"], env["sha256"], env["loc"]),
                         ("secret", "0", "", "0"))
        bin_ = ft["test-repo/veri.bin"]
        self.assertEqual((bin_["kind"], bin_["converted"], bin_["sha256"]), ("atlandi", "0", ""))
        for yok in ("test-repo/node_modules/pkg/x.py", "test-repo/gizli_klasor/sir.py",
                    "test-repo/hata.log", "test-repo/src/__pycache__/util.cpython-311.pyc"):
            self.assertNotIn(yok, ft)
        self.assertNotIn(GIZLI_DEGER, (self.space / "index" / "files.tsv").read_text(encoding="utf-8"))

        # index/symbols.tsv: book=test-repo + path dolu
        rows = self.si.oku(self.space)
        self.assertEqual(len(rows), 4)
        self.assertTrue(all(r["book"] == "test-repo" and r["path"] for r in rows))
        self.assertEqual({r["path"] for r in rows}, {"src/app.py", "src/util.py"})
        self.assertTrue((self.space / "index" / "symbols.tsv").read_text(encoding="utf-8").startswith(
            "book\tpath\tname\ttype\tcontainer\tline_start\tline_end\tsig\tdoc90\tno\n"))

    def test_space_kod_cmd_repo(self):
        _repo, _sonuc = self._isle()
        # varsayılan: repo_map.md içeriği
        h = self.sk.cmd_repo(self.space, "test-repo")
        self.assertTrue(h.startswith("# Repo haritası"))
        self.assertIn("## test-repo", h)
        self.assertIn("giriş noktaları: src/app.py", h)
        h2 = self.sk.cmd_repo(self.space, "TEST")           # fold + alt-dizi
        self.assertIn("## test-repo", h2)
        # tree
        t = self.sk.cmd_repo(self.space, "test-repo", tree=True)
        satirlar = t.splitlines()
        self.assertEqual(satirlar[0], "repo test-repo · 9 dosya (7 dönüştürülen, 2 atlanan):")
        self.assertLessEqual(len(satirlar), 62)
        self.assertIn("  src/app.py [py, 10 satır]", t)
        self.assertIn("  .env [secret]", t)
        self.assertIn("  veri.bin [atlandi]", t)
        self.assertNotIn("node_modules", t)
        self.assertNotIn(GIZLI_DEGER, t)
        # hot (git yok)
        hot = self.sk.cmd_repo(self.space, "test-repo", hot=True)
        self.assertIn("repo test-repo · sıcak dosyalar: yok", hot)
        # symbols
        s = self.sk.cmd_repo(self.space, "test-repo", symbols="yardim")
        self.assertEqual(s.splitlines()[0], "'yardim' → test-repo içinde 1 sembol:")
        self.assertIn("1. test-repo: src/util.py L4-L6 · def yardim · Yardim eder.", s)
        self.assertIn("oku: read test-repo ", s)
        s2 = self.sk.cmd_repo(self.space, "test-repo", symbols="ekle")
        self.assertIn("method Hesap.ekle", s2)
        yok = self.sk.cmd_repo(self.space, "test-repo", symbols="zzzz")
        self.assertTrue(yok.startswith("bulunamadı: 'zzzz' için 'test-repo' reposunda sembol yok"))
        self.assertTrue(self.sk.cmd_repo(self.space, "test-repo", symbols="a").startswith("hata: "))
        # file
        f = self.sk.cmd_repo(self.space, "test-repo", file="src/app.py")
        self.assertIn("repo: test-repo · dosya: src/app.py", f)
        self.assertIn("dil: py · loc: 10 · kind: code · converted: 1 · sha256: ", f)
        self.assertIn("semboller (1):", f)
        self.assertIn("1. L5-L7 · def main · Ana fonksiyon.", f)
        self.assertIn("oku: read test-repo ", f)
        f2 = self.sk.cmd_repo(self.space, "test-repo", file="test-repo/src/util.py")
        self.assertIn("semboller (3):", f2)
        self.assertIn("class Hesap", f2)
        f3 = self.sk.cmd_repo(self.space, "test-repo", file="veri.bin")
        self.assertIn("kind: atlandi · converted: 0", f3)
        self.assertIn("dönüştürülmedi", f3)
        self.assertNotIn("semboller (", f3)
        f4 = self.sk.cmd_repo(self.space, "test-repo", file="src")       # belirsiz alt-dizi
        self.assertTrue(f4.startswith("hata: dosya adı belirsiz: 'src'"))
        f5 = self.sk.cmd_repo(self.space, "test-repo", file="yok.py")
        self.assertEqual(f5, "hata: dosya bulunamadı: 'yok.py' (repo test-repo)")
        # yok / boş space
        self.assertTrue(self.sk.cmd_repo(self.space, "zzz").startswith("hata: repo bulunamadı: 'zzz'"))
        bos = make_space(self.tmp / "bos-space")
        self.assertTrue(self.sk.cmd_repo(bos, "x").startswith("hata: repo kaydı yok"))
        # CLI
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = self.sk.main([str(self.space), "repo", "test-repo", "--tree"])
        self.assertEqual(rc, 0)
        self.assertIn("src/app.py [py, 10 satır]", buf.getvalue())
        buf2 = io.StringIO()
        with contextlib.redirect_stdout(buf2):
            rc2 = self.sk.main([str(self.space), "repo", "zzz"])
        self.assertEqual(rc2, 1)
        self.assertTrue(buf2.getvalue().strip().startswith("hata:"))

    def test_ikinci_kosu_idempotent(self):
        repo, _ = self._isle()
        n1 = len((self.space / "cleaned" / "test-repo" / "symbols.jsonl").read_text(encoding="utf-8").splitlines())
        s2 = self.rd.isle(self.space, repo_dir=repo, slug="test-repo", sessiz=True)
        self.assertEqual(s2["files"], 7)
        self.assertEqual(s2["symbols"], n1)
        ft = self._files_tsv()
        self.assertEqual(len(ft), 9)          # satırlar çoğalmadı
        rows = self.si.oku(self.space)
        self.assertEqual(len(rows), 4)
        # ikinci koşu temiz çıktı (uyarı yok)
        self.assertEqual(s2["uyarilar"], [])


def util_kod(ad: str) -> str:
    """UTIL_PY içindeki sembolün kaynak satırları (fence içeriği ile karşılaştırma için)."""
    satirlar = UTIL_PY.split("\n")
    if ad == "yardim":
        return "\n".join(satirlar[3:6])
    return ""


# --------------------------------------------------------------------------- #
# Çoklu repo + sources/repos + slug çakışması + limitler
# --------------------------------------------------------------------------- #
class CokluRepoVeLimitTests(RepoTestBase):
    def test_sources_repos_toplu_ve_coklu_harita(self):
        shar = "sources" / Path("repos")
        for ad, fonk in (("ikinci-repo", "selam"), ("ucuncu-repo", "naber")):
            d = self.space / shar / ad / "src"
            d.mkdir(parents=True)
            (d / "x.py").write_text(f'"""Mod."""\n\ndef {fonk}():\n    """Doc."""\n    return 1\n', encoding="utf-8")
        sonuc = self.rd.isle(self.space, sessiz=True)
        self.assertEqual(sonuc["durum"], "ok")
        self.assertEqual(len(sonuc["repolar"]), 2)
        self.assertEqual({r["slug"] for r in sonuc["repolar"]}, {"ikinci-repo", "ucuncu-repo"})
        # yerinde işlendi (kopya yok)
        self.assertFalse((self.space / "sources" / "repos" / "ikinci-repo" / "ikinci-repo").exists())
        ft = self._files_tsv()
        self.assertEqual(set(ft.keys()), {"ikinci-repo/src/x.py", "ucuncu-repo/src/x.py"})
        harita_p = self.space / "index" / "repo_map.md"
        harita = harita_p.read_text(encoding="utf-8")
        self.assertLessEqual(len(harita_p.read_bytes()), 6144)
        self.assertIn("## ikinci-repo", harita)
        self.assertIn("## ucuncu-repo", harita)
        # cmd_repo: çoklu haritada yalnız ilgili bölüm döner
        h = self.sk.cmd_repo(self.space, "ikinci")
        self.assertTrue(h.startswith("## ikinci-repo"))
        self.assertIn("src/x.py", h)
        self.assertNotIn("## ucuncu-repo", h)
        # belirsiz / tam ad
        belirsiz = self.sk.cmd_repo(self.space, "repo")
        self.assertTrue(belirsiz.startswith("hata: repo adı belirsiz: 'repo' — adaylar: "))
        tam = self.sk.cmd_repo(self.space, "UCUNCU-REPO", tree=True)
        self.assertIn("src/x.py [py,", tam)
        self.assertNotIn("ikinci-repo", tam)
        s = self.sk.cmd_repo(self.space, "ikinci-repo", symbols="selam")
        self.assertIn("def selam", s)
        # yeni repo eklenince eski repo satırları korunur, çoğalmaz
        d = self.space / shar / "dorduncu-repo"
        d.mkdir(parents=True)
        (d / "a.py").write_text("def dort():\n    return 4\n", encoding="utf-8")
        sonuc2 = self.rd.isle(self.space, sessiz=True)
        self.assertEqual(len(sonuc2["repolar"]), 3)
        ft2 = self._files_tsv()
        self.assertEqual(len(ft2), 3)
        self.assertIn("dorduncu-repo/a.py", ft2)
        self.assertLessEqual(len((self.space / "index" / "repo_map.md").read_bytes()), 6144)
        rows = self.si.oku(self.space)
        self.assertEqual({r["book"] for r in rows}, {"ikinci-repo", "ucuncu-repo", "dorduncu-repo"})

    def test_slug_cakismasi_baska_turle(self):
        # cleaned/test-repo başka tür (py) tarafından kullanılıyor → repo slug'ı test-repo-2 olur
        (self.space / "cleaned" / "test-repo").mkdir(parents=True)
        (self.space / "cleaned" / "test-repo" / "_meta.json").write_text('{"kind":"py"}', encoding="utf-8")
        (self.space / "cleaned" / "test-repo" / "symbols.jsonl").write_text("", encoding="utf-8")
        repo = repo_kur(self.tmp)
        sonuc = self.rd.isle(self.space, repo_dir=repo, slug="test-repo", sessiz=True)
        self.assertEqual(sonuc["slug"], "test-repo-2")
        self.assertTrue((self.space / "cleaned" / "test-repo-2" / "test-repo-2.md").is_file())
        self.assertEqual((self.space / "cleaned" / "test-repo" / "_meta.json").read_text(encoding="utf-8"),
                         '{"kind":"py"}')
        self.assertTrue((self.space / "index" / "repos" / "test-repo-2.json").is_file())
        self.assertIn("test-repo-2/src/app.py", self._files_tsv())

    def test_boyut_ve_dosya_sayisi_limitleri(self):
        repo = self.tmp / "limit-repo"
        repo.mkdir()
        (repo / "kucuk.py").write_text("def kucuk():\n    return 1\n", encoding="utf-8")
        (repo / "buyuk.txt").write_text("A" * 20000, encoding="utf-8")
        s1 = self.rd.isle(self.space, repo_dir=repo, slug="limit-repo", max_dosya_mb=0.01, sessiz=True)
        self.assertEqual(s1["files"], 1)
        ft = self._files_tsv()
        self.assertEqual(ft["limit-repo/kucuk.py"]["kind"], "code")
        self.assertEqual((ft["limit-repo/buyuk.txt"]["kind"], ft["limit-repo/buyuk.txt"]["converted"]),
                         ("atlandi", "0"))
        md = (self.space / "cleaned" / "limit-repo" / "limit-repo.md").read_text(encoding="utf-8")
        self.assertNotIn("AAAA", md)

        repo2 = self.tmp / "sayi-repo"
        repo2.mkdir()
        for ad in ("a.py", "b.py", "c.py"):
            (repo2 / ad).write_text(f"def {ad[0]}():\n    return 1\n", encoding="utf-8")
        s2 = self.rd.isle(self.space, repo_dir=repo2, slug="sayi-repo", max_dosya=1, sessiz=True)
        self.assertEqual(s2["files"], 1)
        self.assertEqual(s2["kirpilan"], 2)
        ft2 = self._files_tsv()
        self.assertEqual([k for k in ft2 if k.startswith("sayi-repo/")], ["sayi-repo/a.py"])

    def test_hatali_repo_ve_bos_sources(self):
        s = self.rd.isle(self.space, repo_dir=self.tmp / "olmayan-repo", sessiz=True)
        self.assertEqual(s["durum"], "hata")
        # sources/repos yok
        bos = make_space(self.tmp / "bos-space")
        shutil.rmtree(bos / "sources" / "repos")
        self.assertEqual(self.rd.isle(bos, sessiz=True), {"durum": "yok", "repolar": []})
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = self.rd.main([str(self.space), "--repo", str(self.tmp / "olmayan-repo"), "--sessiz"])
        self.assertEqual(rc, 2)


# --------------------------------------------------------------------------- #
# Git'li repo: git ls-files + hot files + kopyasız .git koruması
# --------------------------------------------------------------------------- #
class GitRepoTests(RepoTestBase):
    def test_git_ls_files_ve_hot(self):
        repo = git_repo_kur(self.tmp)
        if repo is None:
            self.skipTest("git yok veya git init/commit başarısız")
        sonuc = self.rd.isle(self.space, repo_dir=repo, slug="git-repo", sessiz=True)
        self.assertEqual(sonuc["durum"], "ok")
        self.assertTrue(sonuc["git"])
        self.assertEqual(sonuc["files"], 2)                    # a.py, b.py (untracked.py değil, .env değil)
        md = (self.space / "cleaned" / "git-repo" / "git-repo.md").read_text(encoding="utf-8")
        self.assertIn("## a.py", md)
        self.assertIn("## b.py", md)
        self.assertNotIn("untracked.py", md)
        self.assertNotIn("UNTRACKED_MARKER", md)
        self.assertNotIn(GIZLI_DEGER, md)
        rm = json.loads((self.space / "index" / "repos" / "git-repo.json").read_text(encoding="utf-8"))
        self.assertEqual(rm["files"], 2)
        self.assertEqual(rm["langs"], {"py": 2})
        self.assertEqual(rm["imports"], {"json": 1, "os": 1})
        hot = rm["hot_files"]
        self.assertEqual(len(hot), 2)
        self.assertEqual({h["path"]: h["commits"] for h in hot}, {"a.py": 2, "b.py": 2})
        self.assertEqual(hot[0]["path"], "a.py")
        self.assertEqual(rm["entry_points"], [])
        ft = self._files_tsv()
        self.assertEqual(set(ft.keys()), {"git-repo/a.py", "git-repo/b.py"})
        # kopyada .git yok
        kopya = self.space / "sources" / "repos" / "git-repo"
        self.assertTrue((kopya / "a.py").is_file())
        self.assertFalse((kopya / ".git").exists())
        # cmd_repo hot
        h = self.sk.cmd_repo(self.space, "git-repo", hot=True)
        self.assertIn("sıcak dosyalar (git son 200 commit değişikliği; 2 dosya):", h)
        self.assertIn("1. a.py — 2 değişiklik", h)
        self.assertIn("2. b.py — 2 değişiklik", h)
        self.assertIn("sıcak dosyalar (git son 200 commit):", self.sk.cmd_repo(self.space, "git-repo"))
        # sonraki toplu koşu (sources/repos kopyasında .git yok) hot listesini korur
        sonuc2 = self.rd.isle(self.space, sessiz=True)
        self.assertEqual(sonuc2["durum"], "ok")
        rm2 = json.loads((self.space / "index" / "repos" / "git-repo.json").read_text(encoding="utf-8"))
        self.assertEqual(rm2["hot_files"], hot)
        self.assertIn("1. a.py — 2 değişiklik", self.sk.cmd_repo(self.space, "git-repo", hot=True))

    def test_bozuk_git_dizini_os_walk_yedegi(self):
        repo = self.tmp / "sahte-git"
        repo.mkdir()
        (repo / ".git").write_text("gitdir: olmayan-yer\n", encoding="utf-8")
        (repo / "x.py").write_text("def x():\n    return 1\n", encoding="utf-8")
        (repo / "not.txt").write_text("merhaba\n", encoding="utf-8")
        sonuc = self.rd.isle(self.space, repo_dir=repo, slug="sahte-git", sessiz=True)
        self.assertEqual(sonuc["durum"], "ok")
        self.assertFalse(sonuc["git"])
        self.assertEqual(sonuc["files"], 2)
        ft = self._files_tsv()
        self.assertEqual(set(ft.keys()), {"sahte-git/not.txt", "sahte-git/x.py"})
        self.assertNotIn(".git", "".join(ft.keys()))
        rm = json.loads((self.space / "index" / "repos" / "sahte-git.json").read_text(encoding="utf-8"))
        self.assertEqual(rm["hot_files"], [])


# --------------------------------------------------------------------------- #
# 7. tur: geniş metin/kod kapsamı (js/ts/c/yaml/log/svg/Makefile/.npmrc...) + zip_coz
# --------------------------------------------------------------------------- #
JS_KOD = "export function selam() {\n  return 1;\n}\nconst JS_MARKER = 'js-icerik';\n"
SVG_KOD = '<svg xmlns="http://www.w3.org/2000/svg"><text>SVG_MARKER</text></svg>\n'


def zip_yaz(yol: Path, uyeler: dict, sikistirma=zipfile.ZIP_DEFLATED) -> Path:
    """Test için sentetik zip üret: uyeler={uye_adi: str|bytes}."""
    with zipfile.ZipFile(yol, "w", sikistirma) as z:
        for ad, veri in uyeler.items():
            z.writestr(ad, veri)
    return yol


class MetinKapsamiTests(RepoTestBase):
    def test_genis_metin_kod_uzantilari_ve_ikili(self):
        repo = self.tmp / "kapsam-repo"
        (repo / "src").mkdir(parents=True)
        (repo / "src" / "kod.js").write_text(JS_KOD, encoding="utf-8")
        (repo / "src" / "kisalt.min.js").write_text("MIN_JS_MARKER=1;\n", encoding="utf-8")
        (repo / "ayar.yaml").write_text("ad: kapsam\n", encoding="utf-8")
        (repo / "notlar.log").write_text("LOG_SATIRI_123\n", encoding="utf-8")
        (repo / "Makefile").write_text("all:\n\techo merhaba\n", encoding="utf-8")
        (repo / "stil.svg").write_text(SVG_KOD, encoding="utf-8")
        (repo / "veri.jsonl").write_text('{"a": 1}\n', encoding="utf-8")
        (repo / ".npmrc").write_text("registry=https://example.invalid\n", encoding="utf-8")
        (repo / "resim.png").write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" + b"PNG_ZIP_GOVDE_MARKER")
        sonuc = self.rd.isle(self.space, repo_dir=repo, slug="kapsam-repo", sessiz=True)
        self.assertEqual(sonuc["durum"], "ok")
        self.assertEqual((sonuc["files"], sonuc["atlanan"], sonuc["secret"], sonuc["symbols"]),
                         (7, 2, 0, 0))
        d = self.space / "cleaned" / "kapsam-repo"
        meta = json.loads((d / "_meta.json").read_text(encoding="utf-8"))
        self.assertEqual(meta["kind"], "repo")
        self.assertEqual(meta["files"], 7)
        self.assertEqual(meta["langs"], {"text": 2, "js": 1, "jsonl": 1, "log": 1, "svg": 1, "yaml": 1})
        self.assertEqual(meta["symbols"], 0)

        md = (d / "kapsam-repo.md").read_text(encoding="utf-8")
        for beklenen in ("## src/kod.js", "JS_MARKER", "## ayar.yaml", "ad: kapsam",
                         "## notlar.log", "LOG_SATIRI_123", "## Makefile", "echo merhaba",
                         "## stil.svg", "SVG_MARKER", "## veri.jsonl", "## .npmrc"):
            self.assertIn(beklenen, md, beklenen)
        for yasak in ("PNG_ZIP_GOVDE_MARKER", "## resim.png", "## src/kisalt.min.js", "MIN_JS_MARKER"):
            self.assertNotIn(yasak, md, yasak)

        ft = self._files_tsv()
        js = ft["kapsam-repo/src/kod.js"]
        self.assertEqual((js["lang"], js["kind"], js["converted"], js["loc"]), ("js", "text", "1", str(loc(JS_KOD))))
        self.assertEqual((ft["kapsam-repo/ayar.yaml"]["lang"], ft["kapsam-repo/ayar.yaml"]["kind"]), ("yaml", "text"))
        self.assertEqual(ft["kapsam-repo/notlar.log"]["lang"], "log")
        self.assertEqual((ft["kapsam-repo/Makefile"]["lang"], ft["kapsam-repo/Makefile"]["kind"]), ("text", "text"))
        self.assertEqual(ft["kapsam-repo/stil.svg"]["lang"], "svg")
        self.assertEqual(ft["kapsam-repo/.npmrc"]["kind"], "text")
        self.assertEqual(ft["kapsam-repo/veri.jsonl"]["lang"], "jsonl")
        png = ft["kapsam-repo/resim.png"]
        self.assertEqual((png["kind"], png["converted"], png["lang"], png["sha256"]), ("atlandi", "0", "png", ""))
        mjs = ft["kapsam-repo/src/kisalt.min.js"]
        self.assertEqual((mjs["kind"], mjs["converted"]), ("atlandi", "0"))
        # kök haritası: js sayfası dillerde görünür, giriş noktası yok, sembol yok
        rm = json.loads((self.space / "index" / "repos" / "kapsam-repo.json").read_text(encoding="utf-8"))
        self.assertEqual(rm["files"], 7)
        self.assertEqual(rm["entry_points"], [])
        self.assertEqual(rm["top_symbols"], [])
        self.assertIn("js 1", (self.space / "index" / "repo_map.md").read_text(encoding="utf-8"))

    def test_dil_tablosu_genis_kapsam(self):
        gerekli = (" .json .jsonl .ndjson .yaml .yml .toml .ini .cfg .conf .properties .log .xml .xsd "
                   ".xsl .xslt .sql .graphql .gql .proto .js .mjs .cjs .jsx .ts .tsx .vue .svelte .c .h "
                   ".cpp .cc .cxx .hpp .hh .java .kt .kts .scala .go .rs .rb .php .cs .swift .m .mm .r "
                   ".jl .lua .pl .pm .dart .f .f90 .for .vhd .vhdl .sv .asm .s .sh .bash .zsh .bat .cmd "
                   ".ps1 .tex .sty .bib .rst .adoc .org .textile .wiki .mdx .svg .rtf .vtt .srt .diff .patch").split()
        eksik = [e for e in gerekli if e not in self.rd.METIN_UZANTILAR]
        self.assertEqual(eksik, [])
        for e in gerekli:
            dil, sinif = self.rd._dil_bul("ornek" + e)
            self.assertEqual(sinif, "metin", e)
            self.assertTrue(dil, e)
            self.assertFalse(self.rd._ikili_uzanti("ornek" + e), e)   # metin listesi ikiliyi yener
        for ad in ("Makefile", "Dockerfile", "Containerfile", "README", "LICENSE", "COPYING", "NOTICE",
                   "AUTHORS", "CHANGELOG", "CONTRIBUTING", "Gemfile", "Rakefile", "Procfile",
                   "Vagrantfile", "Justfile", ".gitignore", ".gitattributes", ".dockerignore",
                   ".editorconfig", ".npmrc", ".prettierrc", ".babelrc"):
            self.assertEqual(self.rd._dil_bul(ad), ("text", "metin"), ad)
        self.assertEqual(self.rd._dil_bul("x.js"), ("js", "metin"))
        self.assertEqual(self.rd._dil_bul("x.f90"), ("fortran", "metin"))
        self.assertEqual(self.rd._dil_bul("x.patch"), ("diff", "metin"))
        self.assertEqual(self.rd._dil_bul("x.png"), (None, ""))
        self.assertFalse(self.rd._ikili_uzanti("x.svg"))
        self.assertTrue(self.rd._ikili_uzanti("x.png"))
        self.assertTrue(self.rd._ikili_uzanti("x.min.js"))
        self.assertTrue(self.rd._ikili_uzanti("stil.min.css"))
        self.assertTrue(self.rd._ikili_uzanti("x.bin"))

    def test_metin_donustur_sabitleri_birlesir_ve_gercek_uyum(self):
        sahte = types.ModuleType("metin_donustur")
        sahte.GENEL_METIN_UZANTILARI = {".yeniuzanti": "yeni", "ozel": "ozel", ".json": "json"}
        sahte.UZANTISIZ_ADLAR = ["justfile", "taskfile"]
        eski = sys.modules.get("metin_donustur")
        sys.modules["metin_donustur"] = sahte
        try:
            uz, ad = self.rd._uyum_listeleri({".json": "json"}, {"makefile": "text"})
            self.assertEqual(uz[".yeniuzanti"], "yeni")
            self.assertEqual(uz[".ozel"], "ozel")
            self.assertEqual(uz[".json"], "json")
            self.assertEqual(ad["justfile"], "text")
            self.assertEqual(ad["taskfile"], "text")
            self.assertEqual(ad["makefile"], "text")
            self.assertEqual(self.rd._uyum_etiketi("  JS "), "js")
            self.assertEqual(self.rd._uyum_etiketi(123, ".abc"), "abc")
        finally:
            if eski is None:
                sys.modules.pop("metin_donustur", None)
            else:
                sys.modules["metin_donustur"] = eski
        # U1'in gerçek sabitleri varsa modül importunda birleşmiş olmalı (yoksa atlanır)
        try:
            import metin_donustur as md
        except Exception:
            self.skipTest("metin_donustur import edilemedi")
        genel = getattr(md, "GENEL_METIN_UZANTILARI", None)
        if not genel:
            self.skipTest("metin_donustur.GENEL_METIN_UZANTILARI henüz yok (U1 ekleyince koşar)")
        anahtarlar = genel.keys() if isinstance(genel, dict) else list(genel)
        for k in anahtarlar:
            ext = "." + str(k).strip().lower().lstrip(".")
            self.assertIn(ext, self.rd.METIN_UZANTILAR, k)
        adsiz = getattr(md, "UZANTISIZ_ADLAR", None) or {}
        for k in (adsiz.keys() if isinstance(adsiz, dict) else list(adsiz)):
            self.assertIn(str(k).strip().lower(), self.rd.OZEL_ADLAR, k)


class ZipCozTests(RepoTestBase):
    def test_normal_zip_yapi_korunur(self):
        app_b = APP_PY.encode("utf-8")
        env_s = "API_KEY=" + GIZLI_DEGER + "\n"
        z = zip_yaz(self.tmp / "normal.zip", {
            "src/app.py": APP_PY, "README.md": "# Zip\n", "veri.bin": b"\x00\x01\x02", ".env": env_s})
        h = self.tmp / "hedef"
        sonuc = self.rd.zip_coz(z, h)
        self.assertEqual(set(sonuc.keys()), {"dosya", "bayt", "atlanan", "kok_kirpildi"})
        self.assertEqual(sonuc["dosya"], 4)
        self.assertEqual(sonuc["bayt"], len(app_b) + len("# Zip\n") + 3 + len(env_s.encode("utf-8")))
        self.assertEqual(sonuc["atlanan"], [])
        self.assertFalse(sonuc["kok_kirpildi"])
        self.assertEqual((h / "src" / "app.py").read_text(encoding="utf-8"), APP_PY)
        self.assertEqual((h / "README.md").read_text(encoding="utf-8"), "# Zip\n")
        self.assertEqual((h / "veri.bin").read_bytes(), b"\x00\x01\x02")
        self.assertEqual((h / ".env").read_text(encoding="utf-8"), env_s)

    def test_tek_kok_klasor_kirpilir(self):
        z = zip_yaz(self.tmp / "kok.zip", {
            "proje-main/src/app.py": APP_PY, "proje-main/README.md": "# R\n",
            "proje-main/veri.bin": b"\x00", "proje-main/.env": "A=1\n",
            "__MACOSX/proje-main/._app.py": b"x", "proje-main/.DS_Store": b"d"})
        h = self.tmp / "hedef"
        sonuc = self.rd.zip_coz(z, h)
        self.assertTrue(sonuc["kok_kirpildi"])
        self.assertEqual(sonuc["dosya"], 4)
        self.assertEqual(sorted(sonuc["atlanan"]), ["__MACOSX/proje-main/._app.py", "proje-main/.DS_Store"])
        self.assertTrue((h / "src" / "app.py").is_file())
        self.assertTrue((h / "README.md").is_file())
        self.assertTrue((h / "veri.bin").is_file())
        self.assertTrue((h / ".env").is_file())
        self.assertFalse((h / "proje-main").exists())
        self.assertFalse((h / "__MACOSX").exists())

    def test_cok_kok_kirpilmaz(self):
        z = zip_yaz(self.tmp / "cok.zip", {"a/x.txt": "1", "b/y.txt": "2"})
        h = self.tmp / "hedef"
        sonuc = self.rd.zip_coz(z, h)
        self.assertFalse(sonuc["kok_kirpildi"])
        self.assertTrue((h / "a" / "x.txt").is_file())
        self.assertTrue((h / "b" / "y.txt").is_file())

    def test_yol_guvenligi_ve_macosx_atlanir(self):
        z = zip_yaz(self.tmp / "kotu.zip", {
            "../kotu.txt": "k", "a/../../kotu2.txt": "k", "/mutlak.txt": "m", "C:/surucu.txt": "s",
            "..\\ters.txt": "t", "__MACOSX/._x": "x", ".DS_Store": "d", "alt/Thumbs.db": "t",
            "iyi.txt": "iyi", "sub/./ok.txt": "ok"})
        h = self.tmp / "hedef"
        sonuc = self.rd.zip_coz(z, h)
        self.assertEqual(sonuc["dosya"], 2)
        self.assertFalse(sonuc["kok_kirpildi"])
        self.assertEqual(sorted(p.relative_to(h).as_posix() for p in h.rglob("*") if p.is_file()),
                         ["iyi.txt", "sub/ok.txt"])
        self.assertEqual((h / "iyi.txt").read_text(encoding="utf-8"), "iyi")
        self.assertEqual((h / "sub" / "ok.txt").read_text(encoding="utf-8"), "ok")
        atlanan = sonuc["atlanan"]
        self.assertLessEqual(len(atlanan), 20)
        self.assertEqual(len(atlanan), 8)
        for parca in ("kotu.txt", "kotu2.txt", "mutlak.txt", "surucu.txt", "ters.txt",
                      "__MACOSX", ".DS_Store", "Thumbs.db"):
            self.assertTrue(any(parca in a for a in atlanan), parca)
        for disarida in ("kotu.txt", "kotu2.txt", "mutlak.txt", "surucu.txt", "ters.txt"):
            self.assertFalse((self.tmp / disarida).exists(), disarida)
            self.assertFalse((h / disarida).exists(), disarida)
        self.assertFalse((h / "__MACOSX").exists())
        # yardımcı doğrudan: ters bölü, mutlak yol, sürücü, üst dizin
        self.assertIsNone(self.rd._zip_guvenli_yol("..\\ters.txt")[0])
        self.assertIsNone(self.rd._zip_guvenli_yol("a/../../b.txt")[0])
        self.assertIsNone(self.rd._zip_guvenli_yol("/mutlak.txt")[0])
        self.assertIsNone(self.rd._zip_guvenli_yol("C:/surucu.txt")[0])
        self.assertEqual(self.rd._zip_guvenli_yol("alt/./x.txt")[0], ["alt", "x.txt"])
        self.assertIsNone(self.rd._zip_guvenli_yol("__MACOSX/a")[0])

    def test_bozuk_zip_ve_olmayan_zip(self):
        bozuk = self.tmp / "bozuk.zip"
        bozuk.write_bytes(b"bu bir zip degil")
        with self.assertRaisesRegex(ValueError, "geçersiz zip"):
            self.rd.zip_coz(bozuk, self.tmp / "h")
        with self.assertRaisesRegex(ValueError, "geçersiz zip"):
            self.rd.zip_coz(self.tmp / "yok.zip", self.tmp / "h")

    def test_limitler_uye_boyut_ve_bomb(self):
        z = zip_yaz(self.tmp / "kucuk.zip", {"a.txt": "a", "b.txt": "b", "c.txt": "c", "d.txt": "d"})
        with self.assertRaisesRegex(ValueError, r"zip çok büyük: 4 üye"):
            self.rd.zip_coz(z, self.tmp / "h1", max_uyeler=2)
        with self.assertRaisesRegex(ValueError, r"zip çok büyük: 4 üye"):
            self.rd.zip_coz(z, self.tmp / "h2", max_boyut_mb=0)
        # bomb: 11 MB sıfır → deflate oranı > 100x, açılmış > 10 MB
        zb = self.tmp / "bomb.zip"
        with zipfile.ZipFile(zb, "w", zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("bomb.bin", b"0" * (11 * 1024 * 1024))
        hb = self.tmp / "hb"
        with self.assertRaisesRegex(ValueError, "zip bomb şüphesi"):
            self.rd.zip_coz(zb, hb)
        self.assertFalse((hb / "bomb.bin").exists())
        # küçük zip bomb eşiğinin altında kalır (10 MB altı oran kontrolü yok)
        zk = zip_yaz(self.tmp / "kucuk_tekrar.zip", {"tekrar.txt": b"0" * (2 * 1024 * 1024)})
        sk = self.rd.zip_coz(zk, self.tmp / "hk")
        self.assertEqual(sk["dosya"], 1)
        self.assertEqual(sk["bayt"], 2 * 1024 * 1024)

    def test_sifreli_bayrak_reddedilir(self):
        p = self.tmp / "sifreli.zip"
        with zipfile.ZipFile(p, "w", zipfile.ZIP_STORED) as zf:
            zf.writestr("gizli.txt", "sifreli icerik")
        b = bytearray(p.read_bytes())
        for sig, off in ((b"PK\x03\x04", 6), (b"PK\x01\x02", 8)):   # yerel + merkezi başlık bayrağı
            i = b.find(sig)
            self.assertGreaterEqual(i, 0)
            struct.pack_into("<H", b, i + off, struct.unpack_from("<H", b, i + off)[0] | 0x1)
        p.write_bytes(bytes(b))
        with self.assertRaisesRegex(ValueError, "zip şifreli"):
            self.rd.zip_coz(p, self.tmp / "h")

    def test_mevcut_dosyanin_uzerine_yazilmaz(self):
        h = self.tmp / "hedef"
        h.mkdir()
        (h / "a.txt").write_text("eski", encoding="utf-8")
        z = zip_yaz(self.tmp / "a.zip", {"a.txt": "yeni"})
        sonuc = self.rd.zip_coz(z, h)
        self.assertEqual(sonuc["dosya"], 1)
        self.assertEqual((h / "a.txt").read_text(encoding="utf-8"), "eski")
        self.assertEqual((h / "a-2.txt").read_text(encoding="utf-8"), "yeni")
        self.rd.zip_coz(z, h)
        self.assertEqual((h / "a-3.txt").read_text(encoding="utf-8"), "yeni")

    def test_bos_zip(self):
        z = zip_yaz(self.tmp / "bos.zip", {})
        sonuc = self.rd.zip_coz(z, self.tmp / "h")
        self.assertEqual(sonuc, {"dosya": 0, "bayt": 0, "atlanan": [], "kok_kirpildi": False})


class ZipUctanUcaTests(RepoTestBase):
    def test_zip_intake_uctan_uca(self):
        z = zip_yaz(self.tmp / "ornek-proje.zip", {
            "proje-main/src/app.py": APP_PY,
            "proje-main/src/kod.js": JS_KOD,
            "proje-main/README.md": "# Zip Proje\n\nZip icerik.\n",
            "proje-main/.env": "API_KEY=" + GIZLI_DEGER + "\n",
            "proje-main/resim.png": b"\x89PNG\r\n\x1a\n" + b"\x00" + b"PNG_ZIP_GOVDE_MARKER",
            "__MACOSX/._app.py": b"x",
        })
        hedef = self.space / "sources" / "repos" / "zip-repo"
        zs = self.rd.zip_coz(z, hedef)
        self.assertEqual(zs["dosya"], 5)
        self.assertTrue(zs["kok_kirpildi"])
        self.assertEqual(zs["atlanan"], ["__MACOSX/._app.py"])
        self.assertTrue((hedef / "src" / "app.py").is_file())

        sonuc = self.rd.isle(self.space, sessiz=True)
        self.assertEqual(sonuc["durum"], "ok")
        self.assertEqual(len(sonuc["repolar"]), 1)
        r = sonuc["repolar"][0]
        self.assertEqual(r["slug"], "zip-repo")
        self.assertEqual((r["files"], r["atlanan"], r["secret"], r["symbols"]), (3, 1, 1, 1))
        self.assertFalse((hedef / "zip-repo").exists())        # yerinde işlendi, kopya yok
        d = self.space / "cleaned" / "zip-repo"
        md = (d / "zip-repo.md").read_text(encoding="utf-8")
        for beklenen in ("# zip-repo", "## src/app.py", "## def main", "## src/kod.js", "JS_MARKER",
                         "## README.md"):
            self.assertIn(beklenen, md, beklenen)
        for yasak in (GIZLI_DEGER, "PNG_ZIP_GOVDE_MARKER", "## resim.png", "## .env"):
            self.assertNotIn(yasak, md, yasak)
        meta = json.loads((d / "_meta.json").read_text(encoding="utf-8"))
        self.assertEqual(meta["kind"], "repo")
        self.assertEqual(meta["files"], 3)
        self.assertEqual(meta["symbols"], 1)
        self.assertEqual(meta["langs"], {"js": 1, "md": 1, "py": 1})
        self.assertNotIn(GIZLI_DEGER, (d / "_meta.json").read_text(encoding="utf-8"))

        ft = self._files_tsv()
        self.assertEqual(set(ft.keys()), {"zip-repo/.env", "zip-repo/README.md", "zip-repo/resim.png",
                                          "zip-repo/src/app.py", "zip-repo/src/kod.js"})
        self.assertEqual((ft["zip-repo/.env"]["kind"], ft["zip-repo/.env"]["converted"],
                          ft["zip-repo/.env"]["sha256"]), ("secret", "0", ""))
        self.assertEqual((ft["zip-repo/resim.png"]["kind"], ft["zip-repo/resim.png"]["converted"]),
                         ("atlandi", "0"))
        self.assertEqual((ft["zip-repo/src/app.py"]["kind"], ft["zip-repo/src/app.py"]["converted"]),
                         ("code", "1"))
        self.assertEqual((ft["zip-repo/src/kod.js"]["lang"], ft["zip-repo/src/kod.js"]["kind"]),
                         ("js", "text"))
        self.assertNotIn(GIZLI_DEGER, (self.space / "index" / "files.tsv").read_text(encoding="utf-8"))

        rows = self.si.oku(self.space)
        self.assertEqual(len(rows), 1)
        self.assertEqual((rows[0]["book"], rows[0]["path"], rows[0]["name"], rows[0]["type"]),
                         ("zip-repo", "src/app.py", "main", "def"))
        self.assertNotIn(GIZLI_DEGER, (self.space / "index" / "symbols.tsv").read_text(encoding="utf-8"))
        harita = (self.space / "index" / "repo_map.md").read_text(encoding="utf-8")
        for beklenen in ("## zip-repo", "src/app.py", "js 1"):
            self.assertIn(beklenen, harita, beklenen)
        self.assertLessEqual(len((self.space / "index" / "repo_map.md").read_bytes()), 6144)
        self.assertNotIn(GIZLI_DEGER, harita)
        f = self.sk.cmd_repo(self.space, "zip-repo", file="src/app.py")
        self.assertIn("semboller (1):", f)
        self.assertIn("def main", f)


if __name__ == "__main__":
    unittest.main()

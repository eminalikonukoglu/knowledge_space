# -*- coding: utf-8 -*-
"""KOVAN ogutucu (scripts/kovan_grind.py) testleri - P2.

Torch/model GEREKTIRMEZ. Tum kosular gecici mini-space'lerde yapilir
(KOVAN_TEST_TMP veya sistem gecici dizini altinda).
Gercek space'e (varsa runtime/spaces/aero-control; KOVAN_REAL_RAW ile ezilebilir)
yalniz OKUMA amacli dokunulur: kucuk bir test PDF'i pypdf ile ilk 2 sayfadan uretilir;
yoksa sentetik PDF kullanilir.

Kosu (runtime kokunden):
  python -m unittest tests.test_grinder -v

Hiz notu: bazi makinelerde python surec baslatma yavastir (~4-12 sn). Bu yuzden
testlerin cogu kovan_grind'i surec icinde (main() cagrisi) kosar; asama
scriptleri sahte (fake) scriptlerdir ve orkestrasyon testlerinde surec icinde
calistirilir. Gercek alt surec davranisi (run_script: rc, zaman asimi, cikti
akisi, env) ve gercek CLI girisi ayri testlerde alt surecle dogrulanir.

Not: Gercek asama scriptleri (korpus_zemin, marker_runner, ...) testte
DOGRUDAN cagrilmaz; boylece Agent 1'in refactor'undan bagimsiz kalir.
"""
import bz2
import contextlib
import gzip
import importlib.util
import lzma
import io
import json
import tarfile
import zipfile
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

RUNTIME = Path(__file__).resolve().parent.parent
GRIND = RUNTIME / "scripts" / "kovan_grind.py"
TEMPLATES = RUNTIME / "templates"

_env_tmp = os.environ.get("KOVAN_TEST_TMP", "")
if _env_tmp and Path(_env_tmp).is_dir():
    _temp_base = Path(_env_tmp)
else:
    _temp_base = Path(tempfile.gettempdir())

# Gercek space'e goreli (veya KOVAN_REAL_RAW ile) erisilir; yoksa sentetik PDF kullanilir.
REAL_RAW = Path(os.environ.get("KOVAN_REAL_RAW", str(RUNTIME / "spaces" / "aero-control" / "sources" / "raw")))
TRACE_ENV = "KOVAN_GRIND_TEST_TRACE"
MINI_DIRS = ("sources/raw/rejected", "cleaned", "index/vector", "index/fact_cards",
             "outputs/logs", "eval", "inbox")
TEMPLATE_COPIES = (("config.template.yaml", "config.yaml"),
                   ("ontology.template.yaml", "ontology.yaml"),
                   ("persona.template.md", "persona.md"),
                   ("manifest.template.yaml", "manifest.yaml"))


# --------------------------------------------------------------------------- #
# Yardimcilar
# --------------------------------------------------------------------------- #
_MOD = None


def load_grind():
    """scripts/kovan_grind.py'yi modul olarak yukler (top-level main calismaz)."""
    global _MOD
    if _MOD is None:
        spec = importlib.util.spec_from_file_location("kovan_grind_under_test", str(GRIND))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _MOD = mod
    return _MOD


def make_temp_dir(prefix="grind_test_") -> Path:
    return Path(tempfile.mkdtemp(prefix=prefix, dir=str(_temp_base)))


def create_mini_space(root: Path, with_inbox: bool = True) -> Path:
    for sub in MINI_DIRS:
        if sub == "inbox" and not with_inbox:
            continue
        (root / sub).mkdir(parents=True, exist_ok=True)
    for tpl, dst in TEMPLATE_COPIES:
        src = TEMPLATES / tpl
        if src.is_file():
            shutil.copy(src, root / dst)
    return root


def minimal_pdf_bytes(text: str = "KOVAN test", pages: int = 1) -> bytes:
    """Stdlib ile gecerli, kucuk bir PDF uretir (pypdf okuyabilir)."""
    out = bytearray(b"%PDF-1.4\n")
    offsets = {}

    def add(num: int, body: bytes) -> None:
        offsets[num] = len(out)
        out.extend(f"{num} 0 obj\n".encode("ascii"))
        out.extend(body)
        out.extend(b"\nendobj\n")

    kids = " ".join(f"{4 + 2 * i} 0 R" for i in range(pages))
    add(1, b"<< /Type /Catalog /Pages 2 0 R >>")
    add(2, f"<< /Type /Pages /Kids [{kids}] /Count {pages} >>".encode("ascii"))
    add(3, b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    for i in range(pages):
        page_num, cont_num = 4 + 2 * i, 5 + 2 * i
        add(page_num, (f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
                       f"/Contents {cont_num} 0 R /Resources << /Font << /F1 3 0 R >> >> >>").encode("ascii"))
        stream = f"BT /F1 18 Tf 72 720 Td (Sayfa {i + 1}: {text}) Tj ET".encode("ascii")
        add(cont_num, b"<< /Length " + str(len(stream)).encode("ascii") + b" >>\nstream\n" + stream + b"\nendstream")
    xref = len(out)
    max_num = 3 + 2 * pages
    out.extend(f"xref\n0 {max_num + 1}\n".encode("ascii"))
    out.extend(b"0000000000 65535 f \n")
    for num in range(1, max_num + 1):
        out.extend(f"{offsets[num]:010d} 00000 n \n".encode("ascii"))
    out.extend(f"trailer\n<< /Size {max_num + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode("ascii"))
    return bytes(out)


def extract_real_small_pdf(dest: Path, max_pages: int = 2) -> bool:
    """Gercek space'teki raw PDF'lerden birinin ilk 2 sayfasini pypdf ile cikarir."""
    try:
        from pypdf import PdfReader, PdfWriter
    except Exception:
        return False
    if not REAL_RAW.is_dir():
        return False
    for pdf in sorted(REAL_RAW.glob("*.pdf")):
        try:
            reader = PdfReader(str(pdf))
            if len(reader.pages) == 0:
                continue
            writer = PdfWriter()
            for pg in reader.pages[:max_pages]:
                writer.add_page(pg)
            dest.parent.mkdir(parents=True, exist_ok=True)
            with open(dest, "wb") as f:
                writer.write(f)
            if dest.stat().st_size > 0 and dest.read_bytes()[:5] == b"%PDF-":
                return True
        except Exception:
            continue
    return False


_real_small_cache = {}


def make_good_pdf(dest: Path, variant: int = 1) -> bytes:
    """Gecerli kucuk PDF yazar. variant=1: mumkunse gercek raw'dan ilk 2 sayfa."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    if variant == 1:
        if "real" not in _real_small_cache:
            probe = make_temp_dir("grind_pdf_")
            ok = extract_real_small_pdf(probe / "real.pdf", 2)
            _real_small_cache["real"] = (probe / "real.pdf").read_bytes() if ok else None
            shutil.rmtree(probe, ignore_errors=True)
        if _real_small_cache["real"]:
            dest.write_bytes(_real_small_cache["real"])
            return _real_small_cache["real"]
    data = minimal_pdf_bytes(f"KOVAN test varyant {variant}", pages=1 + (variant % 2))
    dest.write_bytes(data)
    return data


def read_status(space: Path) -> dict:
    return json.loads((space / "outputs" / "logs" / "grind_status.json").read_text(encoding="utf-8"))


def read_state(space: Path) -> dict:
    p = space / "outputs" / "logs" / "grind_state.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.is_file() else {}


def read_log(space: Path) -> str:
    p = space / "outputs" / "logs" / "grind.log"
    return p.read_text(encoding="utf-8") if p.is_file() else ""


def read_trace(path: Path) -> list:
    if not path.is_file():
        return []
    return [json.loads(ln) for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip()]


def make_docx_bytes(paragraphs=("Merhaba docx",), table=None) -> bytes:
    """Stdlib zipfile ile gecerli, kucuk bir .docx uretir (word/document.xml)."""
    import io
    import zipfile as _zipfile
    from xml.sax.saxutils import escape as _esc

    def _p(txt, style=None):
        ppr = f'<w:pPr><w:pStyle w:val="{style}"/></w:pPr>' if style else ""
        return f"<w:p>{ppr}<w:r><w:t>{_esc(txt)}</w:t></w:r></w:p>"

    body = "".join(_p(t) for t in paragraphs)
    if table:
        rows = []
        for row in table:
            cells = "".join(f"<w:tc>{_p(str(c))}</w:tc>" for c in row)
            rows.append(f"<w:tr>{cells}</w:tr>")
        body += "<w:tbl>" + "".join(rows) + "</w:tbl>"
    doc = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
           '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
           f"<w:body>{body}</w:body></w:document>")
    buf = io.BytesIO()
    with _zipfile.ZipFile(buf, "w", _zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", '<?xml version="1.0"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"/>')
        z.writestr("word/document.xml", doc)
    return buf.getvalue()


# --------------------------------------------------------------------------- #
# Sahte (fake) asama scriptleri - torch/model yok, sadece stdlib
# --------------------------------------------------------------------------- #
TRACE_SNIPPET = r'''
import json as _json, os as _os, sys as _sys
_tp = _os.environ.get("KOVAN_GRIND_TEST_TRACE")
if _tp:
    with open(_tp, "a", encoding="utf-8") as _f:
        _f.write(_json.dumps({"script": _os.path.basename(__file__), "argv": _sys.argv[1:],
                              "space": _os.environ.get("KOVAN_SPACE"), "exe": _sys.executable,
                              "cwd": _os.getcwd()}, ensure_ascii=False) + "\n")
'''

FAKE_SCRIPTS = {
    "korpus_zemin.py": "print('fake verify ok')\n",
    "marker_runner.py": r'''
import os
from pathlib import Path
space = Path(os.environ.get("KOVAN_SPACE", ""))
for p in sorted((space / "sources" / "raw").glob("*.pdf")):
    d = space / "cleaned" / p.stem
    d.mkdir(parents=True, exist_ok=True)
    md = d / (p.stem + ".md")
    if not md.exists():
        md.write_text("# " + p.stem + "\n\n<!-- s.1 -->\nmetin\n", encoding="utf-8")
print("fake convert ok", len(list((space / "sources" / "raw").glob("*.pdf"))), "pdf")
''',
    "metin_donustur.py": r'''
import os
from pathlib import Path
space = Path(os.environ.get("KOVAN_SPACE", ""))
raw = space / "sources" / "raw"
n = 0
for p in sorted(raw.iterdir()):
    if p.is_file() and p.suffix.lower() in (".txt", ".md", ".docx"):
        slug = p.stem.lower().replace(" ", "-")
        d = space / "cleaned" / slug
        d.mkdir(parents=True, exist_ok=True)
        md = d / (slug + ".md")
        if not md.exists():
            md.write_text("# " + slug + "\n\n<!-- s.1 -->\nmetin\n", encoding="utf-8")
        n += 1
print("fake metin ok", n)
''',
    "build_vector_index.py": r'''
import os
from pathlib import Path
space = Path(os.environ.get("KOVAN_SPACE", ""))
clean = space / "cleaned"
vec = space / "index" / "vector"
vec.mkdir(parents=True, exist_ok=True)
all_lines = []
for d in sorted(clean.iterdir()):
    if not d.is_dir():
        continue
    lines = ['{"book": "%s", "p0": 1, "p1": 1, "text": "a"}' % d.name,
             '{"book": "%s", "p0": 2, "p1": 2, "text": "b"}' % d.name]
    (vec / (d.name + ".meta.jsonl")).write_text("\n".join(lines) + "\n", encoding="utf-8")
    all_lines.extend(lines)
(vec / "_all.meta.jsonl").write_text("\n".join(all_lines) + "\n", encoding="utf-8")
print("fake vector ok", len(all_lines))
''',
    "batch_extract.py": r'''
import json, os
from pathlib import Path
space = Path(os.environ.get("KOVAN_SPACE", ""))
logs = space / "outputs" / "logs"
books = sorted(d.name for d in (space / "cleaned").iterdir() if d.is_dir())
with open(logs / "graph_entities.jsonl", "w", encoding="utf-8") as f:
    for b in books:
        f.write(json.dumps({"name": "kavram-" + b, "type": "KAVRAM", "desc": "deneme", "file": b}) + "\n")
print("fake graph ok", len(books))
''',
    "graf_norm.py": r'''
import os, shutil
from pathlib import Path
space = Path(os.environ.get("KOVAN_SPACE", ""))
logs = space / "outputs" / "logs"
src, dst = logs / "graph_entities.jsonl", logs / "graph_entities_clean.jsonl"
if src.exists():
    shutil.copyfile(src, dst)
else:
    dst.write_text("", encoding="utf-8")
print("fake norm ok")
''',
    "build_fact_cards.py": r'''
import os
from pathlib import Path
space = Path(os.environ.get("KOVAN_SPACE", ""))
out = space / "index" / "fact_cards"
out.mkdir(parents=True, exist_ok=True)
src = space / "outputs" / "logs" / "graph_entities_clean.jsonl"
n = len([ln for ln in (src.read_text(encoding="utf-8").splitlines() if src.exists() else []) if ln.strip()])
(out / "cards.jsonl").write_text("".join('{"name": "k%d"}\n' % i for i in range(n)), encoding="utf-8")
(out / "cards.npy").write_bytes(b"FAKE-NPY-" + b"x" * 64)
print("fake cards ok", n)
''',
    "space_pack.py": "print('fake pack ok')\n",
}


def make_fake_scripts(dirpath: Path, overrides=None, include_pack: bool = True, skip=()) -> Path:
    if dirpath.exists():
        shutil.rmtree(dirpath)
    dirpath.mkdir(parents=True, exist_ok=True)
    scripts = dict(FAKE_SCRIPTS)
    if not include_pack:
        scripts.pop("space_pack.py", None)
    if overrides:
        scripts.update(overrides)
    for name in skip:
        scripts.pop(name, None)
    for name, body in scripts.items():
        (dirpath / name).write_text(TRACE_SNIPPET + "\n" + body, encoding="utf-8")
    return dirpath


class FakeRunner:
    """run_script yerine gecen, sahte scriptleri surec icinde calistiran kosucu.

    Gercek alt surec davranisi (rc / zaman asimi / cikti akisi) ayri testlerde
    gercek subprocess ile dogrulanir; burada orkestrasyon mantigi test edilir.
    Ozel isaretler: '# FAKE:FAIL <rc>' -> rc ile basarisiz; '# FAKE:TIMEOUT' -> zaman asimi.
    """

    def __init__(self, trace_path=None):
        self.trace_path = trace_path

    def __call__(self, script, args, env, timeout_s, log, tag=""):
        script = Path(script)
        if not script.is_file():
            return {"ok": False, "rc": None, "note": f"script yok: {script.name}", "error": True}
        src = script.read_text(encoding="utf-8")
        if self.trace_path is not None:
            entry = {"script": script.name, "argv": [str(a) for a in args],
                     "space": env.get("KOVAN_SPACE"), "cwd": str(script.parent),
                     "timeout": timeout_s, "tag": tag}
            with open(self.trace_path, "a", encoding="utf-8") as f:
                f.write(json.dumps(entry, ensure_ascii=False) + "\n")
        if "# FAKE:TIMEOUT" in src:
            log.write(f"script bitti: {script.name} rc=None sure=0.0s (zaman asimi)", tag)
            return {"ok": False, "rc": None, "note": f"zaman asimi ({int(timeout_s)} sn)", "error": True}
        tail, rc = [], 0
        old_argv = sys.argv[:]
        old_space = os.environ.get("KOVAN_SPACE")
        buf = io.StringIO()
        try:
            sys.argv = [str(script)] + [str(a) for a in args]
            os.environ["KOVAN_SPACE"] = env.get("KOVAN_SPACE", "")
            with contextlib.redirect_stdout(buf):
                exec(compile(src, str(script), "exec"), {"__file__": str(script), "__name__": "__main__"})
        except SystemExit as e:
            rc = e.code if isinstance(e.code, int) else (0 if e.code is None else 1)
        except Exception as e:  # noqa: BLE001
            rc = 1
            buf.write(f"istisna: {type(e).__name__}: {e}\n")
        finally:
            sys.argv = old_argv
            if old_space is None:
                os.environ.pop("KOVAN_SPACE", None)
            else:
                os.environ["KOVAN_SPACE"] = old_space
        for ln in buf.getvalue().splitlines():
            tail.append(ln)
            log.write("    | " + ln, tag)
        m = re.search(r"#\s*FAKE:FAIL\s+(\d+)", src)
        if rc == 0 and m:
            rc = int(m.group(1))
        if rc == 0:
            return {"ok": True, "rc": 0, "note": "tamam", "error": False}
        last = next((x.strip() for x in reversed(tail) if x.strip()), "")
        note = f"rc={rc}" + (f" | son satir: {last[:160]}" if last else "")
        return {"ok": False, "rc": rc, "note": note, "error": True}


class GrinderTestBase(unittest.TestCase):
    def setUp(self):
        self.tmp = make_temp_dir()
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def new_space(self, name="space", with_inbox=True) -> Path:
        return create_mini_space(self.tmp / name, with_inbox=with_inbox)

    def run_inproc(self, space: Path, *args):
        """kovan_grind.main()'i ayni surecte kosar; (rc, stdout+stderr) doner."""
        mod = load_grind()
        buf = io.StringIO()
        argv = ["--space", str(space), *[str(a) for a in args]]
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
            rc = mod.main(argv)
        return rc, buf.getvalue()

    def use_fake_runner(self, trace_path=None) -> FakeRunner:
        mod = load_grind()
        runner = FakeRunner(trace_path)
        old = mod.run_script
        mod.run_script = runner
        self.addCleanup(setattr, mod, "run_script", old)
        return runner

    def trace_file(self) -> Path:
        return self.tmp / "trace.jsonl"


# --------------------------------------------------------------------------- #
# 1) Intake testleri
# --------------------------------------------------------------------------- #
class IntakeTests(GrinderTestBase):
    def test_intake_once_all_buckets_cli(self):
        """Gercek CLI (alt surec): saglam PDF + .txt + gorsel (.png), bozuk PDF ve durum dosyasi (7. tur)."""
        space = self.new_space()
        inbox = space / "inbox"
        good = "Uçuş Notları ışık.pdf"  # bosluk + Turkce karakter
        make_good_pdf(inbox / good, variant=1)
        (inbox / "bozuk.pdf").write_bytes(b"not a pdf")
        (inbox / "notlar.txt").write_text("merhaba", encoding="utf-8")
        (inbox / "resim.png").write_bytes(b"\x89PNG\r\n\x1a\n")  # gorsel uzantisi: desteklenen (kabul)

        env = os.environ.copy()
        env["PYTHONIOENCODING"] = "utf-8"
        r = subprocess.run([sys.executable, str(GRIND), "--space", str(space), "--inbox", str(inbox),
                            "--once", "--skip-vector", "--skip-graph", "--skip-cards",
                            "--stages", "intake,status"],
                           capture_output=True, text=True, encoding="utf-8", errors="replace",
                           env=env, timeout=180)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

        # saglam PDF -> sources/raw
        self.assertTrue((space / "sources" / "raw" / good).is_file())
        self.assertFalse((inbox / good).exists())
        # .txt desteklenen format -> sources/raw
        self.assertTrue((space / "sources" / "raw" / "notlar.txt").is_file())
        self.assertEqual((space / "sources" / "raw" / "notlar.txt").read_text(encoding="utf-8"), "merhaba")
        # .png artik gorsel olarak desteklenir (intake kabul -> sources/raw; donusumu metin_donustur yapar)
        self.assertTrue((space / "sources" / "raw" / "resim.png").is_file())
        self.assertFalse((inbox / "_desteklenmeyen").exists())
        # bozuk PDF -> rejected/on_kontrol
        self.assertTrue((space / "sources" / "raw" / "rejected" / "on_kontrol" / "bozuk.pdf").is_file())
        self.assertFalse((space / "sources" / "raw" / "bozuk.pdf").exists())
        # inbox bosaldi
        self.assertEqual([p.name for p in inbox.iterdir() if p.is_file()], [])

        st = read_status(space)
        for key in ("updated_at", "pid", "cycle", "mode", "stages", "inbox_pending", "counts", "recent_errors"):
            self.assertIn(key, st)
        self.assertEqual(st["mode"], "once")
        self.assertEqual(st["cycle"], 1)
        self.assertIsInstance(st["pid"], int)
        self.assertEqual(list(st["stages"].keys()), ["intake", "status"])
        entry = st["stages"]["intake"]
        for k in ("ok", "started", "duration_s", "rc", "note"):
            self.assertIn(k, entry)
        self.assertTrue(entry["ok"])
        self.assertEqual(entry["rc"], 0)
        self.assertEqual(entry["note"], "alinan=3 kopya=0 red=1 desteklenmeyen=0")
        self.assertEqual(st["inbox_pending"], 0)
        self.assertEqual(st["counts"], {"raw_pdf": 1, "raw_docs": 3, "cleaned_md": 0, "chunks": 0,
                                        "entities": 0, "cards": 0})
        self.assertEqual(st["recent_errors"], [])

        log = read_log(space)
        self.assertIn("OGUTUCU BASLADI", log)
        self.assertIn("intake: alindi", log)
        self.assertIn("intake: alindi: resim.png", log)
        self.assertIn("PDF imzasi yok", log)
        self.assertNotIn("desteklenmeyen format", log)
        self.assertFalse((space / "outputs" / "logs" / "grind.lock").exists())

    def test_txt_md_docx_accepted_and_txt_dedupe(self):
        """txt/md/docx kabul; txt icin sha256 dedupe (mevcut raw'a ve ayni tura karsi)."""
        space = self.new_space()
        inbox = space / "inbox"
        (inbox / "notlar.txt").write_text("aynı içerik", encoding="utf-8")
        (inbox / "zz-kopya.txt").write_text("aynı içerik", encoding="utf-8")  # sirali taramada sonra -> kopya
        (inbox / "ozet.md").write_text("# Özet\n\nmetin\n", encoding="utf-8")
        (inbox / "belge.docx").write_bytes(make_docx_bytes(["Merhaba docx"]))
        rc, out = self.run_inproc(space, "--once", "--stages", "intake,status")
        self.assertEqual(rc, 0, out)
        raw = space / "sources" / "raw"
        self.assertTrue((raw / "notlar.txt").is_file())
        self.assertTrue((raw / "ozet.md").is_file())
        self.assertTrue((raw / "belge.docx").is_file())
        self.assertTrue((inbox / "_kopyalar" / "zz-kopya.txt").is_file())
        st = read_status(space)
        self.assertEqual(st["stages"]["intake"]["note"], "alinan=3 kopya=1 red=0 desteklenmeyen=0")
        self.assertEqual(st["counts"]["raw_pdf"], 0)
        self.assertEqual(st["counts"]["raw_docs"], 3)
        self.assertIn("kopya, atla: zz-kopya.txt", read_log(space))

        # mevcut raw non-pdf dosyayla ayni icerik, farkli ad -> kopya
        (inbox / "ozet-kopya.md").write_text("# Özet\n\nmetin\n", encoding="utf-8")
        rc, out = self.run_inproc(space, "--once", "--stages", "intake,status")
        self.assertEqual(rc, 0, out)
        self.assertTrue((inbox / "_kopyalar" / "ozet-kopya.md").is_file())
        self.assertEqual(read_status(space)["stages"]["intake"]["note"], "alinan=0 kopya=1 red=0 desteklenmeyen=0")
        self.assertIn("mevcut 3 dosya ozeti tarandi", read_log(space))

    def test_docx_invalid_and_empty_text_rejected(self):
        """Bozuk docx (PK yok / word/document.xml yok), 0 byte ve yalniz bosluk -> on_kontrol."""
        space = self.new_space()
        inbox = space / "inbox"
        (inbox / "bozuk.docx").write_bytes(b"bu bir docx degil")
        # gecerli zip ama word/document.xml yok
        import zipfile as _zipfile
        with _zipfile.ZipFile(inbox / "eksik.docx", "w") as z:
            z.writestr("word/baska.xml", "<x/>")
        (inbox / "bos.txt").write_bytes(b"")
        (inbox / "bosluk.md").write_text("  \n\t\n", encoding="utf-8")
        rc, out = self.run_inproc(space, "--once", "--stages", "intake,status")
        self.assertEqual(rc, 0, out)
        rej = space / "sources" / "raw" / "rejected" / "on_kontrol"
        for name in ("bozuk.docx", "eksik.docx", "bos.txt", "bosluk.md"):
            self.assertTrue((rej / name).is_file(), name)
            self.assertFalse((space / "sources" / "raw" / name).exists(), name)
        st = read_status(space)
        self.assertEqual(st["stages"]["intake"]["note"], "alinan=0 kopya=0 red=4 desteklenmeyen=0")
        self.assertEqual(st["counts"]["raw_docs"], 0)
        log = read_log(space)
        self.assertIn("DOCX gecersiz", log)
        self.assertIn("0 byte", log)
        self.assertIn("yalniz bosluk", log)

    def test_txt_name_collision_gets_suffix(self):
        space = self.new_space()
        raw = space / "sources" / "raw"
        (raw / "notlar.txt").write_text("eski icerik", encoding="utf-8")
        (space / "inbox" / "notlar.txt").write_text("yeni icerik", encoding="utf-8")
        rc, out = self.run_inproc(space, "--once", "--stages", "intake,status")
        self.assertEqual(rc, 0, out)
        self.assertEqual((raw / "notlar.txt").read_text(encoding="utf-8"), "eski icerik")
        self.assertEqual((raw / "notlar_2.txt").read_text(encoding="utf-8"), "yeni icerik")
        self.assertIn("ad cakismasi", read_log(space))
        self.assertEqual(read_status(space)["counts"]["raw_docs"], 2)

    def test_duplicate_hash_goes_to_kopyalar(self):
        space = self.new_space()
        self.use_fake_runner()
        inbox = space / "inbox"
        name = "kitap.pdf"
        make_good_pdf(inbox / name, variant=2)
        rc, out = self.run_inproc(space, "--once", "--stages", "intake,status")
        self.assertEqual(rc, 0, out)
        self.assertTrue((space / "sources" / "raw" / name).is_file())

        # ayni icerik tekrar inbox'a (farkli adla da olsa hash ayni)
        shutil.copyfile(space / "sources" / "raw" / name, inbox / "kopya-ad.pdf")
        rc, out = self.run_inproc(space, "--once", "--stages", "intake,status")
        self.assertEqual(rc, 0, out)
        raws = sorted(p.name for p in (space / "sources" / "raw").glob("*.pdf"))
        self.assertEqual(raws, [name])
        self.assertTrue((inbox / "_kopyalar" / "kopya-ad.pdf").is_file())
        st = read_status(space)
        self.assertEqual(st["counts"]["raw_pdf"], 1)
        self.assertIn("kopya=1", st["stages"]["intake"]["note"])
        self.assertIn("kopya, atla", read_log(space))

        # ayni ad + ayni icerik yine kopya -> _kopyalar/kitap.pdf
        shutil.copyfile(space / "sources" / "raw" / name, inbox / name)
        self.run_inproc(space, "--once", "--stages", "intake,status")
        self.assertTrue((inbox / "_kopyalar" / "kitap.pdf").is_file())
        self.assertEqual(sorted(p.name for p in (space / "sources" / "raw").glob("*.pdf")), [name])

        # _kopyalar icinde ad cakismasi -> kopya-ad_2.pdf
        shutil.copyfile(space / "sources" / "raw" / name, inbox / "kopya-ad.pdf")
        self.run_inproc(space, "--once", "--stages", "intake,status")
        self.assertTrue((inbox / "_kopyalar" / "kopya-ad_2.pdf").is_file())
        self.assertEqual(sorted(p.name for p in (space / "sources" / "raw").glob("*.pdf")), [name])

        # ayni kosuda iki ayni PDF: biri alinir, digeri kopya
        make_good_pdf(inbox / "yeni.pdf", variant=5)
        shutil.copyfile(inbox / "yeni.pdf", inbox / "yeni2.pdf")  # sirali taramada yeni.pdf once gelir
        self.run_inproc(space, "--once", "--stages", "intake,status")
        raws = sorted(p.name for p in (space / "sources" / "raw").glob("*.pdf"))
        self.assertEqual(raws, [name, "yeni.pdf"])
        self.assertTrue((inbox / "_kopyalar" / "yeni2.pdf").is_file())

    def test_intake_en_cok_eskiden_yeniye_alir_kalani_birakir(self):
        space = self.new_space()
        inbox = space / "inbox"
        for i, ad in enumerate(("c", "a", "b")):            # geliş sırası: c, a, b
            (inbox / f"{ad}.txt").write_text(f"metin {ad}", encoding="utf-8")
            os.utime(inbox / f"{ad}.txt", (1000 + i, 1000 + i))
        rc, out = self.run_inproc(space, "--once", "--stages", "intake,status", "--intake-en-cok", "2")
        self.assertEqual(rc, 0, out)
        self.assertEqual([p.name for p in inbox.iterdir() if p.is_file()], ["b.txt"])
        self.assertIn("1 dosya sonraki tura kaldi", read_log(space))
        self.run_inproc(space, "--once", "--stages", "intake,status", "--intake-en-cok", "2")
        self.assertEqual(sorted(p.name for p in (space / "sources" / "raw").iterdir() if p.is_file()), ["a.txt", "b.txt", "c.txt"])

    def test_intake_en_cok_dogrudan_konudaki_eseri_one_alir(self):
        space, mod = self.new_space(), load_grind()
        inbox, tl = space / "inbox", mod._load_helper("toplu_liste")
        liste = tl.Liste(space.parent / "baska-kitaplik" / "outputs" / "collecting" / "toplu" / "x.sqlite")
        puanlar, eserler = {"a": 2, "b": 3, "c": 2, "d": 3}, {}
        liste.sonuc_yaz("arXiv", "s", "1", [{"id": ad, "eser": f"eser {ad}", "yazar": "", "site": "arXiv", "url": f"https://x/{ad}",
                                             "sayfa_url": "", "lisans": "", "kullanim": "acik"} for ad in puanlar])
        liste.guncelle([{**e, "durum": "teslim", "puan": puanlar[e["id"]], "sha256": f"sha-{e['id']}"} for e in liste.al(puanlar)])
        for ad in puanlar:
            eserler[ad] = {"slug": ad, "sha256": f"sha-{ad}"}
        for i, ad in enumerate(("a", "b", "c", "d", "elle")):      # geliş sırası; "elle" araştırmadan gelmedi
            (inbox / f"{ad}.txt").write_text(f"metin {ad}", encoding="utf-8")
            os.utime(inbox / f"{ad}.txt", (1000 + i, 1000 + i))
        sira = lambda: [p.stem for p in mod.intake_sirasi(space, mod.inbox_files(inbox))]
        self.assertEqual(sira(), ["a", "b", "c", "d", "elle"])     # kimlik kaydı yok: yalnız geliş sırası
        (space / "kimlikler.json").write_text(json.dumps({"eserler": eserler}), encoding="utf-8")
        self.assertEqual(sira(), ["b", "d", "elle", "a", "c"])
        bozuk = liste.yol.with_name("bozuk.sqlite")
        bozuk.write_bytes(b"sqlite degil" * 100)
        self.assertEqual(sira(), ["b", "d", "elle", "a", "c"])
        rc, out = self.run_inproc(space, "--once", "--stages", "intake,status", "--intake-en-cok", "3")
        self.assertEqual(rc, 0, out)
        self.assertEqual(sorted(p.stem for p in inbox.iterdir() if p.is_file()), ["a", "c"])

    def test_degismeyen_raw_dosyasi_yeniden_okunmaz(self):
        space, mod = self.new_space(), load_grind()
        raw = space / "sources" / "raw"
        raw.mkdir(parents=True, exist_ok=True)
        (raw / "a.txt").write_text("bir", encoding="utf-8")
        (raw / "b.txt").write_text("iki", encoding="utf-8")
        ilk, asil, okunan = mod.raw_ozetleri(space, raw), mod.sha256_file, []
        mod.sha256_file = lambda p: (okunan.append(p.name), asil(p))[1]
        self.addCleanup(setattr, mod, "sha256_file", asil)
        self.assertEqual((mod.raw_ozetleri(space, raw), okunan), (ilk, []))
        (raw / "b.txt").write_text("değişti", encoding="utf-8")
        yeni = mod.raw_ozetleri(space, raw)
        self.assertEqual((okunan, sorted(yeni.values())), (["b.txt"], ["a.txt", "b.txt"]))
        self.assertEqual(yeni[asil(raw / "b.txt")], "b.txt")

    def test_name_collision_gets_suffix(self):
        space = self.new_space()
        raw = space / "sources" / "raw"
        old_bytes = make_good_pdf(raw / "makale.pdf", variant=3)
        new_bytes = make_good_pdf(space / "inbox" / "makale.pdf", variant=4)
        self.assertNotEqual(old_bytes, new_bytes)
        rc, out = self.run_inproc(space, "--once", "--stages", "intake,status")
        self.assertEqual(rc, 0, out)
        self.assertEqual((raw / "makale.pdf").read_bytes(), old_bytes)
        self.assertEqual((raw / "makale_2.pdf").read_bytes(), new_bytes)
        self.assertIn("ad cakismasi", read_log(space))
        self.assertEqual(read_status(space)["counts"]["raw_pdf"], 2)

    def test_zero_byte_pdf_rejected(self):
        space = self.new_space()
        (space / "inbox" / "bos.pdf").write_bytes(b"")
        rc, out = self.run_inproc(space, "--once", "--stages", "intake,status")
        self.assertEqual(rc, 0, out)
        self.assertTrue((space / "sources" / "raw" / "rejected" / "on_kontrol" / "bos.pdf").is_file())
        self.assertFalse((space / "sources" / "raw" / "bos.pdf").exists())
        self.assertIn("0 byte", read_log(space))

    def test_missing_inbox_warns_and_does_not_create(self):
        space = self.new_space(with_inbox=False)
        rc, out = self.run_inproc(space, "--once", "--stages", "intake,status")
        self.assertEqual(rc, 0, out)
        self.assertFalse((space / "inbox").exists())
        st = read_status(space)
        self.assertEqual(st["stages"]["intake"]["note"], "inbox yok, bos")
        self.assertEqual(st["inbox_pending"], 0)

    def test_explicit_inbox_and_empty_second_cycle(self):
        space = self.new_space()
        custom = self.tmp / "baska_inbox"
        custom.mkdir()
        make_good_pdf(custom / "a.pdf", variant=2)
        rc, out = self.run_inproc(space, "--once", "--inbox", custom, "--stages", "intake,status")
        self.assertEqual(rc, 0, out)
        self.assertTrue((space / "sources" / "raw" / "a.pdf").is_file())
        # varsayilan inbox (bos) ikinci turda "bos" gecer
        rc, out = self.run_inproc(space, "--once", "--stages", "intake,status")
        self.assertEqual(rc, 0, out)
        self.assertEqual(read_status(space)["stages"]["intake"]["note"], "bos")
        self.assertEqual(read_status(space)["cycle"], 2)


# --------------------------------------------------------------------------- #
# 2) Kilit testleri
# --------------------------------------------------------------------------- #
class LockTests(GrinderTestBase):
    def test_live_pid_lock_rejected(self):
        space = self.new_space()
        logs = space / "outputs" / "logs"
        live = {"pid": os.getpid(), "started_at": "2026-12-21T10:00:00+03:00", "host": "test"}
        (logs / "grind.lock").write_text(json.dumps(live), encoding="utf-8")
        rc, out = self.run_inproc(space, "--once", "--stages", "intake,status")
        self.assertEqual(rc, 2, out)
        self.assertIn("baska kosu aktif", out.lower())
        self.assertFalse((logs / "grind_status.json").exists())
        self.assertEqual(json.loads((logs / "grind.lock").read_text(encoding="utf-8"))["pid"], os.getpid())

    def test_stale_pid_lock_taken_over(self):
        space = self.new_space()
        logs = space / "outputs" / "logs"
        # hizli biten bir surecin olu pid'i
        if os.name == "nt":
            proc = subprocess.Popen(["cmd", "/c", "exit"], stdin=subprocess.DEVNULL,
                                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        else:
            proc = subprocess.Popen(["/bin/true"], stdin=subprocess.DEVNULL,
                                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        proc.wait(timeout=30)
        dead_pid = proc.pid
        mod = load_grind()
        self.assertFalse(mod.pid_alive(dead_pid))
        self.assertTrue(mod.pid_alive(os.getpid()))
        (logs / "grind.lock").write_text(json.dumps({"pid": dead_pid, "started_at": "x", "host": "h"}),
                                         encoding="utf-8")
        rc, out = self.run_inproc(space, "--once", "--stages", "intake,status")
        self.assertEqual(rc, 0, out)
        self.assertTrue((logs / "grind_status.json").is_file())
        self.assertFalse((logs / "grind.lock").exists())

    def test_corrupt_lock_file_treated_as_stale(self):
        space = self.new_space()
        logs = space / "outputs" / "logs"
        (logs / "grind.lock").write_text("bu json degil {{{", encoding="utf-8")
        rc, out = self.run_inproc(space, "--once", "--stages", "intake,status")
        self.assertEqual(rc, 0, out)
        self.assertFalse((logs / "grind.lock").exists())
        self.assertTrue((logs / "grind_status.json").is_file())


# --------------------------------------------------------------------------- #
# 3) Watch / status / log rotasyonu / CLI
# --------------------------------------------------------------------------- #
class WatchStatusTests(GrinderTestBase):
    def test_watch_max_cycles(self):
        space = self.new_space()
        make_good_pdf(space / "inbox" / "a.pdf", variant=2)
        rc, out = self.run_inproc(space, "--watch", "--poll", "0", "--max-cycles", "2",
                                  "--stages", "intake,status")
        self.assertEqual(rc, 0, out)
        st = read_status(space)
        self.assertEqual(st["mode"], "watch")
        self.assertEqual(st["cycle"], 2)
        self.assertEqual(read_state(space)["cycle"], 2)
        log = read_log(space)
        self.assertIn("tur 1 basladi", log)
        self.assertIn("tur 2 basladi", log)
        self.assertIn("OGUTUCU BITTI", log)
        self.assertFalse((space / "outputs" / "logs" / "grind.lock").exists())
        # ilk turda alindi, ikinci tur bos
        self.assertEqual(st["stages"]["intake"]["note"], "bos")
        self.assertTrue((space / "sources" / "raw" / "a.pdf").is_file())

    def test_status_command(self):
        space = self.new_space()
        # hic kosu yokken
        rc, out = self.run_inproc(space, "--status")
        self.assertEqual(rc, 0, out)
        self.assertIn("henuz yok", out)
        self.assertIn("canli sayimlar", out)
        self.assertFalse((space / "outputs" / "logs" / "grind_status.json").exists())

        make_good_pdf(space / "inbox" / "a.pdf", variant=2)
        make_good_pdf(space / "inbox" / "b.pdf", variant=3)
        self.run_inproc(space, "--once", "--stages", "intake,status")
        make_good_pdf(space / "inbox" / "c.pdf", variant=4)
        status_file = space / "outputs" / "logs" / "grind_status.json"
        before = status_file.read_text(encoding="utf-8")
        rc, out = self.run_inproc(space, "--status")
        self.assertEqual(rc, 0, out)
        self.assertEqual(status_file.read_text(encoding="utf-8"), before)  # durum dosyasi degismedi
        self.assertEqual(read_state(space)["cycle"], 1)                    # tur artmadi
        self.assertIn("asamalar", out)
        self.assertIn("intake", out)
        self.assertIn("raw_pdf=2", out)
        self.assertIn("bekleyen: 1", out)
        self.assertIn("c.pdf", out)
        self.assertIn("kilit: yok", out)

    def test_log_rotation(self):
        space = self.new_space()
        logs = space / "outputs" / "logs"
        big = b"x" * (5 * 1024 * 1024 + 100)
        (logs / "grind.log").write_bytes(big)
        rc, out = self.run_inproc(space, "--once", "--stages", "intake,status")
        self.assertEqual(rc, 0, out)
        self.assertTrue((logs / "grind.log.1").is_file())
        self.assertEqual((logs / "grind.log.1").stat().st_size, len(big))
        new_size = (logs / "grind.log").stat().st_size
        self.assertGreater(new_size, 0)
        self.assertLess(new_size, 100_000)
        self.assertIn("OGUTUCU BASLADI", (logs / "grind.log").read_text(encoding="utf-8"))

    def test_invalid_usage(self):
        # --space zorunlu (gomulu varsayilan yok)
        mod = load_grind()
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
            rc = mod.main(["--once"])
        self.assertEqual(rc, 2)
        # olmayan space
        rc, out = self.run_inproc(self.tmp / "yok-boyle-bir-yer", "--once")
        self.assertEqual(rc, 2)
        self.assertIn("space klasoru bulunamadi", out)
        # bilinmeyen asama
        space = self.new_space("space2")
        rc, out = self.run_inproc(space, "--once", "--stages", "intake,sacma")
        self.assertEqual(rc, 2)
        self.assertIn("bilinmeyen asama", out)
        self.assertFalse((space / "outputs" / "logs" / "grind.lock").exists())


# --------------------------------------------------------------------------- #
# 4) Gercek alt surec davranisi: run_script
# --------------------------------------------------------------------------- #
RUN_SCRIPT_STAGE = r'''
import json, os, sys
print("satir1", flush=True)
print("ARGV=" + json.dumps(sys.argv[1:], ensure_ascii=False), flush=True)
print("KOVAN_SPACE=" + os.environ.get("KOVAN_SPACE", ""), flush=True)
print("PYTHONIOENCODING=" + os.environ.get("PYTHONIOENCODING", ""), flush=True)
mode = sys.argv[1] if len(sys.argv) > 1 else "ok"
if mode == "fail":
    print("hata satiri", flush=True)
    sys.exit(3)
if mode == "sleep":
    import time
    print("uyuyor", flush=True)
    time.sleep(60)
'''


class RunScriptTests(GrinderTestBase):
    def test_run_script_real_subprocess(self):
        mod = load_grind()
        sdir = self.tmp / "s"
        sdir.mkdir()
        script = sdir / "asama.py"
        script.write_text(RUN_SCRIPT_STAGE, encoding="utf-8")
        space = self.new_space()
        env = os.environ.copy()
        env["KOVAN_SPACE"] = str(space)
        env["PYTHONIOENCODING"] = "utf-8"
        log = mod.GrindLog(space / "outputs" / "logs" / "grind.log", echo=False)

        # eksik script -> surec baslatmadan hata
        res = mod.run_script(sdir / "yok.py", [], env, 5, log, "[t]")
        self.assertFalse(res["ok"])
        self.assertTrue(res["error"])
        self.assertEqual(res["note"], "script yok: yok.py")

        # basarili kosu: cikti satir satir loga, env/argumanlar gecer
        res = mod.run_script(script, ["ok", "x y"], env, 60, log, "[t]")
        self.assertTrue(res["ok"], res)
        self.assertEqual(res["rc"], 0)
        self.assertEqual(res["note"], "tamam")
        self.assertFalse(res["error"])
        text = log.path.read_text(encoding="utf-8")
        self.assertIn("    | satir1", text)
        self.assertIn('    | ARGV=["ok", "x y"]', text)
        self.assertIn(f"    | KOVAN_SPACE={space}", text)
        self.assertIn("    | PYTHONIOENCODING=utf-8", text)

        # rc != 0: hata izole edilir, son satir nota eklenir
        res = mod.run_script(script, ["fail"], env, 60, log, "[t]")
        self.assertFalse(res["ok"])
        self.assertTrue(res["error"])
        self.assertEqual(res["rc"], 3)
        self.assertIn("rc=3", res["note"])
        self.assertIn("hata satiri", res["note"])

        # zaman asimi: surec oldurulur, ok=False, rc=None
        t0 = time.time()
        res = mod.run_script(script, ["sleep"], env, 1, log, "[t]")
        elapsed = time.time() - t0
        self.assertFalse(res["ok"])
        self.assertTrue(res["error"])
        self.assertIsNone(res["rc"])
        self.assertIn("zaman asimi", res["note"])
        self.assertLess(elapsed, 30)
        self.assertIn("zaman asimi", log.path.read_text(encoding="utf-8"))


# --------------------------------------------------------------------------- #
# 5) Orkestrasyon (sahte scriptler): sira, env, skip, kart kapisi, hata izolasyonu
# --------------------------------------------------------------------------- #
ALL = ["intake", "verify", "convert", "vector", "graph", "norm", "cards", "pack", "status"]


class PipelineTests(GrinderTestBase):
    def fake(self, **kw) -> Path:
        return make_fake_scripts(self.tmp / "fake_scripts", **kw)

    def run_pipe(self, space: Path, *args):
        self.use_fake_runner(self.trace_file())
        return self.run_inproc(space, *args)

    def test_full_pipeline_order_env_args_and_cards_gate(self):
        space = self.new_space()
        fake = self.fake()
        make_good_pdf(space / "inbox" / "kitap-bir.pdf", variant=1)
        make_good_pdf(space / "inbox" / "kitap-iki.pdf", variant=2)

        rc, out = self.run_pipe(space, "--once", "--scripts-dir", fake)
        self.assertEqual(rc, 0, out)
        tr = read_trace(self.trace_file())
        self.assertEqual([t["script"] for t in tr],
                         ["korpus_zemin.py", "marker_runner.py", "metin_donustur.py",
                          "build_vector_index.py",
                          "batch_extract.py", "graf_norm.py", "build_fact_cards.py", "space_pack.py"])
        for t in tr:
            self.assertEqual(Path(t["space"]).resolve(), space.resolve())
            self.assertEqual(Path(t["cwd"]).resolve(), fake.resolve())
        by = {t["script"]: t for t in tr}
        self.assertEqual(by["metin_donustur.py"]["argv"], [str(space.resolve())])
        self.assertEqual(by["batch_extract.py"]["argv"], ["--batch-size", "5", "--workers", "48"])
        self.assertEqual(by["space_pack.py"]["argv"], [str(space.resolve()), "--onbellek"])

        st = read_status(space)
        self.assertEqual(list(st["stages"].keys()), ALL)
        for name, e in st["stages"].items():
            self.assertTrue(e["ok"], f"{name}: {e}")
        self.assertEqual(st["stages"]["cards"]["note"], "yeniden uretildi (cards.npy yok)")
        self.assertEqual(st["counts"], {"raw_pdf": 2, "raw_docs": 2, "cleaned_md": 2, "chunks": 4,
                                        "entities": 2, "cards": 2})
        self.assertEqual(st["inbox_pending"], 0)
        self.assertEqual(st["recent_errors"], [])
        self.assertEqual(sorted(read_state(space)["cards"]["books"]), ["kitap-bir", "kitap-iki"])
        self.assertFalse((space / "outputs" / "logs" / "grind.lock").exists())
        log = read_log(space)
        self.assertIn("fake convert ok 2 pdf", log)      # alt surec ciktisi loga satir satir yazildi
        self.assertIn("    | fake cards ok 2", log)

        # 2. tur: yeni kitap yok -> kartlar "gerek yok" ile atlanir
        self.trace_file().unlink()
        rc, out = self.run_pipe(space, "--once", "--scripts-dir", fake)
        self.assertEqual(rc, 0, out)
        tr2 = [t["script"] for t in read_trace(self.trace_file())]
        self.assertNotIn("build_fact_cards.py", tr2)
        self.assertEqual(tr2, ["korpus_zemin.py", "marker_runner.py", "metin_donustur.py",
                               "build_vector_index.py",
                               "batch_extract.py", "graf_norm.py", "space_pack.py"])
        st2 = read_status(space)
        self.assertTrue(st2["stages"]["cards"]["ok"])
        self.assertIsNone(st2["stages"]["cards"]["rc"])
        self.assertIn("gerek yok", st2["stages"]["cards"]["note"])
        self.assertEqual(st2["cycle"], 2)

        # 3. tur: yeni PDF -> yeni kitap -> kartlar yeniden uretilir
        self.trace_file().unlink()
        make_good_pdf(space / "inbox" / "kitap-uc.pdf", variant=3)
        rc, out = self.run_pipe(space, "--once", "--scripts-dir", fake)
        self.assertEqual(rc, 0, out)
        tr3 = [t["script"] for t in read_trace(self.trace_file())]
        self.assertIn("build_fact_cards.py", tr3)
        st3 = read_status(space)
        self.assertIn("yeni kitap: kitap-uc", st3["stages"]["cards"]["note"])
        self.assertEqual(st3["counts"]["cleaned_md"], 3)
        self.assertEqual(st3["counts"]["entities"], 3)
        self.assertEqual(st3["counts"]["cards"], 3)
        self.assertEqual(sorted(read_state(space)["cards"]["books"]), ["kitap-bir", "kitap-iki", "kitap-uc"])

    def test_skip_flags(self):
        space = self.new_space()
        fake = self.fake()
        make_good_pdf(space / "inbox" / "a.pdf", variant=2)
        rc, out = self.run_pipe(space, "--once", "--scripts-dir", fake, "--skip-vector", "--skip-graph",
                                "--skip-cards")
        self.assertEqual(rc, 0, out)
        tr = [t["script"] for t in read_trace(self.trace_file())]
        self.assertEqual(tr, ["korpus_zemin.py", "marker_runner.py", "metin_donustur.py",
                              "graf_norm.py", "space_pack.py"])
        st = read_status(space)
        self.assertEqual(st["stages"]["vector"]["note"], "atlandi (--skip-vector)")
        self.assertEqual(st["stages"]["graph"]["note"], "atlandi (--skip-graph)")
        self.assertEqual(st["stages"]["cards"]["note"], "atlandi (--skip-cards)")
        self.assertTrue(st["stages"]["vector"]["ok"])
        self.assertIsNone(st["stages"]["vector"]["rc"])
        self.assertEqual(st["recent_errors"], [])
        self.assertFalse((space / "index" / "fact_cards" / "cards.npy").exists())
        self.assertNotIn("cards", read_state(space))  # skip -> temel alinmadi

        # skip kalkinca (cards.npy yok) kartlar yine calisir
        self.trace_file().unlink()
        rc, out = self.run_pipe(space, "--once", "--scripts-dir", fake)
        self.assertEqual(rc, 0, out)
        tr2 = [t["script"] for t in read_trace(self.trace_file())]
        self.assertIn("build_fact_cards.py", tr2)
        st2 = read_status(space)
        self.assertIn("cards.npy yok", st2["stages"]["cards"]["note"])

    def test_workers_and_no_pack_script(self):
        space = self.new_space()
        fake = self.fake(include_pack=False)
        rc, out = self.run_pipe(space, "--once", "--scripts-dir", fake, "--workers", "3",
                                "--stages", "graph,pack,status")
        self.assertEqual(rc, 0, out)
        tr = read_trace(self.trace_file())
        self.assertEqual([t["script"] for t in tr], ["batch_extract.py"])
        self.assertEqual(tr[0]["argv"], ["--batch-size", "5", "--workers", "3"])
        st = read_status(space)
        self.assertEqual(st["stages"]["pack"]["note"], "space_pack.py yok, atlandi")
        self.assertTrue(st["stages"]["pack"]["ok"])

    def test_cards_baseline_with_existing_cards(self):
        space = self.new_space()
        fake = self.fake()
        # mevcut space benzeri: bir kitap + kartlar hazir, grind_state yok
        (space / "cleaned" / "eski-kitap").mkdir(parents=True)
        (space / "cleaned" / "eski-kitap" / "eski-kitap.md").write_text("# eski\n", encoding="utf-8")
        (space / "index" / "fact_cards" / "cards.npy").write_bytes(b"NPY" * 10)
        (space / "index" / "fact_cards" / "cards.jsonl").write_text('{"name": "x"}\n', encoding="utf-8")

        rc, out = self.run_pipe(space, "--once", "--scripts-dir", fake, "--stages", "cards,status")
        self.assertEqual(rc, 0, out)
        self.assertEqual(read_trace(self.trace_file()), [])  # build_fact_cards cagrilmadi
        st = read_status(space)
        self.assertIn("temel alindi", st["stages"]["cards"]["note"])
        self.assertEqual(read_state(space)["cards"]["books"], ["eski-kitap"])

        # yeni kitap eklenince kartlar calisir
        (space / "cleaned" / "yeni-kitap").mkdir(parents=True)
        (space / "cleaned" / "yeni-kitap" / "yeni-kitap.md").write_text("# yeni\n", encoding="utf-8")
        rc, out = self.run_pipe(space, "--once", "--scripts-dir", fake, "--stages", "cards,status")
        self.assertEqual(rc, 0, out)
        tr = read_trace(self.trace_file())
        self.assertEqual([t["script"] for t in tr], ["build_fact_cards.py"])
        self.assertIn("yeni kitap: yeni-kitap", read_status(space)["stages"]["cards"]["note"])
        self.assertEqual(read_state(space)["cards"]["books"], ["eski-kitap", "yeni-kitap"])

        # sonraki tur: gerek yok
        self.trace_file().unlink()
        self.run_pipe(space, "--once", "--scripts-dir", fake, "--stages", "cards,status")
        self.assertEqual(read_trace(self.trace_file()), [])
        self.assertIn("gerek yok", read_status(space)["stages"]["cards"]["note"])

    def test_cards_graf_imzasi_degisince_yeniden_uretilir(self):
        """D34/S-6: kısmi grafla kart → graf büyür → cards 'gerek yok' DEMEZ, yeniden üretir."""
        space = self.new_space()
        fake = self.fake()
        make_good_pdf(space / "inbox" / "a.pdf", variant=2)
        rc, out = self.run_pipe(space, "--once", "--scripts-dir", fake)
        self.assertEqual(rc, 0, out)
        self.assertIn("build_fact_cards.py", [t["script"] for t in read_trace(self.trace_file())])
        state = read_state(space)
        sig1 = state["cards"]["graph_sig"]
        self.assertEqual(sig1["entities_n"], 1)           # fake graf_norm 1 satır yazdı
        self.assertEqual(sig1["edges_n"], 0)
        self.assertEqual(sig1["kaynak"], ["graph_entities_clean.jsonl"])
        self.assertEqual(len(sig1["sha1"]), 12)

        # graf değişmedi → gerek yok, build_fact_cards çağrılmaz
        self.trace_file().unlink()
        rc, out = self.run_pipe(space, "--once", "--scripts-dir", fake, "--stages", "cards,status")
        self.assertEqual(rc, 0, out)
        self.assertEqual(read_trace(self.trace_file()), [])
        self.assertIn("gerek yok", read_status(space)["stages"]["cards"]["note"])

        # graf büyüdü (yeni varlık satırı) → cards yeniden üretir
        clean = space / "outputs" / "logs" / "graph_entities_clean.jsonl"
        clean.write_text(clean.read_text(encoding="utf-8")
                         + json.dumps({"name": "kavram-yeni", "type": "KAVRAM", "file": "a"}) + "\n",
                         encoding="utf-8")
        if self.trace_file().exists():
            self.trace_file().unlink()
        rc, out = self.run_pipe(space, "--once", "--scripts-dir", fake, "--stages", "cards,status")
        self.assertEqual(rc, 0, out)
        tr = [t["script"] for t in read_trace(self.trace_file())]
        self.assertEqual(tr, ["build_fact_cards.py"])
        st = read_status(space)
        self.assertIn("graf degisti", st["stages"]["cards"]["note"])
        self.assertIn("yeniden uretildi", st["stages"]["cards"]["note"])
        sig2 = read_state(space)["cards"]["graph_sig"]
        self.assertEqual(sig2["entities_n"], 2)
        self.assertNotEqual(sig1["sha1"], sig2["sha1"])

        # bir tur daha: graf aynı → gerek yok
        if self.trace_file().exists():
            self.trace_file().unlink()
        rc, out = self.run_pipe(space, "--once", "--scripts-dir", fake, "--stages", "cards,status")
        self.assertEqual(rc, 0, out)
        self.assertEqual(read_trace(self.trace_file()), [])
        self.assertIn("gerek yok", read_status(space)["stages"]["cards"]["note"])

        # yalnız edges clean eklenince de imza değişir → yeniden üretir
        (space / "outputs" / "logs" / "graph_edges_clean.jsonl").write_text(
            json.dumps({"from": "kavram-yeni", "to": "kavram-a", "type": "ETKILER"}) + "\n",
            encoding="utf-8")
        if self.trace_file().exists():
            self.trace_file().unlink()
        rc, out = self.run_pipe(space, "--once", "--scripts-dir", fake, "--stages", "cards,status")
        self.assertEqual(rc, 0, out)
        self.assertIn("build_fact_cards.py", [t["script"] for t in read_trace(self.trace_file())])
        self.assertIn("graf degisti", read_status(space)["stages"]["cards"]["note"])
        sig3 = read_state(space)["cards"]["graph_sig"]
        self.assertEqual(sig3["edges_n"], 1)
        self.assertEqual(sig3["kaynak"], ["graph_entities_clean.jsonl", "graph_edges_clean.jsonl"])

    def test_vector_failure_skips_graph_others_continue(self):
        space = self.new_space()
        fake = self.fake(overrides={"build_vector_index.py": "# FAKE:FAIL 3\nprint('vektor patladi')\n"})
        make_good_pdf(space / "inbox" / "a.pdf", variant=2)
        rc, out = self.run_pipe(space, "--once", "--scripts-dir", fake)
        # S-7: vector (ve bagimli graph) ok=False -> surec rc=1
        self.assertEqual(rc, 1, out)
        tr = [t["script"] for t in read_trace(self.trace_file())]
        self.assertNotIn("batch_extract.py", tr)
        self.assertEqual(tr, ["korpus_zemin.py", "marker_runner.py", "metin_donustur.py",
                              "build_vector_index.py",
                              "graf_norm.py", "build_fact_cards.py", "space_pack.py"])
        st = read_status(space)
        self.assertFalse(st["stages"]["vector"]["ok"])
        self.assertEqual(st["stages"]["vector"]["rc"], 3)
        self.assertIn("vektor patladi", st["stages"]["vector"]["note"])
        self.assertFalse(st["stages"]["graph"]["ok"])
        self.assertIsNone(st["stages"]["graph"]["rc"])
        self.assertEqual(st["stages"]["graph"]["note"], "atlandi: vector basarisiz")
        self.assertTrue(st["stages"]["norm"]["ok"])
        self.assertTrue(st["stages"]["cards"]["ok"])
        self.assertEqual(len(st["recent_errors"]), 1)  # dependency-skip hata sayilmaz
        self.assertEqual(st["recent_errors"][0]["stage"], "vector")
        self.assertEqual(st["recent_errors"][0]["rc"], 3)
        self.assertIn("HATA", read_log(space))

    def test_verify_failure_still_converts(self):
        space = self.new_space()
        fake = self.fake(overrides={"korpus_zemin.py": "# FAKE:FAIL 2\n"})
        make_good_pdf(space / "inbox" / "a.pdf", variant=2)
        rc, out = self.run_pipe(space, "--once", "--scripts-dir", fake,
                                "--skip-vector", "--skip-graph", "--skip-cards")
        # S-7: verify ok=False -> rc=1; diger asamalar yine kosar
        self.assertEqual(rc, 1, out)
        tr = [t["script"] for t in read_trace(self.trace_file())]
        self.assertEqual(tr, ["korpus_zemin.py", "marker_runner.py", "metin_donustur.py",
                              "graf_norm.py", "space_pack.py"])
        st = read_status(space)
        self.assertFalse(st["stages"]["verify"]["ok"])
        self.assertEqual(st["stages"]["verify"]["rc"], 2)
        self.assertTrue(st["stages"]["convert"]["ok"])
        self.assertEqual([e["stage"] for e in st["recent_errors"]], ["verify"])
        # --allow-partial: eski davranis (asama hata verse de rc=0)
        rc2, out2 = self.run_pipe(space, "--once", "--scripts-dir", fake, "--allow-partial",
                                  "--skip-vector", "--skip-graph", "--skip-cards")
        self.assertEqual(rc2, 0, out2)

    def test_timeout_result_is_isolated(self):
        space = self.new_space()
        fake = self.fake(overrides={"marker_runner.py": "# FAKE:TIMEOUT\n"})
        make_good_pdf(space / "inbox" / "a.pdf", variant=2)
        rc, out = self.run_pipe(space, "--once", "--scripts-dir", fake, "--stage-timeout", "1",
                                "--skip-vector", "--skip-graph", "--skip-cards")
        # S-7: convert zaman asimi (ok=False) -> rc=1
        self.assertEqual(rc, 1, out)
        tr = [t["script"] for t in read_trace(self.trace_file())]
        self.assertIn("graf_norm.py", tr)   # timeout sonrasi sonraki asamalar devam etti
        st = read_status(space)
        self.assertFalse(st["stages"]["convert"]["ok"])
        self.assertIsNone(st["stages"]["convert"]["rc"])
        self.assertIn("zaman asimi", st["stages"]["convert"]["note"])
        self.assertTrue(st["stages"]["norm"]["ok"])
        self.assertEqual(st["recent_errors"][-1]["stage"], "convert")
        self.assertIn("zaman asimi", st["recent_errors"][-1]["note"])
        self.assertFalse((space / "outputs" / "logs" / "grind.lock").exists())

    def test_missing_script_and_recent_errors_last_five(self):
        space = self.new_space()
        fail = "# FAKE:FAIL 1\nprint('bozuk')\n"
        fake = self.fake(overrides={"korpus_zemin.py": fail, "marker_runner.py": fail,
                                    "build_vector_index.py": fail, "graf_norm.py": fail,
                                    "build_fact_cards.py": fail, "space_pack.py": fail})
        make_good_pdf(space / "inbox" / "a.pdf", variant=2)
        rc, out = self.run_pipe(space, "--once", "--scripts-dir", fake)
        self.assertEqual(rc, 1, out)   # S-7: asamalar ok=False -> rc=1
        st = read_status(space)
        # verify, convert, vector, (graph atlandi), norm, cards, pack -> 6 hata -> son 5
        self.assertEqual(len(st["recent_errors"]), 5)
        self.assertEqual([e["stage"] for e in st["recent_errors"]],
                         ["convert", "vector", "norm", "cards", "pack"])
        self.assertEqual(st["stages"]["vector"]["rc"], 1)

        # eksik script: zarif hata + sonraki asamalar devam eder
        space2 = self.new_space("space2")
        fake2 = self.fake(skip=("graf_norm.py",))
        if self.trace_file().exists():
            self.trace_file().unlink()
        make_good_pdf(space2 / "inbox" / "a.pdf", variant=2)
        rc, out = self.run_pipe(space2, "--once", "--scripts-dir", fake2, "--skip-cards")
        self.assertEqual(rc, 1, out)   # S-7: eksik script (norm ok=False) -> rc=1
        st2 = read_status(space2)
        self.assertFalse(st2["stages"]["norm"]["ok"])
        self.assertEqual(st2["stages"]["norm"]["note"], "script yok: graf_norm.py")
        self.assertIn("build_vector_index.py", [t["script"] for t in read_trace(self.trace_file())])
        self.assertEqual([e["stage"] for e in st2["recent_errors"]], ["norm"])

    def test_non_pdf_pipeline_txt_md_docx_end_to_end(self):
        """txt/md/docx kaynaklar intake -> convert(metin_donustur) -> vector/graph/norm/cards/pack hattina girer."""
        space = self.new_space()
        fake = self.fake()
        inbox = space / "inbox"
        (inbox / "notlar.txt").write_text("Makine ogrenmesi notlari", encoding="utf-8")
        (inbox / "ozet.md").write_text("# Özet\n\ndikkat mekanizmasi\n", encoding="utf-8")
        (inbox / "belge.docx").write_bytes(make_docx_bytes(["Transformer", "self-attention"]))
        rc, out = self.run_pipe(space, "--once", "--scripts-dir", fake)
        self.assertEqual(rc, 0, out)
        tr = read_trace(self.trace_file())
        scripts = [t["script"] for t in tr]
        self.assertEqual(scripts, ["korpus_zemin.py", "marker_runner.py", "metin_donustur.py",
                                   "build_vector_index.py", "batch_extract.py", "graf_norm.py",
                                   "build_fact_cards.py", "space_pack.py"])
        by = {t["script"]: t for t in tr}
        self.assertEqual(by["metin_donustur.py"]["argv"], [str(space.resolve())])
        st = read_status(space)
        self.assertEqual(st["stages"]["convert"]["note"], "tamam")
        self.assertTrue(st["stages"]["convert"]["ok"])
        self.assertEqual(st["stages"]["intake"]["note"], "alinan=3 kopya=0 red=0 desteklenmeyen=0")
        self.assertEqual(st["counts"], {"raw_pdf": 0, "raw_docs": 3, "cleaned_md": 3, "chunks": 6,
                                        "entities": 3, "cards": 3})
        self.assertIn("fake metin ok 3", read_log(space))
        for slug in ("notlar", "ozet", "belge"):
            self.assertTrue((space / "cleaned" / slug / f"{slug}.md").is_file(), slug)

    def test_convert_stage_runs_real_metin_donustur(self):
        """convert asamasi gercek metin_donustur.py'yi <space> argumaniyla kosar (fake marker ile)."""
        space = self.new_space()
        fake = make_fake_scripts(self.tmp / "fake_scripts2", skip=("metin_donustur.py",))
        shutil.copyfile(RUNTIME / "scripts" / "metin_donustur.py", fake / "metin_donustur.py")
        shutil.copyfile(RUNTIME / "scripts" / "kovan_paths.py", fake / "kovan_paths.py")
        inbox = space / "inbox"
        (inbox / "Ders Notları.txt").write_text("Birinci sayfa\fİkinci sayfa", encoding="utf-8")
        (inbox / "makale.docx").write_bytes(make_docx_bytes(["Giris paragrafi"], table=[["A", "B"], ["1", "2"]]))
        self.use_fake_runner(self.trace_file())
        rc, out = self.run_inproc(space, "--once", "--stages", "intake,convert,status",
                                  "--scripts-dir", fake)
        self.assertEqual(rc, 0, out)
        md = space / "cleaned" / "ders-notlari" / "ders-notlari.md"
        self.assertTrue(md.is_file())
        text = md.read_text(encoding="utf-8")
        self.assertIn("# ders-notlari", text)
        self.assertIn("<!-- s.1 -->", text)
        self.assertIn("<!-- s.2 -->", text)
        self.assertIn("İkinci sayfa", text)
        docx_md = (space / "cleaned" / "makale" / "makale.md").read_text(encoding="utf-8")
        self.assertIn("Giris paragrafi", docx_md)
        self.assertIn("A | B", docx_md)
        st = read_status(space)
        self.assertTrue(st["stages"]["convert"]["ok"], st["stages"]["convert"])
        self.assertEqual(st["stages"]["convert"]["note"], "tamam")
        self.assertEqual(st["counts"]["raw_docs"], 2)
        self.assertEqual(st["counts"]["cleaned_md"], 2)
        self.assertIn("METIN DONUSTUR: islenen=2 atlanan=0 hatali=0", read_log(space))

    def test_convert_partial_failure_reports_both_substeps(self):
        """metin_donustur basarisiz, marker basarili -> convert ok=false, rc metin'den, sonraki asamalar surer."""
        space = self.new_space()
        fake = self.fake(overrides={"metin_donustur.py": "# FAKE:FAIL 4\nprint('metin patladi')\n"})
        make_good_pdf(space / "inbox" / "a.pdf", variant=2)
        rc, out = self.run_pipe(space, "--once", "--scripts-dir", fake, "--skip-vector",
                                "--skip-graph", "--skip-cards")
        # S-7: convert ok=False -> rc=1
        self.assertEqual(rc, 1, out)
        tr = [t["script"] for t in read_trace(self.trace_file())]
        self.assertEqual(tr, ["korpus_zemin.py", "marker_runner.py", "metin_donustur.py",
                              "graf_norm.py", "space_pack.py"])
        st = read_status(space)
        self.assertFalse(st["stages"]["convert"]["ok"])
        self.assertEqual(st["stages"]["convert"]["rc"], 4)
        self.assertIn("metin: rc=4", st["stages"]["convert"]["note"])
        self.assertIn("metin patladi", st["stages"]["convert"]["note"])
        self.assertTrue(st["stages"]["norm"]["ok"])
        self.assertEqual([e["stage"] for e in st["recent_errors"]], ["convert"])

    def test_watch_uses_state_cycle_counter(self):
        space = self.new_space()
        fake = self.fake()
        self.run_pipe(space, "--once", "--scripts-dir", fake, "--stages", "intake,status")
        self.assertEqual(read_state(space)["cycle"], 1)
        if self.trace_file().exists():
            self.trace_file().unlink()
        rc, out = self.run_pipe(space, "--watch", "--poll", "0", "--max-cycles", "3",
                                "--scripts-dir", fake, "--stages", "intake,status")
        self.assertEqual(rc, 0, out)
        st = read_status(space)
        self.assertEqual(st["cycle"], 4)
        self.assertEqual(st["mode"], "watch")
        log = read_log(space)
        self.assertIn("tur 2 basladi", log)
        self.assertIn("tur 4 basladi", log)


PARCA_MARKER = r'''
import os, sys
from pathlib import Path
args = sys.argv[1:]
parca = 0
if "--parca" in args:
    parca = int(args[args.index("--parca") + 1])
space = Path(os.environ.get("KOVAN_SPACE", ""))
raw = space / "sources" / "raw"
bekleyen = []
for p in sorted(raw.glob("*.pdf")):
    md = space / "cleaned" / p.stem / (p.stem + ".md")
    if not md.exists():
        bekleyen.append(p)
if parca > 0:
    bekleyen = bekleyen[:parca]
for p in bekleyen:
    d = space / "cleaned" / p.stem
    d.mkdir(parents=True, exist_ok=True)
    (d / (p.stem + ".md")).write_text("# " + p.stem + "\n\n<!-- s.1 -->\nmetin\n", encoding="utf-8")
print("fake parca marker ok", len(bekleyen))
'''


class ConvertParcaTests(GrinderTestBase):
    """S-7/D37: --convert-parca N ile bekleyen PDF'ler en çok N'lik parçalarla işlenir."""

    def test_convert_parca_1_uc_pdf_uc_cagri_state_kaydi(self):
        space = self.new_space()
        fake = make_fake_scripts(self.tmp / "fake_parca", overrides={"marker_runner.py": PARCA_MARKER})
        for i, ad in enumerate(("a.pdf", "b.pdf", "c.pdf"), 1):
            make_good_pdf(space / "inbox" / ad, variant=i)
        self.use_fake_runner(self.trace_file())
        rc, out = self.run_inproc(space, "--once", "--stages", "intake,convert,status",
                                  "--scripts-dir", fake, "--convert-parca", "1")
        self.assertEqual(rc, 0, out)
        tr = read_trace(self.trace_file())
        marker_calls = [t for t in tr if t["script"] == "marker_runner.py"]
        self.assertEqual(len(marker_calls), 3)                 # 3 PDF → 3 parça çağrısı
        self.assertEqual([t["argv"] for t in marker_calls], [["--parca", "1"]] * 3)
        self.assertEqual([t["script"] for t in tr if t["script"] != "marker_runner.py"],
                         ["metin_donustur.py"])
        for slug in ("a", "b", "c"):
            self.assertTrue((space / "cleaned" / slug / f"{slug}.md").is_file(), slug)
        st = read_status(space)
        self.assertTrue(st["stages"]["convert"]["ok"], st["stages"]["convert"])
        self.assertEqual(st["counts"]["cleaned_md"], 3)
        cp = read_state(space)["convert_parca"]
        self.assertEqual(cp["tur"], 3)
        self.assertEqual(cp["kalan"], 0)
        self.assertTrue(cp["ok"])
        log = read_log(space)
        self.assertIn("convert: pdf parcasi 1 bitti | bekleyen 3 -> 2", log)
        self.assertIn("convert: pdf parcasi 3 bitti | bekleyen 1 -> 0", log)

    def test_convert_parca_varsayilan_tek_cagri(self):
        space = self.new_space()
        fake = make_fake_scripts(self.tmp / "fake_parca40", overrides={"marker_runner.py": PARCA_MARKER})
        for i, ad in enumerate(("a.pdf", "b.pdf"), 1):
            make_good_pdf(space / "inbox" / ad, variant=i)
        self.use_fake_runner(self.trace_file())
        rc, out = self.run_inproc(space, "--once", "--stages", "intake,convert,status",
                                  "--scripts-dir", fake)
        self.assertEqual(rc, 0, out)
        marker_calls = [t for t in read_trace(self.trace_file()) if t["script"] == "marker_runner.py"]
        self.assertEqual([t["argv"] for t in marker_calls], [["--parca", "200"]])
        self.assertEqual(read_state(space)["convert_parca"]["tur"], 1)

    def test_convert_parca_0_eski_davranis_argsiz_tek_cagri(self):
        space = self.new_space()
        fake = make_fake_scripts(self.tmp / "fake_parca0", overrides={"marker_runner.py": PARCA_MARKER})
        make_good_pdf(space / "inbox" / "a.pdf", variant=2)
        self.use_fake_runner(self.trace_file())
        rc, out = self.run_inproc(space, "--once", "--stages", "intake,convert,status",
                                  "--scripts-dir", fake, "--convert-parca", "0")
        self.assertEqual(rc, 0, out)
        marker_calls = [t for t in read_trace(self.trace_file()) if t["script"] == "marker_runner.py"]
        self.assertEqual([t["argv"] for t in marker_calls], [[]])
        self.assertNotIn("convert_parca", read_state(space))

    def test_convert_parca_zaman_asiminda_durur_sonraki_cagri_devam_eder(self):
        space = self.new_space()
        # ilk parça: timeout (hiç ilerleme yok) → döngü tek çağrıda durur, rc=1
        fake = make_fake_scripts(self.tmp / "fake_parca_to",
                                 overrides={"marker_runner.py": "# FAKE:TIMEOUT\n"})
        for i, ad in enumerate(("a.pdf", "b.pdf"), 1):
            make_good_pdf(space / "inbox" / ad, variant=i)
        self.use_fake_runner(self.trace_file())
        rc, out = self.run_inproc(space, "--once", "--stages", "intake,convert,status",
                                  "--scripts-dir", fake, "--convert-parca", "1", "--stage-timeout", "1")
        self.assertEqual(rc, 1, out)
        marker_calls = [t for t in read_trace(self.trace_file()) if t["script"] == "marker_runner.py"]
        self.assertEqual(len(marker_calls), 1)                 # zaman aşımında yeni parça başlamadı
        st = read_status(space)
        self.assertFalse(st["stages"]["convert"]["ok"])
        self.assertIn("zaman asimi", st["stages"]["convert"]["note"])
        cp = read_state(space)["convert_parca"]
        self.assertFalse(cp["ok"])
        self.assertEqual(cp["kalan"], 2)
        # ikinci çağrı: çalışır marker → kalan 2 PDF parça parça tamamlanır
        fake2 = make_fake_scripts(self.tmp / "fake_parca_to2", overrides={"marker_runner.py": PARCA_MARKER})
        self.trace_file().unlink()
        rc2, out2 = self.run_inproc(space, "--once", "--stages", "convert,status",
                                    "--scripts-dir", fake2, "--convert-parca", "1")
        self.assertEqual(rc2, 0, out2)
        marker_calls2 = [t for t in read_trace(self.trace_file()) if t["script"] == "marker_runner.py"]
        self.assertEqual([t["argv"] for t in marker_calls2], [["--parca", "1"]] * 2)
        cp2 = read_state(space)["convert_parca"]
        self.assertEqual(cp2["tur"], 2)
        self.assertEqual(cp2["kalan"], 0)
        self.assertTrue(cp2["ok"])


class YeniAkisTests(GrinderTestBase):
    """U5b: convert (kod/repo) + norm (kanit_sayfa) + cards (kart_sayfa, md sha1 tazeligi) akışı."""

    YENI_SCRIPTS = {
        "kod_donustur.py": "print('fake kod ok')\n",
        "repo_donustur.py": "print('fake repo ok')\n",
        "medya_donustur.py": "print('fake medya ok')\n",
        "kanit_sayfa.py": "print('fake kanit ok')\n",
        "kart_sayfa.py": "print('fake kart ok')\n",
    }

    def run_pipe(self, space: Path, *args):
        self.use_fake_runner(self.trace_file())
        return self.run_inproc(space, *args)

    def test_tam_pipeline_yeni_alt_adimlar_ve_md_sha_tazeligi(self):
        space = self.new_space()
        fake = make_fake_scripts(self.tmp / "fake_scripts_yeni", overrides=self.YENI_SCRIPTS)
        make_good_pdf(space / "inbox" / "a.pdf", variant=2)
        rc, out = self.run_pipe(space, "--once", "--scripts-dir", fake)
        self.assertEqual(rc, 0, out)
        tr = read_trace(self.trace_file())
        names = [t["script"] for t in tr]
        self.assertEqual(names, [
            "korpus_zemin.py", "marker_runner.py", "metin_donustur.py",
            "kod_donustur.py", "repo_donustur.py", "medya_donustur.py",
            "build_vector_index.py", "batch_extract.py",
            "graf_norm.py", "kanit_sayfa.py",
            "build_fact_cards.py", "kart_sayfa.py", "space_pack.py"])
        by = {t["script"]: t for t in tr}
        self.assertEqual(by["kod_donustur.py"]["argv"], [str(space.resolve())])
        self.assertEqual(by["repo_donustur.py"]["argv"], [str(space.resolve())])
        self.assertEqual(by["medya_donustur.py"]["argv"], [str(space.resolve())])
        self.assertEqual(by["kanit_sayfa.py"]["argv"], [str(space.resolve())])
        self.assertEqual(by["kart_sayfa.py"]["argv"], [str(space.resolve())])
        st = read_status(space)
        self.assertEqual(st["stages"]["convert"]["note"], "tamam")
        self.assertEqual(st["stages"]["norm"]["note"], "tamam")
        self.assertEqual(st["stages"]["cards"]["note"], "yeniden uretildi (cards.npy yok)")
        state = read_state(space)
        self.assertEqual(state["cards"]["books"], ["a"])
        self.assertEqual(sorted(state["cards"]["hashes"]), ["a"])
        old_hash = state["cards"]["hashes"]["a"]

        # cleaned md değişince kartlar tetiklenir (yeni kitap olmasa da)
        md = space / "cleaned" / "a" / "a.md"
        md.write_text(md.read_text(encoding="utf-8") + "\n<!-- s.2 -->\nyeni içerik\n", encoding="utf-8")
        self.trace_file().unlink()
        rc, out = self.run_pipe(space, "--once", "--scripts-dir", fake)
        self.assertEqual(rc, 0, out)
        tr2 = [t["script"] for t in read_trace(self.trace_file())]
        self.assertIn("build_fact_cards.py", tr2)
        self.assertIn("kart_sayfa.py", tr2)
        st2 = read_status(space)
        self.assertIn("md degisti: a", st2["stages"]["cards"]["note"])
        new_state = read_state(space)
        self.assertNotEqual(new_state["cards"]["hashes"]["a"], old_hash)

        # md değişmedi → kartlar "gerek yok", kart scriptleri çağrılmaz
        self.trace_file().unlink()
        rc, out = self.run_pipe(space, "--once", "--scripts-dir", fake)
        self.assertEqual(rc, 0, out)
        tr3 = [t["script"] for t in read_trace(self.trace_file())]
        self.assertNotIn("build_fact_cards.py", tr3)
        self.assertNotIn("kart_sayfa.py", tr3)
        self.assertIn("gerek yok", read_status(space)["stages"]["cards"]["note"])


class IntakeRepoFolderTests(GrinderTestBase):
    """U5b: inbox/<klasor> repo adayı → sources/repos/<slug>/; .env → rejected/gizli."""

    def test_repo_klasoru_ve_gizli_dosya_intake(self):
        space = self.new_space()
        inbox = space / "inbox"
        (inbox / "Benim Repom").mkdir()
        (inbox / "Benim Repom" / "app.py").write_text("def main():\n    return 1\n", encoding="utf-8")
        (inbox / "Benim Repom" / "README.md").write_text("# repo\n", encoding="utf-8")
        (inbox / ".env").write_text("ANAHTAR=deneme\n", encoding="utf-8")
        (inbox / "iyi.py").write_text("def ok():\n    return True\n", encoding="utf-8")
        (inbox / "bozuk.py").write_text("def bozuk(:\n", encoding="utf-8")
        rc, out = self.run_inproc(space, "--once", "--stages", "intake,status")
        self.assertEqual(rc, 0, out)
        # repo klasörü taşındı; içeriği korunur; .env klasör içinden temizlenmez ama intake'e girmez
        repo_dst = space / "sources" / "repos" / "benim-repom"
        self.assertTrue((repo_dst / "app.py").is_file())
        self.assertFalse((inbox / "Benim Repom").exists())
        # .env içerik okunmadan rejected/gizli'ye
        self.assertTrue((space / "sources" / "raw" / "rejected" / "gizli" / ".env").is_file())
        self.assertFalse((space / "sources" / "raw" / ".env").exists())
        # geçerli .py alındı, bozuk .py on_kontrol'e
        self.assertTrue((space / "sources" / "raw" / "iyi.py").is_file())
        self.assertTrue((space / "sources" / "raw" / "rejected" / "on_kontrol" / "bozuk.py").is_file())
        st = read_status(space)
        note = st["stages"]["intake"]["note"]
        self.assertIn("alinan=1", note)
        self.assertIn("red=2", note)
        self.assertIn("repo=1", note)
        self.assertIn("kopya=0", note)
        self.assertEqual(st["inbox_pending"], 0)
        log = read_log(space)
        self.assertIn("RED gizli: .env", log)
        self.assertIn("repo alindi: Benim Repom -> sources/repos/benim-repom/", log)
        self.assertIn("gecersiz Python", log)

    def test_zip_ici_belge_ve_ic_ice_zip_rawa_yonlendirilir(self):
        """8. tur: zip içindeki ofis/pdf/görsel → sources/raw/<slug>__…; iç içe zip açılır."""
        space = self.new_space()
        inbox = space / "inbox"
        ic_buf = io.BytesIO()
        with zipfile.ZipFile(ic_buf, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("tablo.xlsx", b"PK-sahte-xlsx-icerik")
        with zipfile.ZipFile(inbox / "paket.zip", "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("proje/belge.pdf", b"%PDF-1.4 sahte pdf")
            z.writestr("proje/resim.png", b"\x89PNG\r\n\x1a\n" + b"x" * 8)
            z.writestr("proje/src/app.py", "def zip_fonk():\n    return 1\n")
            z.writestr("proje/ic.zip", ic_buf.getvalue())
            z.writestr("proje/.env", "GIZLI=1\n")
        rc, out = self.run_inproc(space, "--once", "--stages", "intake,status")
        self.assertEqual(rc, 0, out)
        raw, repos = space / "sources" / "raw", space / "sources" / "repos"
        self.assertTrue((raw / "paket__belge.pdf").is_file())
        self.assertTrue((raw / "paket__resim.png").is_file())
        self.assertTrue((raw / "paket__ic__tablo.xlsx").is_file())   # iç içe zip'ten
        self.assertFalse((raw / "paket.zip").exists())
        self.assertTrue((repos / "paket.zip").is_file())
        self.assertTrue((repos / "paket" / "ic" / "tablo.xlsx").is_file())
        st = read_status(space)
        note = st["stages"]["intake"]["note"]
        self.assertIn("repo=1", note)
        self.assertIn("ic_belge=3", note)
        log = read_log(space)
        self.assertIn("intake: zip içi belge → raw: paket/belge.pdf -> sources/raw/paket__belge.pdf", log)
        self.assertIn("iç içe zip açıldı: paket/ic.zip -> ic/", log)

    def test_tar_gz_gz_ve_7z_intake(self):
        """8. tur: .tar.gz → repo + belge→raw; .gz → raw/<stem>; .xyz bilinmeyen → raw; bozuklar red."""
        space = self.new_space()
        inbox = space / "inbox"
        buf = io.BytesIO()
        with tarfile.open(fileobj=buf, mode="w:gz") as tf:
            for ad, veri in (("proje/tablo.xlsx", b"PK-xlsx-sahte"),
                             ("proje/src/a.py", b"def a():\n    return 1\n"),
                             ("proje/README.md", b"# x\n")):
                ti = tarfile.TarInfo(ad)
                ti.size = len(veri)
                tf.addfile(ti, io.BytesIO(veri))
            kotu = tarfile.TarInfo("../kotu.txt")
            kotu.size = 3
            tf.addfile(kotu, io.BytesIO(b"kot"))
            link = tarfile.TarInfo("proje/link")
            link.type = tarfile.SYMTYPE
            link.linkname = "/etc/passwd"
            tf.addfile(link)
        (inbox / "arsiv.tar.gz").write_bytes(buf.getvalue())
        (inbox / "veri.xml.gz").write_bytes(gzip.compress(b"<kok><deger>42</deger></kok>"))
        (inbox / "dosya.xyz").write_bytes(b"taninmayan-ikili-icerik")
        (inbox / "bozuk.tar").write_bytes(b"bu tar degil")
        (inbox / "bozuk.gz").write_bytes(b"bu gzip degil")
        rc, out = self.run_inproc(space, "--once", "--stages", "intake,status")
        self.assertEqual(rc, 0, out)
        raw, repos = space / "sources" / "raw", space / "sources" / "repos"
        self.assertTrue((repos / "arsiv" / "tablo.xlsx").is_file())
        self.assertTrue((repos / "arsiv" / "src" / "a.py").is_file())
        self.assertTrue((repos / "arsiv.tar.gz").is_file())
        self.assertFalse((repos / "arsiv" / "kotu.txt").exists())
        self.assertFalse((repos / "arsiv" / "link").exists())
        self.assertTrue((raw / "arsiv__tablo.xlsx").is_file())
        self.assertEqual((raw / "veri.xml").read_text(encoding="utf-8"), "<kok><deger>42</deger></kok>")
        self.assertTrue((raw / "_arsivler" / "veri.xml.gz").is_file())
        self.assertTrue((raw / "dosya.xyz").is_file())
        onk = raw / "rejected" / "on_kontrol"
        self.assertTrue((onk / "bozuk.tar").is_file())
        self.assertTrue((onk / "bozuk.gz").is_file())
        self.assertFalse((repos / "bozuk").exists())
        self.assertFalse((raw / "bozuk").exists())
        st = read_status(space)
        note = st["stages"]["intake"]["note"]
        self.assertIn("alinan=2", note)   # gz + bilinmeyen .xyz
        self.assertIn("red=2", note)      # bozuk tar + bozuk gz
        self.assertIn("repo=1", note)
        self.assertIn("ic_belge=1", note)
        log = read_log(space)
        self.assertIn("intake: tar alindi: arsiv.tar.gz -> sources/repos/arsiv/", log)
        self.assertIn("intake: gz alindi: veri.xml.gz -> sources/raw/veri.xml", log)
        self.assertIn("bilinmeyen uzanti, ikili katalog adayi): dosya.xyz", log)
        self.assertIn("RED gecersiz tar", log)
        self.assertIn("RED gecersiz gz", log)


class ArsivBz2XzTests(GrinderTestBase):
    """M12: .tar.bz2/.tbz2/.tbz/.tar.xz/.txz (tarfile bz2/xz) + tek dosya .bz2/.xz."""

    def test_tar_bz2_tar_xz_ve_tek_bz2_xz_cli(self):
        space = self.new_space()
        inbox = space / "inbox"
        buf = io.BytesIO()
        with tarfile.open(fileobj=buf, mode="w:bz2") as tf:
            for ad, veri in (("proje/tablo.xlsx", b"PK-xlsx-sahte"),
                             ("proje/resim.png", b"\x89PNG\r\n\x1a\n" + b"x" * 8),
                             ("proje/src/app.py", b"def bz_fonk():\n    return 1\n")):
                ti = tarfile.TarInfo(ad)
                ti.size = len(veri)
                tf.addfile(ti, io.BytesIO(veri))
        (inbox / "belgeli.tar.bz2").write_bytes(buf.getvalue())
        buf2 = io.BytesIO()
        with tarfile.open(fileobj=buf2, mode="w:xz") as tf:
            veri = b"%PDF-1.4 sahte pdf"
            ti = tarfile.TarInfo("paket/belge.pdf")
            ti.size = len(veri)
            tf.addfile(ti, io.BytesIO(veri))
        (inbox / "paket.tar.xz").write_bytes(buf2.getvalue())
        (inbox / "veri.xml.bz2").write_bytes(bz2.compress(b"<kok><deger>7</deger></kok>"))
        (inbox / "notlar.txt.xz").write_bytes(lzma.compress(b"xz ile sikistirilmis metin"))
        rc, out = self.run_inproc(space, "--once", "--stages", "intake,status")
        self.assertEqual(rc, 0, out)
        raw, repos = space / "sources" / "raw", space / "sources" / "repos"
        self.assertTrue((repos / "belgeli" / "tablo.xlsx").is_file())
        self.assertTrue((repos / "belgeli" / "src" / "app.py").is_file())
        self.assertTrue((repos / "belgeli.tar.bz2").is_file())
        self.assertTrue((repos / "paket" / "belge.pdf").is_file())
        self.assertTrue((repos / "paket.tar.xz").is_file())
        self.assertTrue((raw / "belgeli__tablo.xlsx").is_file())
        self.assertTrue((raw / "belgeli__resim.png").is_file())
        self.assertTrue((raw / "paket__belge.pdf").is_file())
        self.assertEqual((raw / "veri.xml").read_text(encoding="utf-8"), "<kok><deger>7</deger></kok>")
        self.assertEqual((raw / "notlar.txt").read_text(encoding="utf-8"), "xz ile sikistirilmis metin")
        self.assertTrue((raw / "_arsivler" / "veri.xml.bz2").is_file())
        self.assertTrue((raw / "_arsivler" / "notlar.txt.xz").is_file())
        st = read_status(space)
        note = st["stages"]["intake"]["note"]
        self.assertIn("alinan=2", note)   # tek dosya bz2 + xz
        self.assertIn("red=0", note)
        self.assertIn("repo=2", note)
        self.assertIn("ic_belge=3", note)
        log = read_log(space)
        self.assertIn("intake: tar alindi: belgeli.tar.bz2 -> sources/repos/belgeli/", log)
        self.assertIn("intake: tar alindi: paket.tar.xz -> sources/repos/paket/", log)
        self.assertIn("intake: bz2 alindi: veri.xml.bz2 -> sources/raw/veri.xml", log)
        self.assertIn("intake: xz alindi: notlar.txt.xz -> sources/raw/notlar.txt", log)
        # bozuk .tar.bz2 → on_kontrol
        (inbox / "bozuk.tar.bz2").write_bytes(b"bu bz2 degil " + bytes(range(64)))
        rc2, out2 = self.run_inproc(space, "--once", "--stages", "intake,status")
        self.assertEqual(rc2, 0, out2)
        self.assertIn("red=1", read_status(space)["stages"]["intake"]["note"])
        self.assertTrue((raw / "rejected" / "on_kontrol" / "bozuk.tar.bz2").is_file())
        self.assertFalse((repos / "bozuk").exists())
        self.assertIn("RED gecersiz tar", read_log(space))


@unittest.skipUnless(load_grind()._7z_exe(), "7z.exe yok")
class ArsivC2Tests(GrinderTestBase):
    """C2: .7z/.rar (7z.exe) intake + limit; 7z yoksa katalog yedeği ayrı sınıfta."""

    def _7z_yap(self, kaynak: Path, hedef: Path, tur: str = "7z"):
        exe = load_grind()._7z_exe()
        r = subprocess.run([exe, "a", f"-t{tur}", "-bd", "-bso0", "-bsp0", str(hedef), kaynak.name],
                           cwd=str(kaynak.parent), capture_output=True, timeout=120)
        self.assertEqual(r.returncode, 0, r.stdout[-300:] + r.stderr[-300:])
        return hedef

    def test_gercek_7z_intake_belge_yonlendirme_ve_limit(self):
        mod = load_grind()
        space = self.new_space()
        inbox = space / "inbox"
        src = self.tmp / "kaynak"
        (src / "icerik" / "src").mkdir(parents=True)
        (src / "icerik" / "tablo.xlsx").write_bytes(b"PK-sahte-xlsx-icerik")
        (src / "icerik" / "resim.png").write_bytes(b"\x89PNG\r\n\x1a\n" + b"x" * 8)
        (src / "icerik" / "src" / "app.py").write_text("def a():\n    return 1\n", encoding="utf-8")
        (src / "icerik" / "not.txt").write_text("not", encoding="utf-8")
        arsiv = self._7z_yap(src / "icerik", self.tmp / "paketli.7z")
        shutil.copyfile(arsiv, inbox / "paketli.7z")
        rc, out = self.run_inproc(space, "--once", "--stages", "intake,status")
        self.assertEqual(rc, 0, out)
        raw, repos = space / "sources" / "raw", space / "sources" / "repos"
        self.assertTrue((repos / "paketli" / "tablo.xlsx").is_file())
        self.assertTrue((repos / "paketli" / "src" / "app.py").is_file())
        self.assertTrue((repos / "paketli" / "not.txt").is_file())
        self.assertTrue((repos / "paketli.7z").is_file())
        self.assertFalse((raw / "paketli.7z").exists())
        self.assertTrue((raw / "paketli__tablo.xlsx").is_file())
        self.assertTrue((raw / "paketli__resim.png").is_file())
        st = read_status(space)
        note = st["stages"]["intake"]["note"]
        self.assertIn("repo=1", note)
        self.assertIn("ic_belge=2", note)
        log = read_log(space)
        self.assertIn("intake: 7z alindi: paketli.7z -> sources/repos/paketli/", log)
        self.assertIn("zip içi belge → raw: paketli/tablo.xlsx -> sources/raw/paketli__tablo.xlsx", log)
        # limit parametreleri (küçük limit → ValueError; yarım tmp/hedef yok)
        limdir = self.tmp / "limit"
        limdir.mkdir()
        with self.assertRaises(ValueError):
            mod._7z_coz(arsiv, limdir / "h1", max_uyeler=1)
        with self.assertRaises(ValueError):
            mod._7z_coz(arsiv, limdir / "h2", max_boyut_mb=0)
        self.assertEqual(list(limdir.glob("h*.tmp7z_*")), [])
        self.assertFalse((limdir / "h1").exists())
        self.assertFalse((limdir / "h2").exists())

    def test_bozuk_7z_ve_sahte_rar_red(self):
        space = self.new_space()
        inbox = space / "inbox"
        (inbox / "bozuk.7z").write_bytes(b"bu bir 7z degil " + bytes(range(64)))
        (inbox / "sahte.rar").write_bytes(b"Rar! bu da sahte " + bytes(range(64)))
        rc, out = self.run_inproc(space, "--once", "--stages", "intake,status")
        self.assertEqual(rc, 0, out)
        st = read_status(space)
        note = st["stages"]["intake"]["note"]
        self.assertIn("red=2", note)
        self.assertIn("desteklenmeyen=0", note)
        self.assertNotIn("repo=", note)
        onk = space / "sources" / "raw" / "rejected" / "on_kontrol"
        self.assertTrue((onk / "bozuk.7z").is_file())
        self.assertTrue((onk / "sahte.rar").is_file())
        self.assertFalse((space / "sources" / "repos" / "bozuk").exists())
        self.assertFalse((space / "sources" / "repos" / "sahte").exists())
        log = read_log(space)
        self.assertIn("RED gecersiz 7z", log)
        self.assertIn("RED gecersiz rar", log)


class ArsivKatalogFallbackTests(GrinderTestBase):
    def test_7z_yoksa_raw_ikili_katalog_uyarisi(self):
        mod = load_grind()
        space = self.new_space()
        (space / "inbox" / "arsiv.7z").write_bytes(b"7z\xbc\xaf\x27\x1c sahte")
        with mock.patch.object(mod, "_7z_exe", return_value=None):
            rc, out = self.run_inproc(space, "--once", "--stages", "intake,status")
        self.assertEqual(rc, 0, out)
        raw = space / "sources" / "raw"
        self.assertTrue((raw / "arsiv.7z").is_file())
        self.assertFalse((space / "sources" / "repos" / "arsiv").exists())
        s2 = space / "sources" / "repos" / "arsiv.7z"
        self.assertFalse(s2.exists())
        st = read_status(space)
        self.assertEqual(st["stages"]["intake"]["note"], "alinan=1 kopya=0 red=0 desteklenmeyen=0")
        log = read_log(space)
        self.assertIn("UYARI: 7z yok, arşiv katalog olarak alındı: arsiv.7z", log)


if __name__ == "__main__":
    unittest.main(verbosity=2)

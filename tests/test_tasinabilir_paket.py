# -*- coding: utf-8 -*-
"""KOVAN — taşınabilir paket testleri (paketleyici, şablonlar, arama arayüzü).

Gerçek model kopyalama / uv pip install / model yükleme YAPILMAZ:
  --model-kopyala yok, --python-kurulum yok ve sentetik mini kaynak petek kullanılır.
Ağır iş yoktur; testler birkaç saniyede biter.

Kosu (runtime kokunden):
  python -m unittest discover -s tests -p "test_tasinabilir_paket.py"
"""
import io
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

RUNTIME = Path(__file__).resolve().parent.parent
SCRIPTS = RUNTIME / "scripts"
SABLONLAR = RUNTIME / "templates" / "tasinabilir"
for _p in (str(SCRIPTS), str(RUNTIME / "tests")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import tasinabilir_paket as tp  # noqa: E402
import tasinabilir_ara as ta  # noqa: E402
import kovan_paths as kp  # noqa: E402
import ask_kovan as ak  # noqa: E402
import hybrid_ask as ha  # noqa: E402

PY = sys.executable

CLEAR_ENV = (
    "KOVAN_HOME", "KOVAN_SPACE", "KOVAN_SPACES_DIR", "KOVAN_SPACE_NAME",
    "KOVAN_MODELS_DIR", "KOVAN_MODEL_DIR", "KOVAN_DEVICE", "KOVAN_ENV_FILE",
    "HF_HOME", "HF_HUB_CACHE", "HF_HUB_OFFLINE", "TRANSFORMERS_OFFLINE",
    "KOVAN_LLM_API_KEY", "KOVAN_LLM_API_URL", "KOVAN_LLM_MODEL", "KOVAN_CPU_HIZLI",
)


def clean_env(**extra):
    env = dict(os.environ)
    for k in CLEAR_ENV:
        env.pop(k, None)
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONPATH"] = str(SCRIPTS) + os.pathsep + env.get("PYTHONPATH", "")
    env.update({k: str(v) for k, v in extra.items()})
    return env


def run_py(code, env_extra=None, timeout=120):
    return subprocess.run(
        [PY, "-c", code], env=clean_env(**(env_extra or {})), cwd=str(RUNTIME),
        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)


def _yaz(p: Path, metin: str):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(metin, encoding="utf-8")


def _jsonl_yaz(p: Path, satirlar):
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "w", encoding="utf-8", newline="\n") as f:
        for r in satirlar:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")


def mini_petek(kok: Path, ad: str = "mini-petek") -> Path:
    """Sentetik mini kaynak petek: 3 eser (acik / kisisel / mevcut), 6 chunk, 4 kart, 4 kenar, 3 varlık."""
    sp = kok / ad
    sp.mkdir(parents=True, exist_ok=True)
    metinler = {
        "acik-kitap": "# Acik Kitap\n\naircraft stability control wing surface\n<!-- s.2 -->\nlongitudinal stability and control derivatives\n",
        "kisisel-kitap": "# Kisisel Kitap\n\nkisisel gizli notlar private notes\n",
        "mevcut-kitap": "# Mevcut Kitap\n\nmevcut kitap ozel metin\n",
    }
    for slug, md in metinler.items():
        _yaz(sp / "cleaned" / slug / f"{slug}.md", md)
        _yaz(sp / "cleaned" / slug / "_meta.json",
             json.dumps({"kind": "book", "pages": 2, "kaynak": "test"}, ensure_ascii=False))

    # --- vektör (6 x 8 float32)
    vec = np.zeros((6, 8), dtype=np.float32)
    vec[0, 0] = 1.0
    vec[1, 0], vec[1, 1] = 0.9, 0.1
    vec[2, 1] = 1.0
    vec[3, 1], vec[3, 2] = 0.9, 0.1
    vec[4, 2] = 1.0
    vec[5, 2], vec[5, 3] = 0.9, 0.1
    vecd = sp / "index" / "vector"
    vecd.mkdir(parents=True, exist_ok=True)
    np.save(vecd / "_all.npy", vec)
    meta = [
        {"book": "acik-kitap", "p0": 1, "p1": 1, "text": "aircraft stability control wing surface", "kind": "book", "loc": "s.1"},
        {"book": "acik-kitap", "p0": 2, "p1": 2, "text": "longitudinal stability and control derivatives", "kind": "book", "loc": "s.2"},
        {"book": "kisisel-kitap", "p0": 3, "p1": 3, "text": "kisisel gizli notlar private notes", "kind": "book", "loc": "s.3"},
        {"book": "kisisel-kitap", "p0": 4, "p1": 4, "text": "kisisel ikinci parca", "kind": "book", "loc": "s.4"},
        {"book": "mevcut-kitap", "p0": 5, "p1": 5, "text": "mevcut kitap ozel metin", "kind": "book", "loc": "s.5"},
        {"book": "mevcut-kitap", "p0": 6, "p1": 6, "text": "mevcut ikinci parca", "kind": "book", "loc": "s.6"},
    ]
    _jsonl_yaz(vecd / "_all.meta.jsonl", meta)

    # --- kartlar (4 x 8 float16): yalnız acik; acik+kisisel karışık; yalnız kisisel; yalnız mevcut
    fcd = sp / "index" / "fact_cards"
    fcd.mkdir(parents=True, exist_ok=True)
    cards = [
        {"name": "Kart Acik", "type": "KAVRAM", "text": "acik kart metni stability control",
         "books": "acik-kitap", "kaynak_kitaplar": ["acik-kitap"], "deg": 2,
         "kaynaklar": [{"book": "acik-kitap", "page": 1}], "kaynak_sayisi": 1, "es_anlamli": True},
        {"name": "Kart Karisik", "type": "KAVRAM", "text": "karisik kart acik-kitap ve kisisel-kitap",
         "books": "acik-kitap, kisisel-kitap", "kaynak_kitaplar": ["acik-kitap", "kisisel-kitap"], "deg": 2,
         "kaynaklar": [{"book": "acik-kitap", "page": 2}, {"book": "kisisel-kitap", "page": 3}],
         "kaynak_sayisi": 2, "es_anlamli": True},
        {"name": "Kart Kisisel", "type": "KAVRAM", "text": "kisisel kart",
         "books": "kisisel-kitap", "kaynak_kitaplar": ["kisisel-kitap"], "deg": 1,
         "kaynaklar": [{"book": "kisisel-kitap", "page": 4}], "kaynak_sayisi": 1, "es_anlamli": False},
        {"name": "Kart Mevcut", "type": "KAVRAM", "text": "mevcut kart",
         "books": "mevcut-kitap", "kaynak_kitaplar": ["mevcut-kitap"], "deg": 1,
         "kaynaklar": [{"book": "mevcut-kitap", "page": 5}], "kaynak_sayisi": 1, "es_anlamli": False},
    ]
    _jsonl_yaz(fcd / "cards.jsonl", cards)
    cnpy = np.zeros((4, 8), dtype=np.float16)
    for i in range(4):
        cnpy[i, i] = 1.0
    np.save(fcd / "cards.npy", cnpy)
    _yaz(fcd / "cards.pages.tsv",
         "name\ttype\tpages\n"
         "Kart Acik\tKAVRAM\tacik-kitap:s.1\n"
         "Kart Karisik\tKAVRAM\tacik-kitap:s.2,kisisel-kitap:s.3\n"
         "Kart Kisisel\tKAVRAM\tkisisel-kitap:s.4\n"
         "Kart Mevcut\tKAVRAM\tmevcut-kitap:s.5\n"
         "Yabanci Kart\tKAVRAM\tmevcut-kitap:s.9\n"
         "Kart Acik\tKAVRAM\tacik-kitap:s.1,kisisel-kitap:s.7\n")

    # --- graf
    logs = sp / "outputs" / "logs"
    logs.mkdir(parents=True, exist_ok=True)
    edges = [
        {"h": "e1", "file": "acik-kitap", "from": "A", "to": "B", "type": "ETKILER",
         "evidence": "kanit acik", "kaynaklar": [{"book": "acik-kitap", "page": 1}], "kaynak_sayisi": 1,
         "kitaplar": ["acik-kitap"], "kanitlar": ["kanit acik"], "kanit_sayisi": 1},
        {"h": "e2", "file": "acik-kitap", "from": "A", "to": "C", "type": "ETKILER",
         "evidence": "karisik kenar", "kaynaklar": [{"book": "acik-kitap", "page": 2}, {"book": "kisisel-kitap", "page": 3}],
         "kaynak_sayisi": 2, "kitaplar": ["acik-kitap", "kisisel-kitap"], "kanitlar": ["karisik kenar"], "kanit_sayisi": 1},
        {"h": "e3", "file": "kisisel-kitap", "from": "X", "to": "Y", "type": "ETKILER",
         "evidence": "kisisel kenar", "kaynaklar": [{"book": "kisisel-kitap", "page": 4}], "kaynak_sayisi": 1,
         "kitaplar": ["kisisel-kitap"], "kanitlar": ["kisisel kenar"], "kanit_sayisi": 1},
        {"h": "e4", "file": "acik-kitap", "from": "B", "to": "D", "type": "ETKILER",
         "evidence": "yabanci kaynakli kenar",
         "kaynaklar": [{"book": "acik-kitap", "page": 4}, {"book": "mevcut-kitap", "page": 5}], "kaynak_sayisi": 2,
         "kitaplar": ["acik-kitap"], "kanitlar": ["yabanci kaynakli kenar"], "kanit_sayisi": 1},
    ]
    _jsonl_yaz(logs / "graph_edges_clean.jsonl", edges)
    entities = [
        {"h": "n1", "file": "acik-kitap", "name": "Kavram A", "type": "KAVRAM", "desc": "acik varlik",
         "kaynaklar": [{"book": "acik-kitap", "page": 1}], "kaynak_sayisi": 1, "kitaplar": ["acik-kitap"]},
        {"h": "n2", "file": "acik-kitap", "name": "Kavram B", "type": "KAVRAM", "desc": "karisik varlik",
         "kaynaklar": [{"book": "acik-kitap", "page": 1}, {"book": "kisisel-kitap", "page": 2}],
         "kaynak_sayisi": 2, "kitaplar": ["acik-kitap", "kisisel-kitap"]},
        {"h": "n3", "file": "kisisel-kitap", "name": "Kavram C", "type": "KAVRAM", "desc": "kisisel varlik",
         "kaynaklar": [{"book": "kisisel-kitap", "page": 3}], "kaynak_sayisi": 1, "kitaplar": ["kisisel-kitap"]},
    ]
    _jsonl_yaz(logs / "graph_entities_clean.jsonl", entities)
    _yaz(logs / "esik_kalibrasyon.json", json.dumps({
        "baslik": "test kalibrasyon", "space": "D:\\kovan\\spaces\\mini-petek",
        "not": "C:\\Users\\108097\\pc\\not", "onerilen_esik": 0.33, "guvenli_aralik": [0.25, 0.45],
        "ood": {"sorgular": [{"soru": "x", "ilk_kaynak": "kisisel-kitap s.3-3"}]},
    }, ensure_ascii=False, indent=2))

    # --- entity_index / toc
    _yaz(sp / "index" / "entity_index.tsv",
         "name\ttype\tdegree\tbooks\tdesc\n"
         "Kavram A\tKAVRAM\t10\tacik-kitap\tacik varlik\n"
         "Kavram B\tKAVRAM\t20\tacik-kitap, kisisel-kitap\tkarisik varlik\n"
         "Kavram C\tKAVRAM\t30\tkisisel-kitap\tkisisel varlik\n"
         "Kavram D\tKAVRAM\t40\tmevcut-kitap\tmevcut varlik\n")
    toc = []
    for b in ("acik-kitap", "kisisel-kitap", "mevcut-kitap"):
        toc += [{"book": b, "page": 1, "level": 1, "title": b},
                {"book": b, "page": 2, "level": 2, "title": f"{b} bolum"}]
    _jsonl_yaz(sp / "index" / "toc.jsonl", toc)

    # --- kimlikler, config, metinler
    kim = {
        "surum": 1, "uretildi": "2026-01-01T00:00:00",
        "eserler": {
            "acik-kitap": {"slug": "acik-kitap", "baslik": "Açık Kitap", "kullanim": "acik", "yazar": "A"},
            "kisisel-kitap": {"slug": "kisisel-kitap", "baslik": "Kişisel Kitap", "kullanim": "kisisel", "yazar": "K"},
            "mevcut-kitap": {"slug": "mevcut-kitap", "baslik": "Mevcut Kitap", "kullanim": "mevcut", "yazar": "M"},
        },
        "ayrilan": {},
    }
    _yaz(sp / "kimlikler.json", json.dumps(kim, ensure_ascii=False, indent=2))
    _yaz(sp / "config.yaml",
         'slug: mini-petek\ntitle: "Mini Test Peteği"\nengine: graphrag\n'
         'reranker:\n  top_k_after: 3\nquery:\n  context_budget_tokens: 4000\n'
         '  hard_cap_tokens: 8000\n  cache: false\n')
    _yaz(sp / "persona.md", "# Mini KOVAN\n")
    _yaz(sp / "ontology.yaml", "kavramlar: []\n")
    _yaz(sp / "SPACE_GUIDE.md",
         "# SPACE_GUIDE - mini-petek\n\nOrnek: `python space_explore.py . read kisisel-kitap 1`\n"
         "Açık örnek: acik-kitap\n")
    _yaz(sp / "manifest.json", json.dumps({
        "format_version": "kovan-space/2", "slug": "mini-petek", "title": "Mini Test Peteği",
        "generator": "space_pack.py", "counts": {"books": 3, "chunks": 6, "cards": 4},
    }, ensure_ascii=False, indent=2))
    return sp


def mini_hf(kok: Path) -> Path:
    """Sentetik HF cache: bge-m3 AYRI safetensors snapshot'ı + config snapshot'ı; reranker tek snapshot."""
    hf = kok / "hf"
    m3 = hf / "hub" / "models--BAAI--bge-m3"
    cfg_snap = m3 / "snapshots" / "aaa111"
    (cfg_snap / "1_Pooling").mkdir(parents=True)
    (cfg_snap / "onnx").mkdir()
    (cfg_snap / "imgs").mkdir()
    for ad, icerik in (
        ("config.json", '{"model_type": "bert"}'),
        ("config_sentence_transformers.json", "{}"),
        ("modules.json", '[{"type": "sentence_transformers.models.Transformer"}]'),
        ("sentence_bert_config.json", '{"max_seq_length": 8192}'),
        ("special_tokens_map.json", "{}"),
        ("tokenizer.json", '{"version": "1.0"}'),
        ("tokenizer_config.json", "{}"),
        ("sentencepiece.bpe.model", "SPM"),
        ("1_Pooling/config.json", '{"pooling_mode_cls_token": true}'),
        ("colbert_linear.pt", "COLBERT"),
        ("sparse_linear.pt", "SPARSE"),
        ("README.md", "README"),
        (".gitattributes", "*.bin filter=lfs"),
        ("onnx/model.onnx", "ONNX"),
        ("imgs/x.jpg", "JPG"),
    ):
        _yaz(cfg_snap / ad, icerik)
    (cfg_snap / "pytorch_model.bin").write_bytes(b"BIN" * 100)
    st_snap = m3 / "snapshots" / "bbb222"
    st_snap.mkdir(parents=True)
    (st_snap / "model.safetensors").write_bytes(b"ST" * 200_000)
    _yaz(m3 / "refs" / "main", "aaa111\n")  # kaynak refs/main BIN snapshot'ını gösteriyor; paketleyici safetensors'u seçmeli

    rr = hf / "hub" / "models--BAAI--bge-reranker-v2-m3"
    rr_snap = rr / "snapshots" / "ccc333"
    rr_snap.mkdir(parents=True)
    for ad, icerik in (
        ("config.json", '{"model_type": "xlm-roberta"}'),
        ("sentencepiece.bpe.model", "SPM"),
        ("special_tokens_map.json", "{}"),
        ("tokenizer.json", '{"version": "1.0"}'),
        ("tokenizer_config.json", "{}"),
        ("README.md", "README"),
    ):
        _yaz(rr_snap / ad, icerik)
    (rr_snap / "model.safetensors").write_bytes(b"RR" * 200_000)
    _yaz(rr / "refs" / "main", "ccc333\n")
    return hf


# =========================================================================== #
# 1) Şablonlar
# =========================================================================== #
class TestSablonlar(unittest.TestCase):
    def test_baslat_bat_icerik_ve_crlf(self):
        p = SABLONLAR / "BASLAT.bat"
        self.assertTrue(p.is_file(), "templates/tasinabilir/BASLAT.bat yok")
        ham = p.read_bytes()
        self.assertIn(b"\r\n", ham, "BASLAT.bat CRLF satır sonu içermeli")
        self.assertNotIn(b"\n", ham.replace(b"\r\n", b""), "BASLAT.bat'ta yalnız CRLF olmalı")
        m = ham.decode("utf-8")
        for parca in (
            "@echo off", "chcp 65001 >nul", "setlocal", 'cd /d "%~dp0"',
            'set "KOVAN_HOME=%~dp0runtime"',
            'set "KOVAN_SPACES_DIR=%~dp0runtime\\spaces"',
            'set "KOVAN_SPACE=%~dp0runtime\\spaces\\@@SLUG@@"',
            'set "KOVAN_MODELS_DIR=%~dp0models\\hf"',
            'set "KOVAN_ENV_FILE=%~dp0ayarlar.env"',
            'set "HF_HUB_OFFLINE=1"', 'set "TRANSFORMERS_OFFLINE=1"',
            'set "PYTHONUTF8=1"', 'set "PYTHONIOENCODING=utf-8"',
            'set "PYTHONDONTWRITEBYTECODE=1"',
            'for /f "usebackq eol=# tokens=1,* delims==" %%A in ("%~dp0ayarlar.env") do',
            'set "%%A=%%B"',
            '"%~dp0python\\python.exe" "%~dp0runtime\\scripts\\tasinabilir_ara.py" %*',
            "pause",
        ):
            self.assertIn(parca, m, f"BASLAT.bat eksik: {parca}")

    def test_ayarlar_env_icerik(self):
        p = SABLONLAR / "ayarlar.env"
        m = p.read_text(encoding="utf-8")
        self.assertIn("# KOVAN taşınabilir paket ayarları (gerekirse doldurun)", m)
        self.assertIn("\nKOVAN_LLM_API_URL=\n", m)
        self.assertIn("\nKOVAN_LLM_API_KEY=\n", m)
        self.assertIn("\nKOVAN_LLM_MODEL=\n", m)
        self.assertIn("\nKOVAN_CPU_HIZLI=auto\n", m)

    def test_benioku_icerik(self):
        m = (SABLONLAR / "BENIOKU.txt").read_text(encoding="utf-8")
        for parca in ("BASLAT.bat", ":yardim", ":kitaplar", ":q", "ayarlar.env",
                      "KOVAN_LLM_API_KEY", "internetsiz", "GPU", "CPU", "@@KAPSAM_NOTU@@",
                      "@@BOYUT@@", "@@SLUG@@", "@@BASLIK@@",
                      # Visual C++ çalışma zamanı notu (gömülü DLL'ler + vc_redist adresi)
                      "Visual C++", "msvcp140.dll", "vcruntime140_1.dll",
                      "https://aka.ms/vs/17/release/vc_redist.x64.exe",
                      # zayıf sonuç uyarısı notu
                      "zayıf"):
            self.assertIn(parca, m, f"BENIOKU.txt eksik: {parca}")
        # örnek anahtar değeri yer tutucu olmalı (gerçek/örnek şifre değil)
        self.assertIn("KOVAN_LLM_API_KEY=<kendi API anahtarınız>", m)

    def test_sablonlarda_sifre_ve_yerel_iz_yok(self):
        for p in sorted(SABLONLAR.iterdir()):
            if not p.is_file():
                continue
            metin = p.read_text(encoding="utf-8")
            self.assertEqual(tp._metin_sizinti_desenleri(metin, []), [], f"{p.name} içinde şifre/yerel iz deseni")
        self.assertEqual(tp._metin_sizinti_desenleri((SABLONLAR / "ayarlar.env").read_text(encoding="utf-8"), []), [])


# =========================================================================== #
# 2) Paketleyici
# =========================================================================== #
class TestPaketleyici(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="kovan_paket_test_"))
        self.kaynak = mini_petek(self.tmp)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _uret(self, ad="paket", **kw):
        kw.setdefault("kapsam", "acik")
        kw.setdefault("model_kopyala", "yok")
        kw.setdefault("python_kurulum", "yok")
        hedef = self.tmp / ad
        return hedef, tp.paket_uret(self.kaynak, hedef, **kw)

    def _petek(self, hedef):
        return hedef / "runtime" / "spaces" / "mini-petek"

    def test_kapsam_acik_filtreleri_ve_manifest(self):
        hedef, rapor = self._uret(dogrula=True)
        petek = self._petek(hedef)
        self.assertTrue(rapor["tamam"], rapor.get("dogrulama", {}).get("hatalar"))
        self.assertTrue(petek.is_dir(), "hedef petek slug'ı config.yaml'dan gelmeli: mini-petek")

        # cleaned yalnız acik-kitap
        cld = sorted(d.name for d in (petek / "cleaned").iterdir() if d.is_dir())
        self.assertEqual(cld, ["acik-kitap"])
        self.assertTrue((petek / "cleaned" / "acik-kitap" / "acik-kitap.md").is_file())
        self.assertTrue((petek / "cleaned" / "acik-kitap" / "_meta.json").is_file())

        # vektör + meta: 2 satır, satır sırası/değerleri korunmuş, float32
        with open(petek / "index" / "vector" / "_all.meta.jsonl", encoding="utf-8") as f:
            meta = [json.loads(l) for l in f if l.strip()]
        self.assertEqual(len(meta), 2)
        self.assertEqual({m["book"] for m in meta}, {"acik-kitap"})
        self.assertEqual([m["p0"] for m in meta], [1, 2])
        E = np.load(petek / "index" / "vector" / "_all.npy")
        self.assertEqual(E.shape, (2, 8))
        self.assertEqual(E.dtype, np.float32)
        self.assertAlmostEqual(float(E[0, 0]), 1.0, places=5)
        self.assertAlmostEqual(float(E[1, 1]), 0.1, places=5)

        # kartlar: yalnız "Kart Acik" (karışık kart düşer), float16 korunur
        with open(petek / "index" / "fact_cards" / "cards.jsonl", encoding="utf-8") as f:
            kartlar = [json.loads(l) for l in f if l.strip()]
        self.assertEqual([k["name"] for k in kartlar], ["Kart Acik"])
        C = np.load(petek / "index" / "fact_cards" / "cards.npy")
        self.assertEqual(C.shape, (1, 8))
        self.assertEqual(C.dtype, np.float16)
        pages = (petek / "index" / "fact_cards" / "cards.pages.tsv").read_text(encoding="utf-8")
        self.assertIn("Kart Acik", pages)
        self.assertNotIn("kisisel-kitap", pages)
        self.assertNotIn("Kart Karisik", pages)
        self.assertNotIn("mevcut-kitap", pages)

        # entity_index: kapsam içi kitaplar süzülmüş, kalan satırlar
        ei = (petek / "index" / "entity_index.tsv").read_text(encoding="utf-8").splitlines()
        self.assertEqual(ei[0], "name\ttype\tdegree\tbooks\tdesc")
        self.assertEqual(len(ei), 3)  # başlık + Kavram A + Kavram B
        self.assertEqual(ei[1].split("\t")[3], "acik-kitap")
        self.assertEqual(ei[2].split("\t")[3], "acik-kitap")
        self.assertNotIn("Kavram C", "\n".join(ei))

        # toc yalnız acik-kitap
        with open(petek / "index" / "toc.jsonl", encoding="utf-8") as f:
            toc = [json.loads(l) for l in f if l.strip()]
        self.assertEqual(len(toc), 2)
        self.assertEqual({t["book"] for t in toc}, {"acik-kitap"})

        # graf: e1 + e4 kept, e4 kaynakları temizlenmiş (mevcut-kitap çıkarıldı), karışık e2 düşer
        with open(petek / "outputs" / "logs" / "graph_edges_clean.jsonl", encoding="utf-8") as f:
            kenarlar = [json.loads(l) for l in f if l.strip()]
        self.assertEqual([e["h"] for e in kenarlar], ["e1", "e4"])
        e4 = [e for e in kenarlar if e["h"] == "e4"][0]
        self.assertEqual(e4["kaynaklar"], [{"book": "acik-kitap", "page": 4}])
        self.assertEqual(e4["kaynak_sayisi"], 1)
        self.assertEqual(e4["kitaplar"], ["acik-kitap"])
        with open(petek / "outputs" / "logs" / "graph_entities_clean.jsonl", encoding="utf-8") as f:
            varliklar = [json.loads(l) for l in f if l.strip()]
        self.assertEqual([v["h"] for v in varliklar], ["n1"])

        # kimlikler yalnız acik-kitap
        kim = json.loads((petek / "kimlikler.json").read_text(encoding="utf-8"))
        self.assertEqual(list(kim["eserler"].keys()), ["acik-kitap"])

        # lexical: var, chunk sayısı = filtreli meta satırı, arama çalışıyor
        db = petek / "index" / "lexical.sqlite"
        self.assertTrue(db.is_file())
        con = sqlite3.connect(str(db))
        try:
            self.assertEqual(con.execute("SELECT COUNT(*) FROM chunks").fetchone()[0], 2)
            dbmeta = dict(con.execute("SELECT anahtar, deger FROM meta").fetchall())
            self.assertEqual(dbmeta["chunk"], "2")
        finally:
            con.close()
        import lexical_indeks as lx
        r = lx.ara(petek, ["stability"], k=3)
        self.assertEqual(len(r["top"]), 2)
        self.assertEqual({m["book"] for _s, _i, m in r["top"]}, {"acik-kitap"})

        # SPACE_GUIDE ve esik_kalibrasyon: kapsam dışı slug temizlenmiş
        sg = (petek / "SPACE_GUIDE.md").read_text(encoding="utf-8")
        self.assertNotIn("kisisel-kitap", sg)
        self.assertIn("acik-kitap", sg)
        ek = (petek / "outputs" / "logs" / "esik_kalibrasyon.json").read_text(encoding="utf-8")
        self.assertNotIn("kisisel-kitap", ek)
        self.assertIn("kapsam-disi-eser", ek)
        self.assertIn("0.33", ek)
        # yerel yollar / kullanıcı adı kopyada nötrleştirilmiş, JSON geçerli kalır
        self.assertNotIn("D:\\kovan", ek)
        self.assertNotIn("C:\\Users", ek)
        self.assertNotIn("108097", ek)
        self.assertIn("<kovan-kok>", ek)
        self.assertIn("<kullanici-klasoru>", ek)
        self.assertEqual(json.loads(ek)["onerilen_esik"], 0.33)
        self.assertEqual(json.loads(ek)["space"], "<kovan-kok>\\spaces\\mini-petek")

        # manifest
        man = json.loads((petek / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(man["format_version"], tp.FORMAT_VERSION)
        self.assertEqual(man["generator"], "tasina_paket")
        self.assertEqual(man["slug"], "mini-petek")
        self.assertEqual(man["title"], "Mini Test Peteği")
        self.assertEqual(man["kapsam"], "acik")
        self.assertEqual(man["kaynak_petek"], "mini-petek")
        self.assertEqual(man["counts"], {"books": 1, "chunks": 2, "entities": 1, "relations": 2, "cards": 1})
        # D28/S-3: --kapsam acik manifest.paylasim bloğu (eski davranış alanları)
        self.assertEqual(man["paylasim"]["kapsam"], "acik")
        self.assertEqual(man["paylasim"]["kapsamdaki_eser"], 1)
        self.assertEqual(man["paylasim"]["paylasilabilir_eser"], 1)
        self.assertEqual(man["paylasim"]["disarida"], 2)
        self.assertEqual(man["paylasim"]["disarida_neden"], {"kisisel": 1, "mevcut": 1})
        for k in ("veri", "modeller", "python", "toplam"):
            self.assertIn(k, man["sizes_mb"])
        self.assertGreater(man["sizes_mb"]["veri"], 0)
        self.assertEqual(man["sizes_mb"]["modeller"], 0.0)
        self.assertIsInstance(man["notes"], list)
        self.assertEqual(man["msvc_runtime"], [], "--python-kurulum yok iken msvc_runtime boş liste olmalı")

        # rapor
        self.assertEqual(rapor["counts"], man["counts"])
        self.assertTrue(rapor["dogrulama"]["tamam"])
        self.assertEqual(rapor["lexical"]["chunk"], 2)

        # runtime/scripts kopyalanmış
        for ad in tp.TASINABILIR_SCRIPTS:
            self.assertTrue((hedef / "runtime" / "scripts" / ad).is_file(), f"runtime/scripts/{ad} yok")

        # şablonlar render edilmiş
        bat = (hedef / "BASLAT.bat").read_bytes()
        self.assertIn(b"runtime\\spaces\\mini-petek", bat)
        self.assertNotIn(b"@@SLUG@@", bat)
        self.assertIn(b"\r\n", bat)
        self.assertTrue((hedef / "ayarlar.env").is_file())
        beni = (hedef / "BENIOKU.txt").read_text(encoding="utf-8")
        self.assertIn("Mini Test Peteği", beni)
        self.assertIn("mini-petek", beni)
        self.assertIn("acik", beni)
        self.assertNotIn("@@", beni)

        # kapsam dışı slug hiçbir metin dosyasında yok
        for p in [hedef / "runtime" / "scripts" / a for a in tp.TASINABILIR_SCRIPTS] + [
                hedef / "BASLAT.bat", hedef / "BENIOKU.txt", hedef / "ayarlar.env",
                petek / "manifest.json", petek / "kimlikler.json", petek / "SPACE_GUIDE.md",
                petek / "index" / "entity_index.tsv", petek / "index" / "toc.jsonl",
                petek / "index" / "vector" / "_all.meta.jsonl",
                petek / "index" / "fact_cards" / "cards.jsonl",
                petek / "outputs" / "logs" / "esik_kalibrasyon.json"]:
            metin = p.read_text(encoding="utf-8")
            for yasak in ("kisisel-kitap", "mevcut-kitap"):
                self.assertNotIn(yasak, metin, f"{p.name} içinde kapsam dışı slug: {yasak}")

    def test_kapsam_yerel_tum_eserler(self):
        hedef, rapor = self._uret("paket_yerel", kapsam="yerel", dogrula=True)
        petek = self._petek(hedef)
        self.assertTrue(rapor["tamam"], rapor.get("dogrulama", {}).get("hatalar"))
        cld = sorted(d.name for d in (petek / "cleaned").iterdir() if d.is_dir())
        self.assertEqual(cld, ["acik-kitap", "kisisel-kitap", "mevcut-kitap"])
        with open(petek / "index" / "vector" / "_all.meta.jsonl", encoding="utf-8") as f:
            meta = [json.loads(l) for l in f if l.strip()]
        self.assertEqual(len(meta), 6)
        self.assertEqual(np.load(petek / "index" / "vector" / "_all.npy").shape, (6, 8))
        with open(petek / "index" / "fact_cards" / "cards.jsonl", encoding="utf-8") as f:
            kartlar = [json.loads(l) for l in f if l.strip()]
        self.assertEqual(len(kartlar), 4)  # karışık kart dahil
        self.assertEqual(np.load(petek / "index" / "fact_cards" / "cards.npy").shape, (4, 8))
        with open(petek / "outputs" / "logs" / "graph_edges_clean.jsonl", encoding="utf-8") as f:
            kenarlar = [json.loads(l) for l in f if l.strip()]
        self.assertEqual(len(kenarlar), 4)
        with open(petek / "outputs" / "logs" / "graph_entities_clean.jsonl", encoding="utf-8") as f:
            varliklar = [json.loads(l) for l in f if l.strip()]
        self.assertEqual(len(varliklar), 3)
        ei = (petek / "index" / "entity_index.tsv").read_text(encoding="utf-8").splitlines()
        self.assertEqual(len(ei), 5)  # başlık + 4
        self.assertEqual(len((petek / "index" / "toc.jsonl").read_text(encoding="utf-8").splitlines()), 6)
        kim = json.loads((petek / "kimlikler.json").read_text(encoding="utf-8"))
        self.assertEqual(sorted(kim["eserler"]), ["acik-kitap", "kisisel-kitap", "mevcut-kitap"])
        man = json.loads((petek / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(man["counts"], {"books": 3, "chunks": 6, "entities": 3, "relations": 4, "cards": 4})
        self.assertEqual(man["kapsam"], "yerel")
        # yerel kapsamda SPACE_GUIDE temizlenmez (kapsam dışı yok)
        self.assertIn("kisisel-kitap", (petek / "SPACE_GUIDE.md").read_text(encoding="utf-8"))
        beni = (hedef / "BENIOKU.txt").read_text(encoding="utf-8")
        self.assertIn("yerel", beni)
        self.assertIn("kişisel/belirsiz", beni)

    def test_kapsam_tum_varsayilan_tum_eserler(self):
        """D28/S-3: kapsam verilmezse VARSAYILAN tum — kisisel/mevcut dahil tüm eserler pakette."""
        hedef = self.tmp / "paket_tum"
        rapor = tp.paket_uret(self.kaynak, hedef, model_kopyala="yok", python_kurulum="yok", dogrula=True)
        petek = self._petek(hedef)
        self.assertTrue(rapor["tamam"], rapor.get("dogrulama", {}).get("hatalar"))
        self.assertEqual(rapor["kapsam"], "tum")
        cld = sorted(d.name for d in (petek / "cleaned").iterdir() if d.is_dir())
        self.assertEqual(cld, ["acik-kitap", "kisisel-kitap", "mevcut-kitap"])
        with open(petek / "index" / "vector" / "_all.meta.jsonl", encoding="utf-8") as f:
            meta = [json.loads(l) for l in f if l.strip()]
        self.assertEqual(len(meta), 6)
        self.assertEqual({m["book"] for m in meta}, {"acik-kitap", "kisisel-kitap", "mevcut-kitap"})
        self.assertEqual(np.load(petek / "index" / "vector" / "_all.npy").shape, (6, 8))
        with open(petek / "index" / "fact_cards" / "cards.jsonl", encoding="utf-8") as f:
            kartlar = [json.loads(l) for l in f if l.strip()]
        self.assertEqual(len(kartlar), 4)          # karışık kart dahil
        self.assertEqual(np.load(petek / "index" / "fact_cards" / "cards.npy").shape, (4, 8))
        with open(petek / "outputs" / "logs" / "graph_edges_clean.jsonl", encoding="utf-8") as f:
            kenarlar = [json.loads(l) for l in f if l.strip()]
        self.assertEqual(len(kenarlar), 4)
        with open(petek / "outputs" / "logs" / "graph_entities_clean.jsonl", encoding="utf-8") as f:
            varliklar = [json.loads(l) for l in f if l.strip()]
        self.assertEqual(len(varliklar), 3)
        self.assertEqual(len((petek / "index" / "entity_index.tsv").read_text(encoding="utf-8").splitlines()), 5)
        self.assertEqual(len((petek / "index" / "toc.jsonl").read_text(encoding="utf-8").splitlines()), 6)
        kim = json.loads((petek / "kimlikler.json").read_text(encoding="utf-8"))
        self.assertEqual(sorted(kim["eserler"]), ["acik-kitap", "kisisel-kitap", "mevcut-kitap"])
        man = json.loads((petek / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(man["kapsam"], "tum")
        self.assertEqual(man["counts"], {"books": 3, "chunks": 6, "entities": 3, "relations": 4, "cards": 4})
        psh = man["paylasim"]
        self.assertEqual(psh["kapsam"], "tum")
        self.assertEqual(psh["kapsamdaki_eser"], 3)
        self.assertEqual(psh["paylasilabilir_eser"], 3)
        self.assertEqual(psh["disarida"], 0)
        self.assertEqual(psh["disarida_neden"], {})
        self.assertIn("--kapsam acik", psh["not"])
        beni = (hedef / "BENIOKU.txt").read_text(encoding="utf-8")
        self.assertIn("'tum' kapsamındadır", beni)
        self.assertIn("--kapsam acik", beni)
        self.assertEqual(rapor["counts"], man["counts"])
        self.assertTrue(rapor["dogrulama"]["tamam"])
        # CLI varsayılanı da tum (--kuru, hedef yazmaz)
        import contextlib
        khedef = self.tmp / "kuru_tum"
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = tp.main(["--kaynak", str(self.kaynak), "--hedef", str(khedef), "--kuru",
                          "--model-kopyala", "yok", "--python-kurulum", "yok"])
        self.assertEqual(rc, 0, buf.getvalue())
        self.assertFalse(khedef.exists())
        self.assertIn("kapsam : tum", buf.getvalue())

    def test_kuru_hedef_olusturmaz(self):
        hedef = self.tmp / "kuru_hedef"
        rapor = tp.paket_uret(self.kaynak, hedef, kapsam="acik", model_kopyala="yok",
                              python_kurulum="yok", kuru=True)
        self.assertFalse(hedef.exists(), "--kuru hedef klasörü oluşturmamalı")
        self.assertTrue(rapor["kuru"])
        self.assertEqual(rapor["counts"], {"books": 1, "chunks": 2, "entities": 1, "relations": 2, "cards": 1})
        t = rapor["tahmini_sizes_mb"]
        for k in ("veri", "modeller", "python", "toplam"):
            self.assertIn(k, t)
        tb = rapor["tahmini_bayt"]
        self.assertGreater(tb["veri"], 0)
        self.assertEqual(tb["modeller"], 0)
        self.assertEqual(tb["python"], 0)
        self.assertEqual(tb["toplam"], tb["veri"])
        self.assertEqual(rapor["uyari"], None)

    def test_kaynak_tutarsiz_cards(self):
        bozuk = self.tmp / "bozuk_cards"
        shutil.copytree(self.kaynak, bozuk)
        C = np.load(bozuk / "index" / "fact_cards" / "cards.npy")
        np.save(bozuk / "index" / "fact_cards" / "cards.npy", C[:3])
        hedef = self.tmp / "hedef_bozuk"
        with self.assertRaises(tp.PaketHatasi) as ctx:
            tp.paket_uret(bozuk, hedef, model_kopyala="yok", python_kurulum="yok")
        mesaj = str(ctx.exception)
        self.assertIn("tutarsız", mesaj)
        self.assertIn("tazeleyin", mesaj)
        self.assertIn("cards.jsonl", mesaj)
        self.assertFalse(hedef.exists())

    def test_kaynak_tutarsiz_meta(self):
        bozuk = self.tmp / "bozuk_meta"
        shutil.copytree(self.kaynak, bozuk)
        mp = bozuk / "index" / "vector" / "_all.meta.jsonl"
        satirlar = mp.read_text(encoding="utf-8").splitlines()
        mp.write_text("\n".join(satirlar[:-1]) + "\n", encoding="utf-8")
        with self.assertRaises(tp.PaketHatasi) as ctx:
            tp.paket_uret(bozuk, self.tmp / "hedef_bozuk2", model_kopyala="yok", python_kurulum="yok")
        mesaj = str(ctx.exception)
        self.assertIn("tutarsız", mesaj)
        self.assertIn("_all.meta.jsonl", mesaj)
        self.assertIn("tazeleyin", mesaj)

    def test_hedef_dolu_hata_uzerine_yaz(self):
        hedef = self.tmp / "dolu_hedef"
        hedef.mkdir()
        (hedef / "eski.txt").write_text("eski paket", encoding="utf-8")
        with self.assertRaises(tp.PaketHatasi) as ctx:
            tp.paket_uret(self.kaynak, hedef, model_kopyala="yok", python_kurulum="yok")
        self.assertIn("hedef dolu", str(ctx.exception))
        self.assertIn("--uzerine-yaz", str(ctx.exception))
        # --kuru dolu hedefte hata vermez, uyarı verir
        kuru = tp.paket_uret(self.kaynak, hedef, model_kopyala="yok", python_kurulum="yok", kuru=True)
        self.assertTrue(kuru["hedef_dolu"])
        self.assertIn("--uzerine-yaz", kuru["uyari"] or "")
        # --uzerine-yaz ile silinip yeniden üretilir
        rapor = tp.paket_uret(self.kaynak, hedef, model_kopyala="yok", python_kurulum="yok", uzerine_yaz=True)
        self.assertTrue(rapor["tamam"])
        self.assertFalse((hedef / "eski.txt").exists())
        self.assertTrue((self._petek(hedef) / "manifest.json").is_file())

    def test_kimlikler_yok(self):
        bozuk = self.tmp / "kimliksiz"
        shutil.copytree(self.kaynak, bozuk)
        (bozuk / "kimlikler.json").unlink()
        # ESKİ davranış (--kapsam acik|yerel): kimlikler.json zorunlu
        with self.assertRaises(tp.PaketHatasi) as ctx:
            tp.paket_uret(bozuk, self.tmp / "hedef_kimliksiz", kapsam="acik",
                          model_kopyala="yok", python_kurulum="yok")
        self.assertIn("kimlikler.json", str(ctx.exception))
        # D28: varsayılan kapsam tum — kimlikler.json olmadan da cleaned'daki tüm eserler paketlenir
        hedef = self.tmp / "hedef_kimliksiz_tum"
        rapor = tp.paket_uret(bozuk, hedef, model_kopyala="yok", python_kurulum="yok")
        self.assertTrue(rapor["tamam"])
        man = json.loads((self._petek(hedef) / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(man["kapsam"], "tum")
        self.assertEqual(man["counts"]["books"], 3)
        self.assertEqual(man["counts"]["chunks"], 6)
        self.assertEqual(man["counts"]["cards"], 4)
        self.assertEqual(man["paylasim"]["kapsam"], "tum")
        self.assertEqual(man["paylasim"]["disarida"], 0)
        self.assertTrue(tp.paketi_dogrula(hedef, kaynak=bozuk)["tamam"])

    def test_hedef_kaynak_ic_ice_olamaz(self):
        with self.assertRaises(tp.PaketHatasi):
            tp.paket_uret(self.kaynak, self.kaynak / "paket", model_kopyala="yok", python_kurulum="yok")

    def test_dogrula_bozuk_senaryolar(self):
        hedef, rapor = self._uret("paket_dogrula")
        self.assertTrue(tp.paketi_dogrula(hedef, kaynak=self.kaynak)["tamam"])
        petek = self._petek(hedef)
        man_p = petek / "manifest.json"
        orijinal = man_p.read_text(encoding="utf-8")

        # 1) manifest notes'a kapsam dışı slug sızarsa
        man = json.loads(orijinal)
        man["notes"] = list(man["notes"]) + ["sızıntı: kisisel-kitap"]
        man_p.write_text(json.dumps(man, ensure_ascii=False, indent=2), encoding="utf-8")
        dog = tp.paketi_dogrula(hedef, kaynak=self.kaynak)
        self.assertFalse(dog["tamam"])
        self.assertTrue(any("kapsam_disi_slug_yok" in h for h in dog["hatalar"]), dog["hatalar"])
        man_p.write_text(orijinal, encoding="utf-8")

        # 2) manifest counts yanlışsa
        man = json.loads(orijinal)
        man["counts"]["chunks"] = 99
        man_p.write_text(json.dumps(man, ensure_ascii=False, indent=2), encoding="utf-8")
        dog = tp.paketi_dogrula(hedef, kaynak=self.kaynak)
        self.assertFalse(dog["tamam"])
        self.assertTrue(any("manifest_counts" in h for h in dog["hatalar"]), dog["hatalar"])
        man_p.write_text(orijinal, encoding="utf-8")
        self.assertTrue(tp.paketi_dogrula(hedef, kaynak=self.kaynak)["tamam"])

        # 3) lexical db silinirse
        db = petek / "index" / "lexical.sqlite"
        db.unlink()
        dog = tp.paketi_dogrula(hedef, kaynak=self.kaynak)
        self.assertFalse(dog["tamam"])
        self.assertTrue(any("lexical_var" in h for h in dog["hatalar"]), dog["hatalar"])

        # 4) cleaned'e fazladan eser konursa  (--kapsam acik: kapsam dışı eser sızıntısı senaryosu)
        yeniden = self.tmp / "paket_dogrula2"
        tp.paket_uret(self.kaynak, yeniden, kapsam="acik", model_kopyala="yok", python_kurulum="yok")
        p2 = self._petek(yeniden)
        shutil.copytree(self.kaynak / "cleaned" / "kisisel-kitap", p2 / "cleaned" / "kisisel-kitap")
        dog = tp.paketi_dogrula(yeniden, kaynak=self.kaynak)
        self.assertFalse(dog["tamam"])
        self.assertTrue(any("cleaned_dizinleri" in h for h in dog["hatalar"]), dog["hatalar"])

        # 5) meta'da kapsam dışı book (yapısal denetim) ve graf'ta kapsam dışı kaynak
        yeniden2 = self.tmp / "paket_dogrula3"
        tp.paket_uret(self.kaynak, yeniden2, kapsam="acik", model_kopyala="yok", python_kurulum="yok")
        p3 = self._petek(yeniden2)
        meta_p = p3 / "index" / "vector" / "_all.meta.jsonl"
        satirlar = meta_p.read_text(encoding="utf-8").splitlines()
        r0 = json.loads(satirlar[0])
        r0["book"] = "kisisel-kitap"
        satirlar[0] = json.dumps(r0, ensure_ascii=False)
        meta_p.write_text("\n".join(satirlar) + "\n", encoding="utf-8")
        dog = tp.paketi_dogrula(yeniden2, kaynak=self.kaynak)
        self.assertFalse(dog["tamam"])
        self.assertTrue(any("meta_books_kapsam" in h for h in dog["hatalar"]), dog["hatalar"])
        dog = tp.paketi_dogrula(yeniden2, kaynak=None)  # kaynaksız da yapısal kontrol çalışır
        self.assertFalse(dog["tamam"])
        self.assertTrue(any("meta_books_kapsam" in h for h in dog["hatalar"]), dog["hatalar"])
        # 6) graf kenarına kapsam dışı kaynak kitap eklenirse
        yeniden3 = self.tmp / "paket_dogrula4"
        tp.paket_uret(self.kaynak, yeniden3, kapsam="acik", model_kopyala="yok", python_kurulum="yok")
        p4 = self._petek(yeniden3)
        gp = p4 / "outputs" / "logs" / "graph_edges_clean.jsonl"
        g0 = json.loads(gp.read_text(encoding="utf-8").splitlines()[0])
        g0["kaynaklar"] = list(g0["kaynaklar"]) + [{"book": "mevcut-kitap", "page": 1}]
        gp.write_text(json.dumps(g0, ensure_ascii=False) + "\n", encoding="utf-8")
        dog = tp.paketi_dogrula(yeniden3, kaynak=self.kaynak)
        self.assertFalse(dog["tamam"])
        self.assertTrue(any("graf_kapsam" in h for h in dog["hatalar"]), dog["hatalar"])

    def test_python_kaynak_yok_erken_hata(self):
        hedef = self.tmp / "hedef_py_yok"
        with self.assertRaises(tp.PaketHatasi) as ctx:
            tp.paket_uret(self.kaynak, hedef, model_kopyala="yok", python_kurulum="kopyala",
                          python_kaynak=self.tmp / "olmayan_python")
        self.assertIn("--python-kaynak", str(ctx.exception))
        self.assertFalse(hedef.exists())

    def test_model_kaynak_yok_erken_hata(self):
        hedef = self.tmp / "hedef_model_yok"
        with self.assertRaises(tp.PaketHatasi) as ctx:
            tp.paket_uret(self.kaynak, hedef, model_kopyala="kopyala", python_kurulum="yok",
                          model_kaynak=self.tmp / "bos_hf")
        self.assertIn("model kaynağı bulunamadı", str(ctx.exception))
        self.assertFalse(hedef.exists())

    def test_kuru_model_ve_python_tahmini(self):
        hf = mini_hf(self.tmp)
        # python kaynağı olarak sistem python'unun bulunduğu dizini kullanma; sentetik dizin
        sahte_py = self.tmp / "sahte_python"
        sahte_py.mkdir()
        (sahte_py / "python.exe").write_bytes(b"MZ" + b"0" * 2000)
        hedef = self.tmp / "kuru_hedef2"
        rapor = tp.paket_uret(self.kaynak, hedef, kapsam="acik", kuru=True, runtime="cuda",
                              model_kopyala="kopyala", model_kaynak=hf,
                              python_kurulum="kopyala", python_kaynak=sahte_py)
        self.assertFalse(hedef.exists())
        t = rapor["tahmini_sizes_mb"]
        tb = rapor["tahmini_bayt"]
        self.assertGreater(tb["modeller"], 400_000)
        self.assertGreater(tb["python"], 2000)
        self.assertGreater(t["modeller"], 0)
        self.assertGreater(t["python"], 0)
        self.assertEqual(t["toplam"], round((tb["veri"] + tb["modeller"] + tb["python"]) / 1048576.0, 1))
        plan = rapor["plan"]
        self.assertEqual(len(plan["model_plani"]), 2)
        repolar = sorted(m["repo"] for m in plan["model_plani"])
        self.assertEqual(repolar, ["BAAI/bge-m3", "BAAI/bge-reranker-v2-m3"])
        # safetensors snapshot'ı seçilmeli
        m3 = [m for m in plan["model_plani"] if m["repo"] == "BAAI/bge-m3"][0]
        self.assertEqual(m3["snapshot"], "paket")
        self.assertEqual(m3["dosya"], 12)

    # ---- sızıntı taraması (şifre / yerel iz)
    def test_sifre_desenleri_birim(self):
        k = tp._metin_sizinti_desenleri
        self.assertEqual(k("temiz metin\n", []), [])
        self.assertIn("test123", k("parola test123", []))
        self.assertIn("OPENCODE_PASSWORD=", k("OPENCODE_PASSWORD=abc", []))
        self.assertIn("KOVAN_GATEWAY_PASSWORD=", k("KOVAN_GATEWAY_PASSWORD=abc", []))
        self.assertIn("KOVAN_LLM_API_KEY=<dolu>", k("KOVAN_LLM_API_KEY=sk-abc", []))
        self.assertEqual(k("KOVAN_LLM_API_KEY=\n", []), [])
        self.assertEqual(k("KOVAN_LLM_API_KEY=...\n", []), [])
        self.assertEqual(k("KOVAN_LLM_API_KEY=<kendi API anahtarınız>\n", []), [])
        self.assertIn("C:\\Users\\", k("C:\\Users\\kemal\\dosya", []))
        self.assertIn("D:\\kovan", k("D:/kovan/spaces", []))
        self.assertIn("108097", k("kullanici 108097", []))
        self.assertIn("service.json-parola", k('{"url": "http://127.0.0.1:1234", "password": "abc12345"}', []))
        self.assertIn("yerel-sir:service.json", k("içinde gizli-token-987654 var", [("service.json", "gizli-token-987654")]))

    def test_baska_kullanici_yolu_belge_icerigi_olarak_muaf(self):
        # LNIO makalesindeki 'C:\Users\2060x\...' gibi başka kullanıcı yolu belge içeriğidir, sızıntı değildir
        # (korpus_paketi ile aynı kural); BU makinenin kullanıcı klasörü ise yakalanır.
        d = self.tmp / "iz_baska"
        d.mkdir()
        (d / "a.md").write_text("runs: C:\\Users\\2060x\\Desktop\\runs\\lnio_v6", encoding="utf-8")
        self.assertEqual(tp._sifre_iz_tara(d, ek_sirlar=[]), [])
        if not tp._EV_KULLANICI:
            self.skipTest("home adı boş")
        (d / "b.md").write_text("C:\\Users\\" + tp._EV_KULLANICI + "\\Desktop\\not.txt", encoding="utf-8")
        sorunlar = tp._sifre_iz_tara(d, ek_sirlar=[])
        self.assertTrue(any("b.md" in s for s in sorunlar), sorunlar)
        self.assertFalse(any(s.startswith("a.md") for s in sorunlar), sorunlar)

    def test_eser_metnindeki_ornek_parola_belge_icerigidir(self):
        kok = self.tmp / "iz_parola" / "runtime" / "spaces" / "k"
        md, ayar = kok / "cleaned" / "m" / "m.md", kok / "config.json"
        md.parent.mkdir(parents=True)
        md.write_text('{"account_name": "spotify", "password": "CgR}U-F"}', encoding="utf-8")
        hedef = self.tmp / "iz_parola"
        self.assertEqual(tp._sifre_iz_tara(hedef, ek_sirlar=[]), [])
        self.assertEqual(len(tp._sifre_iz_tara(hedef, ek_sirlar=[("service.json", "CgR}U-F")])), 1)
        ayar.write_text('{"password": "supersecret123"}', encoding="utf-8")
        self.assertEqual(len(tp._sifre_iz_tara(hedef, ek_sirlar=[])), 1)

    def test_sifre_ve_yerel_iz_sizinti_taramasi(self):
        hedef, rapor = self._uret("paket_iz", dogrula=True)
        self.assertTrue(rapor["tamam"], rapor.get("dogrulama", {}).get("hatalar"))
        petek = self._petek(hedef)
        # 0) temiz sentetik paket geçer
        self.assertTrue(tp.paketi_dogrula(hedef, kaynak=self.kaynak)["tamam"])

        # 1) metin dosyasına test123 konursa (BENIOKU.txt)
        beni = hedef / "BENIOKU.txt"
        beni_oz = beni.read_text(encoding="utf-8")
        beni.write_text(beni_oz + "\ntest123\n", encoding="utf-8")
        dog = tp.paketi_dogrula(hedef, kaynak=self.kaynak)
        self.assertFalse(dog["tamam"])
        h = [x for x in dog["hatalar"] if x.startswith("sifre_yerel_iz_yok")]
        self.assertTrue(h, dog["hatalar"])
        self.assertIn("BENIOKU.txt", h[0])
        self.assertIn("test123", h[0])
        beni.write_text(beni_oz, encoding="utf-8")
        self.assertTrue(tp.paketi_dogrula(hedef, kaynak=self.kaynak)["tamam"])

        # 2) ayarlar.env içinde dolu KOVAN_LLM_API_KEY
        ay = hedef / "ayarlar.env"
        ay_oz = ay.read_text(encoding="utf-8")
        ay.write_text(ay_oz.replace("\nKOVAN_LLM_API_KEY=\n", "\nKOVAN_LLM_API_KEY=sk-gizli-123456\n"),
                      encoding="utf-8")
        dog = tp.paketi_dogrula(hedef, kaynak=self.kaynak)
        self.assertFalse(dog["tamam"])
        h = [x for x in dog["hatalar"] if x.startswith("sifre_yerel_iz_yok")]
        self.assertTrue(h and "ayarlar.env" in h[0] and "KOVAN_LLM_API_KEY=<dolu>" in h[0], dog["hatalar"])
        ay.write_text(ay_oz, encoding="utf-8")

        # 3) space metadata'sında yerel yol + kullanıcı adı (manifest.json)
        man_p = petek / "manifest.json"
        man_oz = man_p.read_text(encoding="utf-8")
        man_p.write_text(man_oz.replace('"mini-petek"',
                                        # klasör yolu yalnız BU makinenin kullanıcısı için sızıntıdır (CI'da ad farklı)
                                        '"mini-petek C:\\\\Users\\\\' + tp._EV_KULLANICI
                                        + '\\\\x 108097 D:\\\\kovan"', 1),
                         encoding="utf-8")
        dog = tp.paketi_dogrula(hedef, kaynak=self.kaynak)
        self.assertFalse(dog["tamam"])
        h = [x for x in dog["hatalar"] if x.startswith("sifre_yerel_iz_yok")]
        self.assertTrue(h and "manifest.json" in h[0], dog["hatalar"])
        for desen in ("108097", "C:\\Users\\", "D:\\kovan"):
            self.assertIn(desen, h[0])
        man_p.write_text(man_oz, encoding="utf-8")

        # 4) service.json / .env gibi bu PC'ye ait sır değeri (değer rapora yazılmaz)
        sg = petek / "SPACE_GUIDE.md"
        sg_oz = sg.read_text(encoding="utf-8")
        sg.write_text(sg_oz + "\nnot: gizli-token-987654\n", encoding="utf-8")
        with mock.patch.object(tp, "_yerel_sirlar", return_value=[("service.json", "gizli-token-987654")]):
            dog = tp.paketi_dogrula(hedef, kaynak=self.kaynak)
        self.assertFalse(dog["tamam"])
        h = [x for x in dog["hatalar"] if x.startswith("sifre_yerel_iz_yok")]
        self.assertTrue(h and "SPACE_GUIDE.md" in h[0] and "yerel-sir:service.json" in h[0], dog["hatalar"])
        self.assertNotIn("gizli-token-987654", h[0], "sır değeri rapora yazılmamalı")
        sg.write_text(sg_oz, encoding="utf-8")
        self.assertTrue(tp.paketi_dogrula(hedef, kaynak=self.kaynak)["tamam"])

    def test_runtime_pycache_temizlenir_ve_dogrulama_yakalar(self):
        hedef = self.tmp / "paket_pyc"
        orig = tp.lexical.kur

        def fake_kur(space, **kw):
            r = orig(space, **kw)
            pc = hedef / "runtime" / "scripts" / "__pycache__"
            pc.mkdir(parents=True, exist_ok=True)
            (pc / "sahte.cpython-311.pyc").write_bytes(b"x" + b"test123" + b"y")
            (hedef / "runtime" / "scripts" / "kalan.pyc").write_bytes(b"pyc")
            return r

        with mock.patch.object(tp.lexical, "kur", side_effect=fake_kur):
            rapor = tp.paket_uret(self.kaynak, hedef, kapsam="acik", model_kopyala="yok",
                                  python_kurulum="yok", dogrula=True)
        self.assertTrue(rapor["tamam"], rapor.get("dogrulama", {}).get("hatalar"))
        self.assertFalse((hedef / "runtime" / "scripts" / "__pycache__").exists(),
                         "üretim sonunda runtime/scripts/__pycache__ silinmeli")
        self.assertEqual([p for p in (hedef / "runtime").rglob("*.pyc")], [])

        # üretimden sonra konan pyc/pycache: doğrulama hem pycache hem test123 baytını yakalar
        pc = hedef / "runtime" / "scripts" / "__pycache__"
        pc.mkdir(parents=True)
        (pc / "kovan_llm.cpython-311.pyc").write_bytes(b"xx test123 yy")
        dog = tp.paketi_dogrula(hedef, kaynak=self.kaynak)
        self.assertFalse(dog["tamam"])
        self.assertTrue(any(x.startswith("pycache_yok") for x in dog["hatalar"]), dog["hatalar"])
        h = [x for x in dog["hatalar"] if x.startswith("sifre_yerel_iz_yok")]
        self.assertTrue(h and "kovan_llm.cpython-311.pyc" in h[0] and "test123" in h[0], dog["hatalar"])
        shutil.rmtree(pc)

        # runtime içinde yerel log (paket_kurulum.log / run.log) yasak
        log_p = hedef / "runtime" / "paket_kurulum.log"
        log_p.write_text("uv install C:\\Users\\108097\\...\n", encoding="utf-8")
        dog2 = tp.paketi_dogrula(hedef, kaynak=self.kaynak)
        self.assertFalse(dog2["tamam"])
        self.assertTrue(any(x.startswith("yerel_log_yok") for x in dog2["hatalar"]), dog2["hatalar"])
        self.assertTrue(any(x.startswith("sifre_yerel_iz_yok") for x in dog2["hatalar"]), dog2["hatalar"])
        log_p.unlink()
        (hedef / "runtime" / "run.log").write_text("x\n", encoding="utf-8")
        dog3 = tp.paketi_dogrula(hedef, kaynak=self.kaynak)
        self.assertFalse(dog3["tamam"])
        self.assertTrue(any(x.startswith("yerel_log_yok") for x in dog3["hatalar"]), dog3["hatalar"])

    def test_uretim_sonu_sizinti_taramasi_paket_hatasi(self):
        bozuk = self.tmp / "kaynak_test123"
        shutil.copytree(self.kaynak, bozuk)
        md = bozuk / "cleaned" / "acik-kitap" / "acik-kitap.md"
        md.write_text(md.read_text(encoding="utf-8") + "\nparola test123\n", encoding="utf-8")
        hedef = self.tmp / "paket_sizinti"
        with self.assertRaises(tp.PaketHatasi) as ctx:
            tp.paket_uret(bozuk, hedef, kapsam="acik", model_kopyala="yok", python_kurulum="yok")
        mesaj = str(ctx.exception)
        self.assertIn("sızıntı", mesaj)
        self.assertIn("test123", mesaj)

    def test_kurulum_log_yolu_paket_disinda(self):
        hedef = self.tmp / "herhangi_paket"
        log_p = tp.kurulum_log_yolu(hedef)
        self.assertEqual(log_p.name, "herhangi_paket.kurulum.log")
        self.assertEqual(log_p.parent, hedef.parent)
        self.assertFalse(log_p.resolve().is_relative_to(hedef.resolve()))


# =========================================================================== #
# 3) Model kopyalama + uv komutu (ağır iş yok)
# =========================================================================== #
class TestModelVePython(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="kovan_paket_model_"))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_model_kopyala_sentetik_safetensors(self):
        kaynak = mini_petek(self.tmp)
        hf = mini_hf(self.tmp)
        hedef = self.tmp / "paket_model"
        rapor = tp.paket_uret(kaynak, hedef, kapsam="acik", model_kopyala="kopyala",
                              model_kaynak=hf, python_kurulum="yok", dogrula=True)
        self.assertTrue(rapor["tamam"], rapor.get("dogrulama", {}).get("hatalar"))
        hub = hedef / "models" / "hf" / "hub"
        m3_cache = hub / "models--BAAI--bge-m3"
        self.assertEqual((m3_cache / "refs" / "main").read_text(encoding="utf-8").strip(), "paket")
        m3_snap = m3_cache / "snapshots" / "paket"
        beklenen = {"model.safetensors", "config.json", "config_sentence_transformers.json", "modules.json",
                    "sentence_bert_config.json", "special_tokens_map.json", "tokenizer.json",
                    "tokenizer_config.json", "sentencepiece.bpe.model", "1_Pooling/config.json",
                    "colbert_linear.pt", "sparse_linear.pt"}
        bulunan = {p.relative_to(m3_snap).as_posix() for p in m3_snap.rglob("*") if p.is_file()}
        self.assertEqual(bulunan, beklenen)
        self.assertEqual((m3_snap / "model.safetensors").read_bytes(), b"ST" * 200_000)  # safetensors snapshot'ından
        self.assertFalse((m3_snap / "pytorch_model.bin").exists(), "pytorch_model.bin kopyalanmamalı")
        for yasak in ("onnx", "imgs", "README.md", ".gitattributes"):
            self.assertFalse((m3_snap / yasak).exists(), f"{yasak} kopyalanmamalı")

        rr_cache = hub / "models--BAAI--bge-reranker-v2-m3"
        self.assertEqual((rr_cache / "refs" / "main").read_text(encoding="utf-8").strip(), "ccc333")
        rr_snap = rr_cache / "snapshots" / "ccc333"
        rr_dosyalar = {p.relative_to(rr_snap).as_posix() for p in rr_snap.rglob("*") if p.is_file()}
        self.assertEqual(rr_dosyalar, {"model.safetensors", "config.json", "sentencepiece.bpe.model",
                                       "special_tokens_map.json", "tokenizer.json", "tokenizer_config.json"})
        self.assertFalse((rr_snap / "README.md").exists())

        # kovan_paths paket içindeki models/hf'yi çözebilmeli (öncelik refs/main)
        r = run_py(
            "import kovan_paths as kp\n"
            "print(kp.embedding_model_dir())\n"
            "print(kp.reranker_model_dir())\n",
            {"KOVAN_MODELS_DIR": hedef / "models" / "hf"})
        self.assertEqual(r.returncode, 0, r.stderr)
        satirlar = r.stdout.strip().splitlines()
        self.assertEqual(Path(satirlar[0]).resolve(), m3_snap.resolve())
        self.assertEqual(Path(satirlar[1]).resolve(), rr_snap.resolve())

        man = json.loads((hedef / "runtime" / "spaces" / "mini-petek" / "manifest.json").read_text(encoding="utf-8"))
        self.assertTrue(man["model_kopyalandi"])
        self.assertGreater(man["sizes_mb"]["modeller"], 0)

    def test_uv_pip_komutu_cpu_cuda(self):
        with mock.patch.object(tp.shutil, "which", return_value="/usr/bin/uv"):
            k_cpu = tp.uv_pip_komutu("C:/hedef/python/python.exe", "cpu")
            k_cuda = tp.uv_pip_komutu("C:/hedef/python/python.exe", "cuda")
        self.assertEqual(k_cpu[0], "/usr/bin/uv")
        self.assertEqual(k_cpu[1:3], ["pip", "install"])
        self.assertIn("--python", k_cpu)
        self.assertIn("C:/hedef/python/python.exe", k_cpu)
        self.assertIn("--index-strategy", k_cpu)
        self.assertIn("unsafe-best-match", k_cpu)
        self.assertIn("--break-system-packages", k_cpu)
        i = k_cpu.index("--extra-index-url")
        self.assertEqual(k_cpu[i + 1], "https://download.pytorch.org/whl/cpu")
        self.assertIn("torch==2.7.1+cpu", k_cpu)
        self.assertIn("transformers==5.24.1", k_cpu)
        self.assertIn("sentence-transformers==6.3.0", k_cpu)
        self.assertIn("scikit-learn==1.9.1", k_cpu)  # sentence-transformers zorunlu bağımlılığı
        j = k_cuda.index("--extra-index-url")
        self.assertEqual(k_cuda[j + 1], "https://download.pytorch.org/whl/cu126")
        self.assertIn("torch==2.7.1+cu126", k_cuda)
        self.assertNotIn("scikit-learn", tp.PAKET_PINLERI[0].lower())
        with mock.patch.object(tp.shutil, "which", return_value=None):
            with self.assertRaises(tp.PaketHatasi) as ctx:
                tp.uv_pip_komutu("python.exe", "cpu")
        self.assertIn("uv", str(ctx.exception))

    def test_python_kaynak_bul_acik_verilince(self):
        sahte = self.tmp / "py"
        sahte.mkdir()
        (sahte / "python.exe").write_bytes(b"MZ")
        self.assertEqual(tp.python_kaynak_bul(sahte).resolve(), sahte.resolve())
        with self.assertRaises(tp.PaketHatasi):
            tp.python_kaynak_bul(self.tmp / "yok")

    @unittest.skipUnless(os.name == "nt", "Windows DLL kopyalama testi")
    def test_python_kopyala_log_paket_disinda_ve_msvc_dll(self):
        kaynak = mini_petek(self.tmp)
        sahte_py = self.tmp / "sahte_python_kaynak"
        sahte_py.mkdir()
        (sahte_py / "python.exe").write_bytes(b"MZ" + b"0" * 100)
        (sahte_py / "__pycache__").mkdir()
        (sahte_py / "__pycache__" / "x.cpython-311.pyc").write_bytes(b"pyc")
        hedef = self.tmp / "paket_py"

        class _R:
            returncode = 0
            stdout = "kurulum tamam stdout"
            stderr = "uv stderr satiri"

        with mock.patch.object(tp, "uv_pip_komutu", lambda py_exe, runtime="cpu": ["uv", "pip", "install"]), \
                mock.patch.object(tp.subprocess, "run", return_value=_R()) as mrun, \
                mock.patch.object(tp, "python_dogrula",
                                 return_value={"torch": "2.7.1+cpu", "cuda": False, "transformers": "5.24.1",
                                               "st": "6.3.0", "fts5": True}) as mdog:
            rapor = tp.paket_uret(kaynak, hedef, kapsam="acik", model_kopyala="yok",
                                  python_kurulum="kopyala", python_kaynak=sahte_py, dogrula=True)
        self.assertTrue(rapor["tamam"], rapor.get("dogrulama", {}).get("hatalar"))
        self.assertEqual(mrun.call_args.kwargs["env"].get("PYTHONDONTWRITEBYTECODE"), "1")
        self.assertEqual(mdog.call_count, 1)
        # kaynak python'daki __pycache__ kopyalanmadı; python/ altında pyc yok
        self.assertFalse((hedef / "python" / "__pycache__").exists())
        self.assertEqual([p for p in (hedef / "python").glob("*.pyc")], [])
        # kurulum log'u paket dışında: <hedef>.kurulum.log
        log_p = tp.kurulum_log_yolu(hedef)
        self.assertEqual(log_p.name, "paket_py.kurulum.log")
        self.assertFalse(log_p.resolve().is_relative_to(hedef.resolve()))
        self.assertTrue(log_p.is_file())
        log_metin = log_p.read_text(encoding="utf-8")
        self.assertIn("kurulum tamam stdout", log_metin)
        self.assertIn("uv stderr satiri", log_metin)
        self.assertFalse((hedef / "runtime" / "paket_kurulum.log").exists())
        self.assertEqual(list(hedef.rglob("*.log")), [], "paket içinde .log dosyası olmamalı")
        # VC++ DLL'leri python/ içinde + manifest msvc_runtime
        man = json.loads((hedef / "runtime" / "spaces" / "mini-petek" / "manifest.json").read_text(encoding="utf-8"))
        self.assertIsInstance(man["msvc_runtime"], list)
        for dll in tp.MSVC_RUNTIME_ZORUNLU:
            self.assertIn(dll, man["msvc_runtime"])
            p_dll = hedef / "python" / dll
            self.assertTrue(p_dll.is_file(), f"python/{dll} kopyalanmalı")
            self.assertGreater(p_dll.stat().st_size, 0)
        self.assertTrue(rapor["python"]["msvc_runtime"])
        self.assertEqual(Path(rapor["python"]["log"]).resolve(), log_p.resolve())
        # zorunlu DLL silinirse --dogrula hata verir
        (hedef / "python" / "msvcp140.dll").unlink()
        dog = tp.paketi_dogrula(hedef, kaynak=kaynak)
        self.assertFalse(dog["tamam"])
        self.assertTrue(any(x.startswith("msvc_runtime_dll") for x in dog["hatalar"]), dog["hatalar"])
        # manifest msvc_runtime alanı yoksa da doğrulama şema hatası verir
        man["msvc_runtime"] = []
        (hedef / "runtime" / "spaces" / "mini-petek" / "manifest.json").write_text(
            json.dumps(man, ensure_ascii=False, indent=2), encoding="utf-8")
        dog2 = tp.paketi_dogrula(hedef, kaynak=kaynak)
        self.assertFalse(dog2["tamam"])


# =========================================================================== #
# 4) Arama arayüzü (tasinabilir_ara)
# =========================================================================== #
class TestTasinabilirAra(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="kovan_paket_ara_"))
        cls.kaynak = mini_petek(cls.tmp)
        cls.hedef_acik = cls.tmp / "paket_acik"
        cls.rapor_acik = tp.paket_uret(cls.kaynak, cls.hedef_acik, kapsam="acik",
                                       model_kopyala="yok", python_kurulum="yok", dogrula=True)
        cls.petek_acik = cls.hedef_acik / "runtime" / "spaces" / "mini-petek"
        cls.hedef_yerel = cls.tmp / "paket_yerel"
        tp.paket_uret(cls.kaynak, cls.hedef_yerel, kapsam="yerel", model_kopyala="yok", python_kurulum="yok")
        cls.petek_yerel = cls.hedef_yerel / "runtime" / "spaces" / "mini-petek"

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    # ---- TR→EN sözlük
    def test_tr_en_kisa_ceviri(self):
        t = ta.ceviri_terimleri_kisa("uçağın kararlılığı ve kontrolü")
        for beklenen in ("aircraft", "stability", "control"):
            self.assertIn(beklenen, t, t)
        t2 = ta.ceviri_terimleri_kisa("hava aracı itki güdüm")
        for beklenen in ("air", "vehicle", "thrust", "guidance"):
            self.assertIn(beklenen, t2, t2)
        t3 = ta.ceviri_terimleri_kisa("titreşimler ve basınç değişimi")
        self.assertIn("vibration", t3, t3)
        self.assertIn("pressure", t3, t3)
        t4 = ta.ceviri_terimleri_kisa("dinamiği incelenir")
        self.assertIn("dynamics", t4, t4)  # k→g yumuşaması: dinamiği -> dinamigi
        self.assertEqual(ta.ceviri_terimleri_kisa("merhaba dünya"), [])
        self.assertNotIn("velocity", ta.ceviri_terimleri_kisa("hizmet"))  # kısa kök yanlış eşleşmesin
        # arama terimleri: özgün tokenlar korunur + çeviri eklenir, tekrarsız
        terim = ta.arama_terimleri("Uçak stability kararlılık")
        self.assertIn("ucak", terim)
        self.assertIn("stability", terim)
        self.assertIn("aircraft", terim)
        self.assertEqual(len(terim), len(set(terim)))

    def test_tr_en_kisa_genis_sozluk_morfoloji_ifade(self):
        # sözlük hedefi ~150-250 terim (tek kelime + çok kelimeli ifadeler)
        self.assertGreaterEqual(len(ta.TR_EN_KISA), 150)
        self.assertLessEqual(len(ta.TR_EN_KISA), 260)
        # morfoloji: ekli kelimeler → kök (önek <=4, k→g / p→b / t→d / ç→c yumuşaması)
        for kelime, beklenen in (
            ("otorotasyonu", "autorotation"),
            ("kararlılığı", "stability"),
            ("kanatçığı", "aileron"),
            ("kanatçıkların", "aileron"),
            ("denetiminin", "control"),
            ("uçak", "aircraft"),
            ("uçağın", "aircraft"),
            ("dinamiği", "dynamics"),
        ):
            tok = ta._tr_tokenler(kelime)[0]
            self.assertEqual(ta._tr_en_esle(tok), beklenen, f"{kelime} → {tok}")
        # kelime çevirileri
        self.assertEqual(ta.ceviri_terimleri_kisa("otorotasyon nedir?"), ["autorotation"])
        self.assertIn("autorotation", ta.arama_terimleri("otorotasyon nedir?"))
        for kelime, beklenen in (("kararlılığı", "stability"), ("kanatçığı", "aileron"),
                                 ("denetiminin", "control"), ("uçak", "aircraft")):
            self.assertIn(beklenen, ta.ceviri_terimleri_kisa(kelime), kelime)
        # uçuş dinamiği / aerodinamik / kontrol / kestirim / helikopter alanları
        for soru, beklenenler in (
            ("yunuslama yalpalama sapma", ("pitch", "roll", "yaw")),
            ("perdovites ve hücum açısı", ("stall", "angle", "attack")),
            ("kaldırma ve sürüklenme", ("lift", "drag")),
            ("sönümleme ve doğal frekans", ("damping", "natural", "frequency")),
            ("geri besleme kontrolü", ("feedback", "control")),
            ("doğrusal olmayan durum kestirimi", ("nonlinear", "state", "estimation")),
            ("en iyi yörünge planlama", ("optimal", "trajectory", "planning")),
            ("kararlılık payı", ("stability", "margin")),
            ("hücum açısı", ("angle", "attack")),
        ):
            t = ta.ceviri_terimleri_kisa(soru)
            for b in beklenenler:
                self.assertIn(b, t, f"{soru!r} → {t}")
        # yanlış pozitif koruması: kısa kökler / ilgisiz kelimeler eşleşmemeli
        self.assertEqual(ta.ceviri_terimleri_kisa("merhaba dünya"), [])
        self.assertNotIn("velocity", ta.ceviri_terimleri_kisa("hizmet"))

    # ---- kelime araması (gerçek sentetik lexical.sqlite; model yok)
    def test_kelime_ara_lexical_db(self):
        with mock.patch.dict(os.environ, {"KOVAN_SPACE": str(self.petek_acik)}):
            t = ta.kelime_ara("kararlılık", k=3)
        self.assertTrue(t, "Türkçe 'kararlılık' → stability ile eşleşmeli")
        bm25, meta = t[0]
        self.assertGreater(bm25, 0.0)
        self.assertEqual(meta["book"], "acik-kitap")
        self.assertIn("stability", meta["text"])
        skorlar = [s for s, _m in t]
        self.assertEqual(skorlar, sorted(skorlar, reverse=True))
        with mock.patch.dict(os.environ, {"KOVAN_SPACE": str(self.petek_acik)}):
            self.assertEqual(ta.kelime_ara("", k=3), [])
            self.assertEqual(ta.kelime_ara("zzzzqqqq", k=3), [])

    def test_kelime_ara_db_yoksa_kurar(self):
        kopya = self.tmp / "db_yok_petek"
        if kopya.exists():
            shutil.rmtree(kopya)
        shutil.copytree(self.petek_acik, kopya)
        db = kopya / "index" / "lexical.sqlite"
        db.unlink()
        with mock.patch.dict(os.environ, {"KOVAN_SPACE": str(kopya)}):
            t = ta.kelime_ara("aircraft", k=3)
        self.assertTrue(db.is_file(), "db yoksa lexical_indeks.kur ile yeniden kurulmalı")
        self.assertTrue(t)
        self.assertEqual(t[0][1]["book"], "acik-kitap")

    def test_kelime_ara_otorotasyon_sentetik_petek(self):
        """'otorotasyon nedir?' → TR→EN çeviri (autorotation) ile ilk sırada otorotasyon dokümanı gelmeli."""
        import lexical_indeks as lx
        kopya = self.tmp / "oto_petek"
        if kopya.exists():
            shutil.rmtree(kopya)
        shutil.copytree(self.petek_acik, kopya)
        # İlgili doküman yalnız İngilizce 'autorotation' içerir (Türkçe 'otorotasyon' geçmez);
        # ilgisiz dokümanlar ise sorgudaki 'nedir' kelimesini içerir. Çeviri olmadan 'nedir' ilgisiz
        # sayfaları getirirdi; 'autorotation' terimi eklenince otorotasyon sayfası ilk sıraya gelir.
        meta = [
            {"book": "acik-kitap", "p0": 10, "p1": 10, "kind": "book", "loc": "s.10",
             "text": "Autorotation is a helicopter descent technique used after engine failure; "
                     "autorotation requires careful pitch and rotor speed control."},
            {"book": "acik-kitap", "p0": 11, "p1": 11, "kind": "book", "loc": "s.11",
             "text": "During autorotation the pilot lowers collective pitch and flares before landing."},
            {"book": "acik-kitap", "p0": 2, "p1": 2, "kind": "book", "loc": "s.2",
             "text": "aircraft stability control wing surface"},
            {"book": "acik-kitap", "p0": 3, "p1": 3, "kind": "book", "loc": "s.3",
             "text": "longitudinal stability and control derivatives"},
        ] + [
            {"book": "acik-kitap", "p0": 20 + i, "p1": 20 + i, "kind": "book", "loc": f"s.{20 + i}",
             "text": f"Uçak kararlılığı nedir? {i + 1}. bölümde genel bir soru: bu kavram nedir?"}
            for i in range(6)
        ]
        _jsonl_yaz(kopya / "index" / "vector" / "_all.meta.jsonl", meta)
        lx.kur(kopya, sessiz=True, zorla=True)
        terimler = ta.arama_terimleri("otorotasyon nedir?")
        self.assertIn("otorotasyon", terimler)
        self.assertIn("nedir", terimler)
        self.assertIn("autorotation", terimler)
        with mock.patch.dict(os.environ, {"KOVAN_SPACE": str(kopya)}):
            sonuc = ta.kelime_ara("otorotasyon nedir?", k=3)
        self.assertTrue(sonuc)
        ilk_bm25, ilk_meta = sonuc[0]
        self.assertEqual(ilk_meta["book"], "acik-kitap")
        self.assertIn("autorotation", ilk_meta["text"].lower())
        self.assertIn(ilk_meta["p0"], (10, 11))
        self.assertGreater(ilk_bm25, 0.0)
        # 'otorotasyon' geçen dokümanlar ilk iki sırada (ilgisiz 'stability' sayfaları değil)
        self.assertTrue(all("autorotation" in m["text"].lower() for _s, m in sonuc[:2]), sonuc)

    # ---- anlamsal arama (sahte model; gerçek model yüklenmez)
    def _sahte_modeller(self, vek):
        class _Emb:
            def encode(self, texts, normalize_embeddings=True):
                return np.asarray([vek], dtype=np.float32)
        return _Emb()

    def test_anlamsal_ara_kimlik_filtresi_yok_ve_cand(self):
        cagrilar = {}

        def sahte_rerank(rr, q, metinler):
            cagrilar["metinler"] = list(metinler)
            return [0.99 - 0.01 * i for i in range(len(metinler))]

        # yerel kapsamlı pakette kişisel chunk da var; sorgu vektörü kişisel chunk'a en yakın
        vek = np.zeros(8, dtype=np.float32)
        vek[1] = 1.0
        with mock.patch.dict(os.environ, {"KOVAN_SPACE": str(self.petek_yerel)}), \
                mock.patch.object(ak, "emb_model", lambda: self._sahte_modeller(vek)), \
                mock.patch.object(ak, "rerank_model", lambda: object()), \
                mock.patch.object(ak, "rerank_puanla", sahte_rerank), \
                mock.patch.object(ta.kp, "cpu_hizli", lambda: True, create=True), \
                mock.patch.object(ak, "CAND_CPU_HIZLI", 2, create=True):
            sonuc = ta.anlamsal_ara("kisisel notlar", k=2)
        self.assertEqual(len(sonuc), 2)
        self.assertEqual(sonuc[0][0]["book"], "kisisel-kitap", "yerel aramada kimlik filtresi UYGULANMAMALI")
        self.assertEqual(sonuc[0][0]["p0"], 3)
        self.assertEqual(len(cagrilar["metinler"]), 2, "CPU hızlı modda cand = CAND_CPU_HIZLI")
        self.assertAlmostEqual(sonuc[0][1], 0.99)

        # CPU hızlı mod kapalı: cand 24 (6 satırın tümü reranker'a gider)
        cagrilar.clear()
        with mock.patch.dict(os.environ, {"KOVAN_SPACE": str(self.petek_yerel)}), \
                mock.patch.object(ak, "emb_model", lambda: self._sahte_modeller(vek)), \
                mock.patch.object(ak, "rerank_model", lambda: object()), \
                mock.patch.object(ak, "rerank_puanla", sahte_rerank), \
                mock.patch.object(ta.kp, "cpu_hizli", lambda: False, create=True):
            sonuc2 = ta.anlamsal_ara("kisisel notlar", k=1)
        self.assertEqual(len(cagrilar["metinler"]), 6)
        self.assertEqual(len(sonuc2), 1)
        self.assertEqual(sonuc2[0][0]["book"], "kisisel-kitap")

    # ---- cevapla / sunum
    def _sahte_sonuclar(self):
        uzun = "aircraft stability control " * 30
        return (
            [({"book": "acik-kitap", "p0": 1, "p1": 1, "text": uzun}, 0.9123),
             ({"book": "acik-kitap", "p0": 2, "p1": 2, "text": "longitudinal stability"}, 0.501)],
            [(7.456, {"book": "acik-kitap", "p0": 2, "p1": 2, "text": "longitudinal stability and control derivatives"})],
        )

    def test_cevapla_anahtarsiz_yerel_arama(self):
        sem, lex = self._sahte_sonuclar()
        with mock.patch.object(ta, "anlamsal_ara", lambda soru, k=5: sem), \
                mock.patch.object(ta, "kelime_ara", lambda soru, k=5: lex), \
                mock.patch.object(ha, "ask_hibrit", side_effect=AssertionError("LLM çağrılmamalı")):
            with mock.patch.dict(os.environ, {}, clear=False):
                os.environ.pop("KOVAN_LLM_API_KEY", None)
                out = ta.cevapla("kararlılık nedir", k=2)
        self.assertIn("== kararlılık nedir", out)
        self.assertIn("[S1] acik-kitap · s.1-1 · skor 0.91", out)
        self.assertIn("[S2] acik-kitap · s.2-2 · skor 0.50", out)
        self.assertIn("[L1] acik-kitap · s.2-2 · bm25 7.46", out)
        self.assertIn("…", out)
        self.assertNotIn("[MOTOR:", out)
        # 240 karakter kırpma + tek satır
        s1_satirlari = [s for s in out.splitlines() if s.startswith("[S1]")]
        self.assertEqual(len(s1_satirlari), 1)
        idx = out.splitlines().index(s1_satirlari[0])
        metin_satiri = out.splitlines()[idx + 1]
        self.assertLessEqual(len(metin_satiri.strip()), 241)
        self.assertTrue(metin_satiri.strip().endswith("…"))

    def test_cevapla_sonuc_yok_onerisi(self):
        with mock.patch.object(ta, "anlamsal_ara", lambda soru, k=5: []), \
                mock.patch.object(ta, "kelime_ara", lambda soru, k=5: []):
            with mock.patch.dict(os.environ, {}, clear=False):
                os.environ.pop("KOVAN_LLM_API_KEY", None)
                out = ta.cevapla("hiçbir şey", k=3)
        self.assertEqual(out.count("sonuç bulunamadı"), 2)
        self.assertIn("deneyin", out)

    def test_cevapla_llm_native_hata_ret(self):
        sem, lex = self._sahte_sonuclar()
        native = {
            "motor": "KOVAN-native", "etiket": "[MOTOR: KOVAN-native]",
            "text": "Kararlılık [K1] ve [K2] ile açıklanır.", "sources": ["acik-kitap s.1-1 (rr=0.91)"],
            "sources_note": None, "ret": False, "hata": None,
            "uyari": "UYARI: geçersiz atıf: K9 (verilen kaynak: K1-K2, G1-G2)",
            "lexical_uyari": "UYARI: lexical indeks kaynak imzası güncel değil",
        }
        hata = {
            "motor": "HATA-LLM", "etiket": "[MOTOR: HATA — LLM: zaman aşımı]",
            "text": "LLM hatası: zaman aşımı", "sources": [], "sources_note": None,
            "ret": False, "hata": "zaman aşımı", "uyari": None,
        }
        ret = {
            "motor": "KOVAN-ret", "etiket": "[MOTOR: KOVAN-ret — kaynak yetersiz]",
            "text": "Kaynaklarda yok. Bu soruya ilişkin yeterli kanıt bulunamadı.",
            "sources": [], "sources_note": "Kaynak yetersiz: adaylar eşiğin altında.",
            "ret": True, "hata": None, "uyari": None,
        }
        with mock.patch.object(ta, "anlamsal_ara", lambda soru, k=5: sem), \
                mock.patch.object(ta, "kelime_ara", lambda soru, k=5: lex):
            with mock.patch.dict(os.environ, {"KOVAN_SPACE": str(self.petek_acik),
                                              "KOVAN_LLM_API_KEY": "test-key", "KOVAN_LLM_MODEL": "test-model"}):
                with mock.patch.object(ha, "ask_hibrit", return_value=native) as m:
                    out = ta.cevapla("kararlılık nedir", k=2)
                self.assertEqual(m.call_count, 1)
                self.assertEqual(m.call_args[0][0], "kararlılık nedir")
                self.assertEqual(Path(m.call_args[1]["root"]).resolve(), self.petek_acik.resolve())
                self.assertIn("[MOTOR: KOVAN-native]", out)
                self.assertIn("Kararlılık [K1] ve [K2] ile açıklanır.", out)
                self.assertIn("[Kaynaklar]", out)
                self.assertIn("- acik-kitap s.1-1 (rr=0.91)", out)
                self.assertIn("UYARI: geçersiz atıf: K9", out)
                self.assertIn("UYARI: lexical indeks kaynak imzası güncel değil", out)
                self.assertIn("[S1] acik-kitap", out)  # yerel sonuçlar da üstte

                with mock.patch.object(ha, "ask_hibrit", return_value=hata):
                    out = ta.cevapla("kararlılık nedir", k=2)
                self.assertIn("LLM hatası: zaman aşımı — yalnız yerel arama sonuçları yukarıda", out)
                self.assertIn("[S1] acik-kitap", out)

                with mock.patch.object(ha, "ask_hibrit", return_value=ret):
                    out = ta.cevapla("kararlılık nedir", k=2)
                self.assertIn("[MOTOR: KOVAN-ret — kaynak yetersiz]", out)
                self.assertIn("Kaynaklarda yok.", out)
                self.assertIn("kaynak yetersiz", out.lower())
                self.assertIn("[S1] acik-kitap", out)

                with mock.patch.object(ha, "ask_hibrit", side_effect=RuntimeError("ağ koptu")):
                    out = ta.cevapla("kararlılık nedir", k=2)
                self.assertIn("hata: LLM cevabı alınamadı", out)
                self.assertIn("ağ koptu", out)
                self.assertIn("[S1] acik-kitap", out)

                # --llm-yok: anahtar olsa da ask_hibrit çağrılmaz
                with mock.patch.object(ha, "ask_hibrit", side_effect=AssertionError("çağrılmamalı")):
                    out = ta.cevapla("kararlılık nedir", k=2, llm=False)
                self.assertNotIn("[MOTOR:", out)
                self.assertNotIn("Atıflı cevap", out)

    # ---- başlık + --tek + REPL
    def _env_acik(self):
        return mock.patch.dict(os.environ, {"KOVAN_SPACE": str(self.petek_acik)})

    def test_baslik_metni_mod_ve_llm(self):
        with self._env_acik():
            with mock.patch.dict(os.environ, {}, clear=False):
                os.environ.pop("KOVAN_LLM_API_KEY", None)
                with mock.patch.object(ta.kp, "device", lambda: "cpu"), \
                        mock.patch.object(ta.kp, "cpu_hizli", lambda: True, create=True):
                    b = ta.baslik_metni()
                self.assertIn("Mini Test Peteği (mini-petek)", b)
                self.assertIn("Eser: 1 · Chunk: 2 · Mod: CPU hızlı mod", b)
                self.assertIn("LLM: LLM anahtarı yok — yalnız arama (atıflı cevap için ayarlar.env'e KOVAN_LLM_API_KEY yazın)", b)
                self.assertIn("Soru yazın (:yardim, :kitaplar, :q)", b)
                with mock.patch.object(ta.kp, "device", lambda: "cpu"), \
                        mock.patch.object(ta.kp, "cpu_hizli", lambda: False, create=True):
                    b2 = ta.baslik_metni()
                self.assertIn("Mod: CPU", b2)
                self.assertNotIn("hızlı", b2)
                with mock.patch.object(ta.kp, "device", lambda: "cuda"):
                    b3 = ta.baslik_metni()
                self.assertIn("Mod: GPU (CUDA)", b3)
                with mock.patch.object(ta.kp, "device", lambda: "cpu"), \
                        mock.patch.object(ta.kp, "cpu_hizli", lambda: True, create=True):
                    with mock.patch.dict(os.environ, {"KOVAN_LLM_API_KEY": "k", "KOVAN_LLM_MODEL": "test-model"}):
                        b4 = ta.baslik_metni()
                self.assertIn("LLM: harici LLM: test-model", b4)
        self.assertEqual(ta.sayi_bicim(19206), "19.206")
        self.assertEqual(ta.sayi_bicim(2), "2")

    def test_main_tek_modu(self):
        out = io.StringIO()
        with self._env_acik(), \
                mock.patch.dict(os.environ, {}, clear=False), \
                mock.patch.object(ta.kp, "device", lambda: "cpu"), \
                mock.patch.object(ta.kp, "cpu_hizli", lambda: True, create=True), \
                mock.patch.object(ta, "cevapla", return_value="CEVAP-GOVDE") as mc:
            os.environ.pop("KOVAN_LLM_API_KEY", None)
            rc = ta.main(["--tek", "kararlılık nedir"], girdi=io.StringIO(""), cikti=out)
        self.assertEqual(rc, 0)
        self.assertEqual(mc.call_count, 1)
        self.assertEqual(mc.call_args[0][0], "kararlılık nedir")
        self.assertEqual(mc.call_args[1]["k"], 5)
        self.assertTrue(mc.call_args[1]["llm"])
        metin = out.getvalue()
        self.assertIn("Mini Test Peteği (mini-petek)", metin)
        self.assertIn("Mod: CPU hızlı mod", metin)
        self.assertIn("Soru yazın (:yardim, :kitaplar, :q)", metin)
        self.assertIn("CEVAP-GOVDE", metin)

        out2 = io.StringIO()
        with self._env_acik(), \
                mock.patch.object(ta, "cevapla", return_value="X") as mc2:
            rc = ta.main(["--tek", "soru", "--k", "2", "--llm-yok"], girdi=io.StringIO(""), cikti=out2)
        self.assertEqual(rc, 0)
        self.assertEqual(mc2.call_args[1]["k"], 2)
        self.assertFalse(mc2.call_args[1]["llm"])

    def test_repl_yardim_kitaplar_cikis(self):
        out = io.StringIO()
        girdi = io.StringIO(":yardim\n:kitaplar\n:foo\nmerhaba dünya\n:q\nikinci soru\n")
        with self._env_acik(), \
                mock.patch.dict(os.environ, {}, clear=False), \
                mock.patch.object(ta.kp, "device", lambda: "cpu"), \
                mock.patch.object(ta.kp, "cpu_hizli", lambda: True, create=True), \
                mock.patch.object(ta, "cevapla", return_value="SONUC") as mc:
            os.environ.pop("KOVAN_LLM_API_KEY", None)
            rc = ta.main([], girdi=girdi, cikti=out)
        self.assertEqual(rc, 0)
        metin = out.getvalue()
        self.assertIn("Komutlar:", metin)
        self.assertIn(":kitaplar", metin)
        self.assertIn("Eserler (1):", metin)
        self.assertIn("acik-kitap — Açık Kitap [acik]", metin)
        self.assertNotIn("kisisel-kitap —", metin)
        self.assertIn("bilinmeyen komut: :foo", metin)
        self.assertIn("SONUC", metin)
        self.assertEqual(mc.call_count, 1, ":q sonrası döngü durmalı")
        self.assertEqual(mc.call_args[0][0], "merhaba dünya")
        self.assertIn("Soru> ", metin)

    def test_repl_eof_ve_cikis_kelimeleri(self):
        for icerik in ("", "q\n", "çık\n", ":q\n"):
            out = io.StringIO()
            with self._env_acik(), \
                    mock.patch.object(ta, "cevapla", side_effect=AssertionError("çağrılmamalı")):
                rc = ta.main([], girdi=io.StringIO(icerik), cikti=out)
            self.assertEqual(rc, 0)
            self.assertIn("KOVAN taşınabilir arama", out.getvalue())

    def test_repl_hata_sonra_devam(self):
        out = io.StringIO()
        def sahte_cevapla(soru, k=5, llm=True):
            if soru == "patlat":
                raise ValueError("deneme hatası")
            return "TAMAM " + soru
        with self._env_acik(), \
                mock.patch.object(ta, "cevapla", sahte_cevapla):
            rc = ta.main([], girdi=io.StringIO("patlat\nsonraki soru\nq\n"), cikti=out)
        self.assertEqual(rc, 0)
        metin = out.getvalue()
        self.assertIn("hata: ValueError: deneme hatası", metin)
        self.assertIn("TAMAM sonraki soru", metin)

    def test_kitaplar_metni_yerel_kapsam(self):
        with mock.patch.dict(os.environ, {"KOVAN_SPACE": str(self.petek_yerel)}):
            k = ta.kitaplar_metni()
        self.assertIn("Eserler (3):", k)
        self.assertIn("acik-kitap — Açık Kitap [acik]", k)
        self.assertIn("kisisel-kitap — Kişisel Kitap [kisisel]", k)
        self.assertIn("mevcut-kitap — Mevcut Kitap [mevcut]", k)
        self.assertIn(":yardim", ta.yardim_metni())
        self.assertIn("KOVAN_LLM_API_KEY", ta.yardim_metni())

    # ---- zayıf sonuç uyarısı (eşik: esik_kalibrasyon.json -> onerilen_esik)
    def test_zayif_esik_json_ve_varsayilan(self):
        self.assertAlmostEqual(ta.ZAYIF_ESIK_VARSAYILAN, 0.33)
        with self._env_acik():
            self.assertAlmostEqual(ta.zayif_esik(), 0.33)
        kopya = self.tmp / "petek_esik_test"
        if kopya.exists():
            shutil.rmtree(kopya)
        shutil.copytree(self.petek_acik / "outputs", kopya / "outputs")
        esik_p = kopya / "outputs" / "logs" / "esik_kalibrasyon.json"
        self.assertIsInstance(ta.zayif_esik(kopya), float)
        self.assertNotAlmostEqual(ta.zayif_esik(kopya), 0.77)
        esik_p.write_text(json.dumps({"baslik": "x", "onerilen_esik": 0.77}), encoding="utf-8")
        self.assertAlmostEqual(ta.zayif_esik(kopya), 0.77)
        with mock.patch.dict(os.environ, {"KOVAN_SPACE": str(kopya)}):
            self.assertAlmostEqual(ta.zayif_esik(), 0.77)
        esik_p.write_text("{bozuk json", encoding="utf-8")
        with mock.patch.dict(os.environ, {"KOVAN_SPACE": str(kopya)}):
            self.assertAlmostEqual(ta.zayif_esik(), ta.ZAYIF_ESIK_VARSAYILAN)
        esik_p.write_text(json.dumps({"onerilen_esik": "abc"}), encoding="utf-8")
        self.assertAlmostEqual(ta.zayif_esik(kopya), ta.ZAYIF_ESIK_VARSAYILAN)

    def test_zayif_sonuc_uyarisi_ve_zayif_etiketi(self):
        zayif_sem = [({"book": "acik-kitap", "p0": 1, "p1": 1, "text": "uçak kararlılığı"}, 0.01),
                     ({"book": "acik-kitap", "p0": 2, "p1": 2, "text": "ilgisiz"}, 0.00)]
        lex = [(4.2, {"book": "acik-kitap", "p0": 3, "p1": 3, "text": "otorotasyon"})]
        with self._env_acik(), \
                mock.patch.dict(os.environ, {}, clear=False), \
                mock.patch.object(ta, "anlamsal_ara", lambda soru, k=5: zayif_sem), \
                mock.patch.object(ta, "kelime_ara", lambda soru, k=5: lex):
            os.environ.pop("KOVAN_LLM_API_KEY", None)
            out = ta.cevapla("uçak kararlılığı nedir?", k=2)
        self.assertIn("UYARI: anlamsal sonuçlar zayıf (en iyi skor 0.01 < eşik 0.33)", out)
        self.assertIn("bu sonuçlar ilgisiz olabilir", out)
        self.assertIn("İngilizce anahtar kelimelerle kelime aramasını deneyin", out)
        self.assertIn("ayarlar.env", out)
        self.assertIn("skor 0.01 (zayıf)", out)
        self.assertIn("skor 0.00 (zayıf)", out)
        self.assertIn("[L1] acik-kitap", out)  # kelime aramasi yine listelenir

        # güçlü skorlar: UYARI yok, (zayıf) etiketi yok
        guclu_sem = [({"book": "acik-kitap", "p0": 1, "p1": 1, "text": "stability"}, 0.90),
                     ({"book": "acik-kitap", "p0": 2, "p1": 2, "text": "control"}, 0.45)]
        with self._env_acik(), \
                mock.patch.dict(os.environ, {}, clear=False), \
                mock.patch.object(ta, "anlamsal_ara", lambda soru, k=5: guclu_sem), \
                mock.patch.object(ta, "kelime_ara", lambda soru, k=5: []):
            os.environ.pop("KOVAN_LLM_API_KEY", None)
            out2 = ta.cevapla("kararlılık nedir", k=2)
        self.assertNotIn("UYARI", out2)
        self.assertNotIn("(zayıf)", out2)
        self.assertIn("skor 0.90", out2)
        self.assertIn("skor 0.45", out2)

        # eşik JSON'dan 0.77 okununca 0.50 zayıf, 0.90 değil; 0.77 üstü skor uyarı üretmez
        kopya = self.tmp / "petek_esik_test2"
        if kopya.exists():
            shutil.rmtree(kopya)
        shutil.copytree(self.petek_acik / "outputs", kopya / "outputs")
        (kopya / "outputs" / "logs" / "esik_kalibrasyon.json").write_text(
            json.dumps({"onerilen_esik": 0.77}), encoding="utf-8")
        with mock.patch.dict(os.environ, {"KOVAN_SPACE": str(kopya)}), \
                mock.patch.object(ta, "anlamsal_ara", lambda soru, k=5: guclu_sem), \
                mock.patch.object(ta, "kelime_ara", lambda soru, k=5: []):
            out3 = ta.yerel_arama_metni("kararlılık", k=2)
        # en iyi 0.90 >= 0.77 → uyarı yok, ama 0.45 satırı zayıf
        self.assertNotIn("UYARI", out3)
        self.assertIn("skor 0.45 (zayıf)", out3)
        self.assertNotIn("skor 0.90 (zayıf)", out3)
        with mock.patch.dict(os.environ, {"KOVAN_SPACE": str(kopya)}), \
                mock.patch.object(ta, "anlamsal_ara",
                                  lambda soru, k=5: [({"book": "acik-kitap", "p0": 1, "p1": 1, "text": "x"}, 0.50)]), \
                mock.patch.object(ta, "kelime_ara", lambda soru, k=5: []):
            out4 = ta.yerel_arama_metni("kararlılık", k=2)
        self.assertIn("UYARI: anlamsal sonuçlar zayıf (en iyi skor 0.50 < eşik 0.77)", out4)
        self.assertIn("skor 0.50 (zayıf)", out4)

        # boş sonuç (istisna yok): eşik bilgili uyarı var, 'sonuç bulunamadı' önerisi korunur
        with self._env_acik(), \
                mock.patch.object(ta, "anlamsal_ara", lambda soru, k=5: []), \
                mock.patch.object(ta, "kelime_ara", lambda soru, k=5: []):
            out5 = ta.yerel_arama_metni("hiçbir şey", k=3)
        self.assertEqual(out5.count("sonuç bulunamadı"), 2)
        self.assertIn("UYARI: anlamsal sonuç yok (eşik 0.33)", out5)

    def test_main_tek_ve_repl_zayif_uyari(self):
        zayif = [({"book": "acik-kitap", "p0": 1, "p1": 1, "text": "ilgisiz sayfa"}, 0.0)]
        lex = [(3.0, {"book": "acik-kitap", "p0": 2, "p1": 2, "text": "otorotasyon"})]
        for argv, girdi in ((["--tek", "uçak kararlılığı nedir?", "--llm-yok"], io.StringIO("")),
                            ([], io.StringIO("uçak kararlılığı nedir?\n:q\n"))):
            out = io.StringIO()
            with self._env_acik(), \
                    mock.patch.dict(os.environ, {}, clear=False), \
                    mock.patch.object(ta.kp, "device", lambda: "cpu"), \
                    mock.patch.object(ta.kp, "cpu_hizli", lambda: True, create=True), \
                    mock.patch.object(ta, "anlamsal_ara", lambda soru, k=5: zayif), \
                    mock.patch.object(ta, "kelime_ara", lambda soru, k=5: lex):
                os.environ.pop("KOVAN_LLM_API_KEY", None)
                rc = ta.main(argv, girdi=girdi, cikti=out)
            metin = out.getvalue()
            self.assertEqual(rc, 0)
            self.assertIn("UYARI: anlamsal sonuçlar zayıf (en iyi skor 0.00 < eşik 0.33)", metin)
            self.assertIn("(zayıf)", metin)
            self.assertIn("[L1] acik-kitap", metin)

    def test_cevapla_llm_zayif_semantikte_de_calisir(self):
        zayif = [({"book": "acik-kitap", "p0": 1, "p1": 1, "text": "ilgisiz"}, 0.0)]
        native = {
            "motor": "KOVAN-native", "etiket": "[MOTOR: KOVAN-native]",
            "text": "Kararlılık [K1] ile açıklanır.", "sources": ["acik-kitap s.1-1 (rr=0.00)"],
            "sources_note": None, "ret": False, "hata": None, "uyari": None,
        }
        with self._env_acik(), \
                mock.patch.dict(os.environ, {"KOVAN_LLM_API_KEY": "k"}, clear=False), \
                mock.patch.object(ta, "anlamsal_ara", lambda soru, k=5: zayif), \
                mock.patch.object(ta, "kelime_ara", lambda soru, k=5: []):
            with mock.patch.object(ha, "ask_hibrit", return_value=native) as m:
                out = ta.cevapla("uçak kararlılığı nedir?", k=2)
        self.assertIn("UYARI: anlamsal sonuçlar zayıf", out)
        self.assertIn("[MOTOR: KOVAN-native]", out)
        self.assertIn("Kararlılık [K1] ile açıklanır.", out)
        self.assertEqual(m.call_count, 1)

    # ---- Visual C++ çalışma zamanı DLL hatası (dostça mesaj; kelime araması çalışır)
    def test_vc_runtime_hata_mesaji_ve_kelime_aramasi(self):
        with self._env_acik(), \
                mock.patch.object(ak, "emb_model", side_effect=OSError("DLL load failed: msvcp140.dll")):
            with self.assertRaises(RuntimeError) as ctx:
                ta.anlamsal_ara("kararlılık nedir?", k=2)
        msg = str(ctx.exception)
        self.assertIn("PyTorch yüklenemedi", msg)
        self.assertIn("Visual C++ 2015-2022 x64 Redistributable", msg)
        self.assertIn("https://aka.ms/vs/17/release/vc_redist.x64.exe", msg)
        self.assertIn("DLL load failed", msg)

        # rerank_model aşamasında OSError olsa da aynı dostça mesaj
        class _Emb:
            def encode(self, texts, normalize_embeddings=True):
                return np.asarray([[1.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0]], dtype=np.float32)
        with self._env_acik(), \
                mock.patch.object(ak, "emb_model", lambda: _Emb()), \
                mock.patch.object(ak, "rerank_model", side_effect=OSError("DLL load failed")):
            with self.assertRaises(RuntimeError) as ctx2:
                ta.anlamsal_ara("kararlılık nedir?", k=2)
        self.assertIn("Visual C++ 2015-2022 x64 Redistributable", str(ctx2.exception))

        # main --tek: traceback yok, temiz mesaj, kelime araması sonuçları var
        out = io.StringIO()
        with self._env_acik(), \
                mock.patch.dict(os.environ, {}, clear=False), \
                mock.patch.object(ak, "emb_model", side_effect=OSError("DLL load failed: msvcp140.dll")), \
                mock.patch.object(ta.kp, "device", lambda: "cpu"), \
                mock.patch.object(ta.kp, "cpu_hizli", lambda: True, create=True):
            os.environ.pop("KOVAN_LLM_API_KEY", None)
            rc = ta.main(["--tek", "kararlılık nedir?", "--llm-yok"], girdi=io.StringIO(""), cikti=out)
        metin = out.getvalue()
        self.assertEqual(rc, 0)
        self.assertIn("PyTorch yüklenemedi — Visual C++ 2015-2022 x64 Redistributable eksik olabilir", metin)
        self.assertIn("vc_redist.x64.exe", metin)
        self.assertIn("anlamsal arama atlandı, yalnız kelime araması yapıldı", metin)
        self.assertIn("[L1] acik-kitap", metin)
        self.assertNotIn("Traceback", metin)
        self.assertNotIn("RuntimeError:", metin)

        # REPL: aynı dostça mesaj, ardından :q ile normal çıkış
        out2 = io.StringIO()
        with self._env_acik(), \
                mock.patch.dict(os.environ, {}, clear=False), \
                mock.patch.object(ak, "emb_model", side_effect=OSError("DLL load failed")), \
                mock.patch.object(ta.kp, "device", lambda: "cpu"), \
                mock.patch.object(ta.kp, "cpu_hizli", lambda: True, create=True):
            os.environ.pop("KOVAN_LLM_API_KEY", None)
            rc2 = ta.main(["--llm-yok"], girdi=io.StringIO("kararlılık nedir?\n:q\n"), cikti=out2)
        m2 = out2.getvalue()
        self.assertEqual(rc2, 0)
        self.assertIn("PyTorch yüklenemedi", m2)
        self.assertIn("[L1] acik-kitap", m2)
        self.assertNotIn("Traceback", m2)


if __name__ == "__main__":
    unittest.main(verbosity=2)

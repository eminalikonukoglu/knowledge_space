# -*- coding: utf-8 -*-
"""KOVAN - A1 kart verisi testleri (build_fact_cards + ask_kovan kart yukleme).

Torch/model/GPU GEREKTIRMEZ; sentetik graf/jsonl ve sahte embed/rerank nesneleriyle calisir.
Kosu (runtime kokunden):
  python -m unittest discover -s tests -v
"""
import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

RUNTIME = Path(__file__).resolve().parent.parent
SCRIPTS = RUNTIME / "scripts"
PY = sys.executable
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import ask_kovan as AK  # noqa: E402
import build_fact_cards as BFC  # noqa: E402

CLEAR_ENV = (
    "KOVAN_HOME", "KOVAN_SPACE", "KOVAN_SPACES_DIR", "KOVAN_SPACE_NAME",
    "KOVAN_MODELS_DIR", "KOVAN_MODEL_DIR", "KOVAN_DEVICE", "KOVAN_ENV_FILE",
    "HF_HOME", "HF_HUB_CACHE", "HF_HUB_OFFLINE", "TRANSFORMERS_OFFLINE",
)


def clean_env(**extra):
    env = dict(os.environ)
    for k in CLEAR_ENV:
        env.pop(k, None)
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONPATH"] = str(SCRIPTS) + os.pathsep + env.get("PYTHONPATH", "")
    env.update({k: str(v) for k, v in extra.items()})
    return env


# --------------------------------------------------------------------------- #
# Sentetik graf: 7 varlik kaydi → 6 tekil ad (name.lower()) = 6 kart
# --------------------------------------------------------------------------- #
ENTS = [
    {"name": "Phugoid", "type": "DINAMIK_MOD", "file": "book-a",
     "desc": "Uzun dönem boyunasal uçuş dinamiği modu; ζp ve ωp ile tanımlanır"},
    {"name": "phugoid", "type": "DONGU_YAPISI", "file": "book-b",
     "desc": "Uzun periyotlu boyuna salınım döngüsü"},
    {"name": "Kenarlı", "type": "KAVRAM", "file": "book-a", "desc": "kısa"},
    {"name": "Yalnız kısa", "type": "OLGU_KOSUL", "file": "book-a", "desc": "kısa açıklama"},
    {"name": "Açıklamasız", "type": "OLCU_BIRIM", "file": "book-c", "desc": ""},
    {"name": "Uzun açıklamalı", "type": "DINAMIK_MOD", "file": "book-b", "desc": "x" * 60},
    {"name": "Issız", "type": "?", "file": "", "desc": ""},
]
EDGES = [
    {"from": "Kenarlı", "to": "Phugoid", "type": "ETKILER", "evidence": "Some evidence text", "file": "book-a"},
    {"from": "Kenarlı", "to": "Kenarlı", "type": "OZ", "evidence": "", "file": "book-a"},
]


def write_jsonl(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8", newline="\n")


def quiet_build(**kw):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        return BFC.build_cards(**kw)


class TestBuildCards(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="kovan_cards_"))
        self.logs = self.tmp / "outputs" / "logs"
        write_jsonl(self.logs / "graph_entities_clean.jsonl", ENTS)
        write_jsonl(self.logs / "graph_edges_clean.jsonl", EDGES)
        self.cards = quiet_build(logs_dir=self.logs)
        self.by_key = {c["name"].lower(): c for c in self.cards}

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_all_entities_have_cards_no_filter(self):
        # 7 varlik kaydi → 6 tekil name.lower() anahtari; eski "deg==0 ve desc<40" suzgeci yok
        self.assertEqual(len(self.cards), 6)
        self.assertEqual(set(self.by_key), {"phugoid", "kenarlı", "yalnız kısa", "açıklamasız",
                                            "uzun açıklamalı", "issız"})

    def test_card_schema_preserved(self):
        for c in self.cards:
            self.assertEqual(list(c.keys()), ["name", "type", "text", "books", "deg", "kaynaklar",
                                              "kaynak_kitaplar", "kaynak_sayisi", "es_anlamli"])
            self.assertIsInstance(c["name"], str)
            self.assertIsInstance(c["type"], str)
            self.assertIsInstance(c["text"], str)
            self.assertIsInstance(c["books"], str)
            self.assertIsInstance(c["deg"], int)
            self.assertIsInstance(c["kaynaklar"], list)
            self.assertIsInstance(c["kaynak_kitaplar"], list)
            self.assertIsInstance(c["kaynak_sayisi"], int)
            self.assertEqual(c["kaynak_sayisi"], len(c["kaynaklar"]))
            self.assertIsInstance(c["es_anlamli"], list)
            self.assertTrue(all(isinstance(x["book"], str) and "page" in x for x in c["kaynaklar"]))
            self.assertTrue(c["name"].strip())
            self.assertTrue(c["text"].startswith(c["name"] + " (" + c["type"] + ")."))

    def test_short_desc_orphan_text(self):
        c = self.by_key["yalnız kısa"]
        self.assertEqual(c["deg"], 0)
        self.assertEqual(c["type"], "OLGU_KOSUL")
        self.assertEqual(c["books"], "book-a")
        self.assertEqual(c["text"], "Yalnız kısa (OLGU_KOSUL). kısa açıklama. Kaynak: book-a.")

    def test_no_desc_orphan_text_is_meaningful(self):
        c = self.by_key["açıklamasız"]
        self.assertEqual(c["deg"], 0)
        self.assertEqual(c["text"], "Açıklamasız (OLCU_BIRIM). Kaynak: book-c.")
        c2 = self.by_key["issız"]
        self.assertEqual(c2["text"], "Issız (?).")   # ad + tip; aciklama/kitap yok

    def test_long_desc_orphan_still_included_and_period_added(self):
        c = self.by_key["uzun açıklamalı"]
        self.assertEqual(c["deg"], 0)
        self.assertEqual(c["text"], "Uzun açıklamalı (DINAMIK_MOD). " + "x" * 60 + ". Kaynak: book-b.")

    def test_same_lowercase_variants_grouped_like_before(self):
        c = self.by_key["phugoid"]
        self.assertEqual(c["name"], "Phugoid")        # en sik / ilk gorulen varyant
        self.assertEqual(c["type"], "DINAMIK_MOD")
        self.assertIn("Uzun dönem boyunasal", c["text"])
        self.assertIn(" | Uzun periyotlu boyuna salınım döngüsü.", c["text"])   # 2 aciklama birlestirilir
        self.assertEqual(c["books"], "book-a, book-b")
        self.assertEqual(c["deg"], 1)                 # Kenarlı → Phugoid

    def test_relations_and_self_loop_degree(self):
        c = self.by_key["kenarlı"]
        self.assertEqual(c["deg"], 3)                 # Phugoid kenari 1 + self-loop iki uctan 2
        self.assertIn("Phugoid —[ETKILER]→ Some evidence text", c["text"])
        self.assertIn("Kenarlı —[OZ]", c["text"])     # kanitsiz iliski oksuz bicimde
        self.assertNotIn("—[OZ]→", c["text"])
        self.assertEqual(c["books"], "book-a")

    def test_sort_order_formula_deterministic(self):
        keys = [(-(c["deg"] * 2 + min(len(c["text"]), 400) / 50), c["name"].lower()) for c in self.cards]
        self.assertEqual(keys, sorted(keys))
        self.assertEqual(self.cards[0]["name"], "Kenarlı")   # en yuksek deg basta
        self.assertEqual(self.cards, quiet_build(logs_dir=self.logs))

    def test_desc_and_books_limits_preserved(self):
        logs2 = self.tmp / "logs2"
        ents = [
            {"name": "Çoklu", "type": "T", "file": "b1", "desc": "d1"},
            {"name": "Çoklu", "type": "T", "file": "b2", "desc": "d2"},
            {"name": "Çoklu", "type": "T", "file": "b3", "desc": "d3"},
            {"name": "Çoklu", "type": "T", "file": "b4", "desc": "d4"},
        ]
        write_jsonl(logs2 / "graph_entities_clean.jsonl", ents)
        write_jsonl(logs2 / "graph_edges_clean.jsonl", [])
        c = quiet_build(logs_dir=logs2)[0]
        self.assertEqual(c["books"], "b1, b2, b3")          # en fazla 3 kitap
        self.assertNotIn("d3", c["text"])                   # en fazla 2 aciklama
        self.assertIn("d1 | d2", c["text"])


class TestH7KartKaynaklari(unittest.TestCase):
    """H7: kartlar kaynaklar/kaynak_kitaplar/kaynak_sayisi/es_anlamli alanlarını taşır; Uçak kartı bütün kitapları gösterir."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="kovan_cards_h7_"))
        self.space = self.tmp / "space"
        self.logs = self.space / "outputs" / "logs"
        self.logs.mkdir(parents=True)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_ucak_karti_butun_kaynak_kitaplarini_gosterir(self):
        kitaplar = ["kitap-a", "kitap-b", "kitap-c", "kitap-d", "kitap-e"]
        write_jsonl(self.logs / "graph_entities_clean.jsonl", [
            {"h": "h1", "file": "kitap-a", "name": "Uçak", "type": "UCUS_ARACI", "desc": "hava aracı",
             "kaynaklar": [{"book": b, "page": None} for b in kitaplar], "kaynak_sayisi": 5,
             "kitaplar": kitaplar, "es_anlamli": ["Aircraft"]},
            {"h": "h2", "file": "kitap-a", "name": "Kanat", "type": "UCUS_ARACI", "desc": "kanat",
             "kaynaklar": [{"book": "kitap-a", "page": None}], "kaynak_sayisi": 1, "kitaplar": ["kitap-a"]},
        ])
        write_jsonl(self.logs / "graph_edges_clean.jsonl", [
            {"h": "e1", "file": "kitap-f", "from": "Kanat", "to": "Uçak", "type": "ETKILER",
             "evidence": "kanat uçağı etkiler", "kaynaklar": [{"book": "kitap-f", "page": 7}],
             "kaynak_sayisi": 1, "kitaplar": ["kitap-f"], "kanitlar": ["kanat uçağı etkiler"], "kanit_sayisi": 1},
        ])
        cards = quiet_build(logs_dir=self.logs)
        by_key = {c["name"].lower(): c for c in cards}
        u = by_key["uçak"]
        # 5 varlık kaynağı + komşu ilişkiden gelen kitap-f → 6 kaynak, 6 kitap
        self.assertEqual(u["kaynak_kitaplar"], kitaplar + ["kitap-f"])
        self.assertEqual(u["kaynak_sayisi"], 6)
        self.assertEqual([k["book"] for k in u["kaynaklar"]], kitaplar + ["kitap-f"])
        self.assertIn({"book": "kitap-f", "page": 7}, u["kaynaklar"])
        self.assertEqual(u["es_anlamli"], ["Aircraft"])
        self.assertEqual(u["books"], "kitap-a, kitap-b, kitap-c")     # eski alan: ilk 3
        self.assertIn("Kaynak: kitap-a, kitap-b, kitap-c (+3 kitap).", u["text"])
        # Kanat kartı da komşu ilişkinin kitabını kaynak listesinde taşır
        ka = by_key["kanat"]
        self.assertEqual(ka["kaynak_kitaplar"], ["kitap-a", "kitap-f"])
        self.assertEqual(ka["kaynak_sayisi"], 2)

    def test_az_kaynakta_eski_metin_bicimi_korunur(self):
        write_jsonl(self.logs / "graph_entities_clean.jsonl", [
            {"h": "h1", "file": "kitap-a", "name": "Phugoid", "type": "DINAMIK_MOD", "desc": "mod",
             "kaynaklar": [{"book": "kitap-a", "page": None}], "kaynak_sayisi": 1, "kitaplar": ["kitap-a"]},
        ])
        write_jsonl(self.logs / "graph_edges_clean.jsonl", [])
        c = quiet_build(logs_dir=self.logs)[0]
        self.assertEqual(c["text"], "Phugoid (DINAMIK_MOD). mod. Kaynak: kitap-a.")
        self.assertEqual(c["kaynak_kitaplar"], ["kitap-a"])
        self.assertEqual(c["kaynak_sayisi"], 1)
        self.assertEqual(c["es_anlamli"], [])

    def _kimlik_grafi(self):
        write_jsonl(self.logs / "graph_entities_clean.jsonl", [
            {"h": "h1", "file": "acik", "name": "Uçak", "type": "UCUS_ARACI", "desc": "açık"},
            {"h": "h2", "file": "gizli", "name": "GizliKavram", "type": "OLGU_KOSUL", "desc": "kişisel"},
            {"h": "h3", "file": "belirsiz", "name": "BelirsizKavram", "type": "OLGU_KOSUL", "desc": "?"},
        ])
        write_jsonl(self.logs / "graph_edges_clean.jsonl", [
            {"h": "e1", "file": "gizli", "from": "GizliKavram", "to": "Uçak", "type": "ETKILER", "evidence": "x"},
        ])
        (self.space / "kimlikler.json").write_text(json.dumps({"eserler": {
            "acik": {"kullanim": "acik"},
            "gizli": {"kullanim": "kisisel"},
            "belirsiz": {"kullanim": "belirsiz"},
        }}, ensure_ascii=False), encoding="utf-8")

    def test_kimlik_filtresi_varsayilan_yok_kisisel_belirsiz_kartlara_girer(self):
        """D33/S-1: lisans bilgi amaçlı — kisisel/belirsiz eserlerin kartları da üretilir."""
        self._kimlik_grafi()
        self.assertEqual(BFC.KAYNAK_DISI_KULLANIMLAR, frozenset())
        self.assertEqual(BFC.kimlik_haric_sluglar(self.space), set())
        cards = quiet_build(logs_dir=self.logs)
        by_key = {c["name"].lower(): c for c in cards}
        self.assertEqual(sorted(by_key), ["belirsizkavram", "gizlikavram", "uçak"])
        self.assertEqual(by_key["uçak"]["deg"], 1)                  # gizli kenar da kartlarda
        self.assertEqual(by_key["uçak"]["kaynak_kitaplar"], ["acik", "gizli"])
        self.assertEqual(by_key["gizlikavram"]["deg"], 1)

    def test_kovan_h18_1_eski_davranis_kimlik_haric_kartlara_girmez(self):
        """KOVAN_H18=1: eski H18 — kisisel/belirsiz eserlerin kartları üretilmez."""
        self._kimlik_grafi()
        with mock.patch.dict(os.environ, {"KOVAN_H18": "1"}):
            self.assertEqual(set(BFC.kimlik_haric_sluglar(self.space)), {"gizli", "belirsiz"})
            cards = quiet_build(logs_dir=self.logs)
            self.assertEqual([c["name"] for c in cards], ["Uçak"])
            self.assertEqual(cards[0]["deg"], 0)                   # gizli kenar kartlara girmedi
            self.assertEqual(cards[0]["kaynak_kitaplar"], ["acik"])
        # açıkça geçersiz kılınabilir (haric_sluglar=set()) — her iki modda da 3 kart
        cards2 = quiet_build(logs_dir=self.logs, haric_sluglar=set())
        self.assertEqual(len(cards2), 3)

    def test_graf_norm_ve_kart_uctan_uca_ucak(self):
        import graf_norm as GN
        (self.space / "ontology.yaml").write_text(
            "entities:\n  - name: UCUS_ARACI\n  - name: DINAMIK_MOD\nrelations:\n"
            "  - name: MODELLENER\n    from: UCUS_ARACI\n    to: DINAMIK_MOD\n", encoding="utf-8")
        raw_ents = [
            {"h": "a1", "file": "book-a", "name": "Uçak", "type": "UCUS_ARACI", "desc": "hava aracı"},
            {"h": "b1", "file": "book-b", "name": "uçak", "type": "UCUS_ARACI", "desc": "uçan araç"},
            {"h": "c1", "file": "book-c", "name": "Aircraft", "type": "UCUS_ARACI", "desc": "air vehicle"},
            {"h": "d1", "file": "book-d", "name": "Uçak", "type": "UCUS_ARACI", "desc": "uçak"},
            {"h": "e1", "file": "book-e", "name": "Kanat", "type": "UCUS_ARACI", "desc": "kanat"},
        ]
        raw_edges = [
            {"h": "e2", "file": "book-e", "from": "Aircraft", "to": "Kanat", "type": "MODELLENER",
             "evidence": "aircraft wing model"},
        ]
        write_jsonl(self.logs / "graph_entities.jsonl", raw_ents)
        write_jsonl(self.logs / "graph_edges.jsonl", raw_edges)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            GN.normalize(self.logs, self.space)
        cards = quiet_build(logs_dir=self.logs)
        by_key = {c["name"].lower(): c for c in cards}
        self.assertNotIn("aircraft", by_key)                       # eş anlamlı ayrı kart değil
        u = by_key["uçak"]
        self.assertEqual(u["es_anlamli"], ["Aircraft"])
        self.assertEqual(u["kaynak_kitaplar"], ["book-a", "book-b", "book-c", "book-d", "book-e"])
        self.assertEqual(u["kaynak_sayisi"], 5)
        self.assertEqual(u["deg"], 1)                              # Aircraft→Kanat kenarı Uçak→Kanat oldu
        self.assertIn("(+2 kitap)", u["text"])


class TestGraphSig(unittest.TestCase):
    """D34/S-6: cards.meta.json graph_sig = temiz graf satır sayıları + kısa sha1."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="kovan_cards_sig_"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.space = self.tmp / "space"
        self.logs = self.space / "outputs" / "logs"
        self.logs.mkdir(parents=True)

    def test_dosya_yoksa_none(self):
        self.assertIsNone(BFC.graf_imzasi(self.logs))
        self.assertIsNone(BFC.graf_imzasi(self.tmp / "olmayan"))

    def test_satir_sayisi_ve_sha1_graf_degisince_degisir(self):
        write_jsonl(self.logs / "graph_entities_clean.jsonl", ENTS[:2])
        sig1 = BFC.graf_imzasi(self.logs)
        self.assertEqual(sig1["entities_n"], 2)
        self.assertEqual(sig1["edges_n"], 0)
        self.assertEqual(sig1["kaynak"], ["graph_entities_clean.jsonl"])
        self.assertEqual(len(sig1["sha1"]), 12)
        self.assertEqual(sig1, BFC.graf_imzasi(self.logs))          # determinist
        # edges eklenince kaynak + edges_n değişir, sha1 değişir
        write_jsonl(self.logs / "graph_edges_clean.jsonl", EDGES[:1])
        sig2 = BFC.graf_imzasi(self.logs)
        self.assertEqual(sig2["entities_n"], 2)
        self.assertEqual(sig2["edges_n"], 1)
        self.assertEqual(sig2["kaynak"], ["graph_entities_clean.jsonl", "graph_edges_clean.jsonl"])
        self.assertNotEqual(sig1["sha1"], sig2["sha1"])
        # graf büyür (yeni varlık satırı) → entities_n + sha1 değişir
        write_jsonl(self.logs / "graph_entities_clean.jsonl", ENTS)
        sig3 = BFC.graf_imzasi(self.logs)
        self.assertEqual(sig3["entities_n"], len(ENTS))
        self.assertNotEqual(sig2["sha1"], sig3["sha1"])
        # yalnız edges dosyası varsa da imza üretilir
        (self.logs / "graph_entities_clean.jsonl").unlink()
        sig4 = BFC.graf_imzasi(self.logs)
        self.assertEqual(sig4["entities_n"], 0)
        self.assertEqual(sig4["edges_n"], 1)
        self.assertEqual(sig4["kaynak"], ["graph_edges_clean.jsonl"])

    def test_meta_yaz_ve_kontrol_cli(self):
        write_jsonl(self.logs / "graph_entities_clean.jsonl", ENTS[:2])
        write_jsonl(self.logs / "graph_edges_clean.jsonl", EDGES[:1])
        out = self.space / "index" / "fact_cards"
        sig = BFC.graf_imzasi(self.logs)
        yol = BFC.meta_yaz(out, sig, kart_sayisi=2)
        meta = json.loads(yol.read_text(encoding="utf-8"))
        self.assertEqual(meta["graph_sig"], sig)
        self.assertEqual(meta["kart_sayisi"], 2)
        self.assertIn("uretim", meta)
        self.assertFalse((out / "cards.meta.json.tmp").exists())
        # CLI --graph-sig kontrol: imza aynı → rc 0; graf büyür → rc 1
        r = subprocess.run([PY, str(SCRIPTS / "build_fact_cards.py"), "--graph-sig", "kontrol"],
                           env=clean_env(KOVAN_SPACE=self.space), cwd=str(RUNTIME),
                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("ayni", r.stdout)
        write_jsonl(self.logs / "graph_entities_clean.jsonl", ENTS)
        r2 = subprocess.run([PY, str(SCRIPTS / "build_fact_cards.py"), "--graph-sig", "kontrol"],
                            env=clean_env(KOVAN_SPACE=self.space), cwd=str(RUNTIME),
                            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
        self.assertEqual(r2.returncode, 1, r2.stdout + r2.stderr)
        self.assertIn("FARKLI", r2.stdout)
        # meta yokken de farklı sayılır
        yol.unlink()
        r3 = subprocess.run([PY, str(SCRIPTS / "build_fact_cards.py"), "--graph-sig", "kontrol"],
                            env=clean_env(KOVAN_SPACE=self.space), cwd=str(RUNTIME),
                            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
        self.assertEqual(r3.returncode, 1, r3.stdout + r3.stderr)


class TestSaveVectors(unittest.TestCase):
    def test_float16_dtype_and_roundtrip(self):
        self.assertIs(BFC.EMB_DTYPE, np.float16)
        tmp = Path(tempfile.mkdtemp(prefix="kovan_npy_"))
        try:
            rng = np.random.default_rng(0)
            E = rng.standard_normal((7, 16)).astype(np.float32)
            E /= np.linalg.norm(E, axis=1, keepdims=True)
            out = tmp / "cards.npy"
            kartlar = [{"text": f"kart {i}"} for i in range(7)]
            eski = {f"kart {i}": i for i in range(7) if i not in (2, 5)}       # 2 ve 5 yeni gömüldü
            with mock.patch.object(BFC, "KAYIT_BLOK", 3):
                nan = BFC.kartlari_kaydet(tmp, kartlar, eski, E.astype(np.float16), [2, 5], E[[2, 5]])
            self.assertEqual(nan, 0)
            self.assertEqual([json.loads(s) for s in (tmp / "cards.jsonl").read_text(encoding="utf-8").splitlines()], kartlar)
            self.assertEqual(out.read_bytes()[128:], E.astype(np.float16).tobytes())
            self.assertEqual(out.stat().st_size, 7 * 16 * 2 + 128)   # npy basligi 128 bayt
            L = np.load(out, mmap_mode="r")
            self.assertEqual(L.dtype, np.float16)
            self.assertEqual(L.shape, (7, 16))
            self.assertTrue(np.allclose(np.asarray(L, dtype=np.float32), E, atol=2e-3))
            self.assertFalse(np.isnan(np.asarray(L, dtype=np.float32)).any())
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


class TestMainLimitCli(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="kovan_bfc_cli_"))
        self.space = self.tmp / "space"
        write_jsonl(self.space / "outputs" / "logs" / "graph_entities_clean.jsonl", ENTS)
        write_jsonl(self.space / "outputs" / "logs" / "graph_edges_clean.jsonl", EDGES)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_limit_mode_writes_jsonl_only(self):
        r = subprocess.run(
            [PY, str(SCRIPTS / "build_fact_cards.py"), "--limit", "2"],
            env=clean_env(KOVAN_SPACE=self.space), cwd=str(RUNTIME), capture_output=True, text=True,
            encoding="utf-8", errors="replace", timeout=120)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("limit modu: embedding atlandi", r.stdout)
        cards = [json.loads(ln) for ln in (self.space / "index" / "fact_cards" / "cards.jsonl")
                 .read_text(encoding="utf-8").splitlines() if ln.strip()]
        self.assertEqual(len(cards), 2)
        self.assertEqual(cards[0]["name"], "Kenarlı")       # onem sirasi
        self.assertFalse((self.space / "index" / "fact_cards" / "cards.npy").exists())


class TestAskKovanCardCompat(unittest.TestCase):
    """ask_kovan._cards_data / retrieve_cards: float16 npy + esik 0.05 (model yuklemeden)."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="kovan_ak_cards_"))
        self._saved = (AK.CARDSD, AK._CARDS, AK.emb_model, AK.rerank_model)

    def tearDown(self):
        AK.CARDSD, AK._CARDS, AK.emb_model, AK.rerank_model = self._saved
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_kart_dosyasi_yenilenince_ve_uyusmayinca(self):
        """Soru sorulduktan sonra dosya kilitli kalmaz; yeni kartlar görülür; uyuşmayan çift kart vermez."""
        AK.CARDSD, AK._CARDS = self._write_cards(np.float16), None
        self._fake_models({"card zero": 0.8, "card one": 0.7, "card two": 0.6, "yeni": 0.9})
        self.assertEqual(AK.retrieve_cards("soru")[0][0]["name"], "Kart sifir")
        BFC.kartlari_kaydet(AK.CARDSD, [{"name": "Yeni kart", "books": "b", "text": "yeni"}], {}, None, [0],
                            np.array([[1.0, 0.0, 0.0, 0.0]], dtype=np.float32))
        self.assertEqual([m["name"] for m, _s in AK.retrieve_cards("soru")], ["Yeni kart"])
        np.save(AK.CARDSD / "cards.npy", np.eye(4, dtype=np.float16))
        self.assertEqual(AK.retrieve_cards("soru"), [])

    def _write_cards(self, dtype):
        fc = self.tmp / "fact_cards"
        fc.mkdir(parents=True, exist_ok=True)
        meta = [
            {"name": "Kart sifir", "type": "T", "text": "card zero", "books": "b", "deg": 3},
            {"name": "Kart bir", "type": "T", "text": "card one", "books": "b", "deg": 2},
            {"name": "Kart iki", "type": "T", "text": "card two", "books": "b", "deg": 1},
        ]
        (fc / "cards.jsonl").write_text("".join(json.dumps(m, ensure_ascii=False) + "\n" for m in meta),
                                        encoding="utf-8", newline="\n")
        # sorgu vektoru [1,0,0,0]: benzerlik sirasi kart0 > kart1 > kart2
        E = np.array([[1.0, 0.0, 0.0, 0.0],
                      [0.9, 0.1, 0.0, 0.0],
                      [0.1, 0.9, 0.0, 0.0]], dtype=np.float32)
        E /= np.linalg.norm(E, axis=1, keepdims=True)
        np.save(fc / "cards.npy", E.astype(dtype))
        return fc

    def _fake_models(self, scores_by_text):
        class FakeEmb:
            def encode(self, qs, normalize_embeddings=True):
                return np.array([[1.0, 0.0, 0.0, 0.0]], dtype=np.float32)
        class FakeRR:
            def predict(self, pairs, show_progress_bar=False):
                return np.array([scores_by_text[t] for _q, t in pairs], dtype=np.float32)
        AK.emb_model = lambda: FakeEmb()
        AK.rerank_model = lambda: FakeRR()

    def test_retrieve_cards_float16_threshold_and_order(self):
        AK.CARDSD = self._write_cards(np.float16)
        AK._CARDS = None
        self._fake_models({"card zero": 0.80, "card one": 0.03, "card two": 0.20})
        E, meta = AK._cards_data()
        self.assertEqual(E.dtype, np.float16)
        self.assertEqual(E.shape, (3, 4))
        self.assertEqual(len(meta), 3)
        got = AK.retrieve_cards("soru", top_k=3, cand=3, esik=0.05)
        # kart1 (0.03) esik alti → elenir; sira skora gore azalan
        self.assertEqual([(m["name"], round(s, 4)) for m, s in got],
                         [("Kart sifir", 0.8), ("Kart iki", 0.2)])
        self.assertTrue(all(s >= 0.05 for _m, s in got))
        # esik 0.0 → hepsi gelir (top_k=3)
        all3 = AK.retrieve_cards("soru", top_k=3, cand=3, esik=0.0)
        self.assertEqual([m["name"] for m, _s in all3], ["Kart sifir", "Kart iki", "Kart bir"])
        # top_k=1 → yalniz en iyi
        self.assertEqual([m["name"] for m, _s in AK.retrieve_cards("soru", top_k=1, cand=3)],
                         ["Kart sifir"])
        # hepsi esik alti → bos liste
        self._fake_models({"card zero": 0.04, "card one": 0.01, "card two": 0.02})
        self.assertEqual(AK.retrieve_cards("soru", top_k=3, cand=3, esik=0.05), [])

    def test_retrieve_cards_float32_still_works(self):
        AK.CARDSD = self._write_cards(np.float32)
        AK._CARDS = None
        self._fake_models({"card zero": 0.5, "card one": 0.5, "card two": 0.5})
        got = AK.retrieve_cards("soru", top_k=2, cand=3, esik=0.05)
        self.assertEqual(len(got), 2)
        self.assertEqual(AK._cards_data()[0].dtype, np.float32)

    def test_retrieve_cards_missing_files_returns_empty(self):
        AK.CARDSD = self.tmp / "yok"
        AK._CARDS = None
        self.assertEqual(AK.retrieve_cards("soru"), [])
        self.assertEqual(AK._cards_data(), (None, None))


if __name__ == "__main__":
    unittest.main()

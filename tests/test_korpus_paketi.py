# -*- coding: utf-8 -*-
"""korpus_paketi (indirilebilir ajan korpusu) testleri — sentetik mini petek, GPU/LLM yok."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

KOK = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(KOK / "scripts"))
import korpus_paketi as kk  # noqa: E402
import lexical_indeks as lx  # noqa: E402


def _yaz(p: Path, metin: str):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(metin, encoding="utf-8")


def _sentetik_petek(kok: Path) -> Path:
    """3 eserli mini petek: kitap-a / kitap-b (acik), gizli-kitap (kisisel)."""
    sp = kok / "aero-test"
    _yaz(sp / "cleaned" / "kitap-a" / "kitap-a.md",
        "# Kitap A\n\n<!-- s.1 -->\nUçak kararlılığı ve kontrol yüzeyleri. Stability and control of aircraft.\n"
        "<!-- s.2 -->\nBir sonraki sayfa: otorotasyon ve dönüş.\n")
    _yaz(sp / "cleaned" / "kitap-a" / "_meta.json", '{"kind":"book","kaynak":"pypdf"}')
    _yaz(sp / "cleaned" / "kitap-b" / "kitap-b.md",
        "# Kitap B\n\n<!-- s.1 -->\nTürbülans ve kararlılık (stability) üzerine notlar.\n")
    _yaz(sp / "cleaned" / "gizli-kitap" / "gizli-kitap.md",
        "# Gizli\n\n<!-- s.1 -->\nBu kisisel eser paylaşılabilir korpusa GİRMEMELİ.\n")
    _yaz(sp / "kimlikler.json", json.dumps({"eserler": {
        "kitap-a": {"kullanim": "acik", "durum": "dogrulandi"},
        "kitap-b": {"kullanim": "acik", "durum": "dogrulandi"},
        "gizli-kitap": {"kullanim": "kisisel", "durum": "dogrulandi"},
    }}, ensure_ascii=False))
    _yaz(sp / "config.yaml", 'slug: aero-test\ntitle: "Aero Test — Uçuş"\n')
    _yaz(sp / "manifest.json", json.dumps({
        "format_version": "kovan-space/2", "slug": "aero-test", "title": "Aero Test — Uçuş",
        "generated_at": "2026-12-25T09:00:00", "generator": "space_pack.py",
        "counts": {"books": 2, "chunks": 3, "entities": 2, "relations": 1, "cards": 2,
                   "symbols": 0, "tables": 0, "slides": 0, "repos": 0, "code_files": 0, "code_lines": 0},
        "local_counts": {"books": 3, "chunks": 4, "entities": 3, "relations": 2, "cards": 3},
        "paylasim": {"kapsam": "acik", "paylasilabilir_eser": 2, "disarida": 1,
                     "disarida_neden": {"kisisel": 1}},
        "books": [{"slug": "kitap-a", "kind": "book", "chunks": 2, "pages": 2},
                  {"slug": "kitap-b", "kind": "book", "chunks": 1, "pages": 1}],
    }, ensure_ascii=False))
    meta = [
        {"book": "kitap-a", "p0": 1, "p1": 1, "text": "Uçak kararlılığı ve kontrol yüzeyleri. Stability and control of aircraft.", "kind": "book", "loc": "s.1"},
        {"book": "kitap-a", "p0": 2, "p1": 2, "text": "Bir sonraki sayfa: otorotasyon ve dönüş.", "kind": "book", "loc": "s.2"},
        {"book": "kitap-b", "p0": 1, "p1": 1, "text": "Türbülans ve kararlılık (stability) üzerine notlar.", "kind": "book", "loc": "s.1"},
        {"book": "gizli-kitap", "p0": 1, "p1": 1, "text": "Bu kisisel eser paylaşılabilir korpusa GİRMEMELİ.", "kind": "book", "loc": "s.1"},
    ]
    _yaz(sp / "index" / "vector" / "_all.meta.jsonl", "\n".join(json.dumps(m, ensure_ascii=False) for m in meta) + "\n")
    kartlar = [
        {"name": "Kararlılık", "type": "KAVRAM", "text": "Uçağın dengeye dönme eğilimi.", "books": ["kitap-a"], "deg": 1},
        {"name": "Karışık kart", "type": "KAVRAM", "text": "İki kaynaklı kart.", "books": ["kitap-a", "gizli-kitap"], "deg": 1},
        {"name": "Gizli kart", "type": "KAVRAM", "text": "Yalnız gizli eser.", "books": ["gizli-kitap"], "deg": 1},
        # TEK KURAL (books ∪ kaynak_kitaplar): books yalnız kitap-a dese bile kaynak_kitaplar'da gizli-kitap
        # varsa kart 'acik' kapsamda DÜŞER; 'tum' kapsamda sayılır (pack == korpus).
        {"name": "KaynakKitaplar Kart", "type": "KAVRAM", "text": "books kitap-a; kaynak_kitaplar gizli-kitap.",
         "books": ["kitap-a"], "kaynak_kitaplar": ["gizli-kitap"], "deg": 1},
    ]
    _yaz(sp / "index" / "fact_cards" / "cards.jsonl", "\n".join(json.dumps(k, ensure_ascii=False) for k in kartlar) + "\n")
    _yaz(sp / "index" / "fact_cards" / "cards.pages.tsv",
        "name\ttype\tpages\nKararlılık\tKAVRAM\tkitap-a:1\nGizli kart\tKAVRAM\tgizli-kitap:1\n")
    ents = [
        {"h": "e1", "file": "kitap-a", "name": "Uçak", "type": "KAVRAM", "desc": "Hava aracı."},
        {"h": "e2", "file": "kitap-b", "name": "Türbülans", "type": "KAVRAM", "desc": "Akış düzensizliği."},
        {"h": "e3", "file": "gizli-kitap", "name": "GizliVarlık", "type": "KAVRAM", "desc": "Olmamalı."},
    ]
    edges = [
        {"h": "r1", "file": "kitap-a", "from": "Uçak", "to": "Kararlılık", "type": "İLGİLİ", "evidence": "stability"},
        {"h": "r2", "file": "gizli-kitap", "from": "GizliVarlık", "to": "Uçak", "type": "İLGİLİ", "evidence": "x"},
    ]
    _yaz(sp / "outputs" / "logs" / "graph_entities_clean.jsonl", "\n".join(json.dumps(e, ensure_ascii=False) for e in ents) + "\n")
    _yaz(sp / "outputs" / "logs" / "graph_edges_clean.jsonl", "\n".join(json.dumps(e, ensure_ascii=False) for e in edges) + "\n")
    return sp


def _fts5_var() -> bool:
    return bool(lx.fts5_destekli())


class KorpusPaketiTestleri(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.kok = Path(self._tmp.name)
        self.sp = _sentetik_petek(self.kok)
        self.hedef = self.kok / "korpus_cikti"

    def tearDown(self):
        self._tmp.cleanup()

    def test_kapsam_plani_varsayilan_tum(self):
        """D28/S-3: varsayılan kapsam tum (tüm eserler); oto/tumu da tum; acik eski davranış."""
        plan = kk.kapsam_plani(self.sp)                 # varsayılan argüman: tum
        self.assertEqual(plan["kapsam"], "tum")
        self.assertEqual(plan["kapsam_set"], {"kitap-a", "kitap-b", "gizli-kitap"})
        self.assertEqual(plan["paylasim"]["kapsam"], "tum")
        self.assertEqual(plan["paylasim"]["kapsamdaki_eser"], 3)
        self.assertEqual(plan["paylasim"]["paylasilabilir_eser"], 3)
        self.assertEqual(plan["paylasim"]["disarida"], 0)
        self.assertEqual(plan["paylasim"]["disarida_neden"], {})
        self.assertEqual(plan["uyarilar"], [])
        self.assertIn("tüm eserler", plan["kapsam_notu"])
        self.assertIn("bilgi amaçlıdır", plan["kapsam_notu"])
        # oto ve tumu: kimlikler.json olsa bile acik'e düşmez → tum
        for takma in ("oto", "tumu"):
            p2 = kk.kapsam_plani(self.sp, takma)
            self.assertEqual(p2["kapsam"], "tum")
            self.assertEqual(p2["kapsam_set"], {"kitap-a", "kitap-b", "gizli-kitap"})
            self.assertEqual(p2["uyarilar"], [])
        # acik (ESKİ davranış): yalnız kullanim == acik
        acik = kk.kapsam_plani(self.sp, "acik")
        self.assertEqual(acik["kapsam"], "acik")
        self.assertEqual(acik["kapsam_set"], {"kitap-a", "kitap-b"})
        self.assertEqual(acik["paylasim"]["kapsamdaki_eser"], 2)
        self.assertEqual(acik["paylasim"]["disarida"], 1)
        self.assertEqual(acik["paylasim"]["disarida_neden"], {"kisisel": 1})
        self.assertEqual(acik["uyarilar"], [])
        # yerel (eski): kimlikler.json'daki tüm eserler + uyarı
        yerel = kk.kapsam_plani(self.sp, "yerel")
        self.assertEqual(yerel["kapsam"], "yerel")
        self.assertEqual(yerel["kapsam_set"], {"kitap-a", "kitap-b", "gizli-kitap"})
        self.assertTrue(yerel["uyarilar"])
        # geçersiz kapsam
        with self.assertRaises(kk.KorpusHatasi):
            kk.kapsam_plani(self.sp, "hepsi")
        # acik + kimlikler.json yok → eski davranış: hata
        (self.sp / "kimlikler.json").unlink()
        with self.assertRaises(kk.KorpusHatasi):
            kk.kapsam_plani(self.sp, "acik")
        # kimlikler.json yokken oto → tum (uyarı yok; cleaned'daki tüm eserler)
        plan2 = kk.kapsam_plani(self.sp, "oto")
        self.assertEqual(plan2["kapsam"], "tum")
        self.assertIn("gizli-kitap", plan2["kapsam_set"])
        self.assertEqual(plan2["uyarilar"], [])

    def test_uretim_zip_skill_ve_kapsam_tum_varsayilan(self):
        """D28: varsayılan kapsam tum — kisisel eser dahil TÜM eserler korpusta (kimlikler.json olsa bile)."""
        if not _fts5_var():
            self.skipTest("sqlite FTS5 yok")
        rapor = kk.korpus_uret(self.sp, hedef=self.hedef, sessiz=True)     # kapsam verilmedi → tum
        self.assertTrue(rapor["tamam"])
        self.assertEqual(rapor["kapsam"], "tum")
        self.assertEqual(rapor["eser_sayisi"], 3)
        self.assertEqual(rapor["counts"]["books"], 3)
        self.assertEqual(rapor["counts"]["chunks"], 4)
        self.assertEqual(rapor["counts"]["cards"], 4)     # tüm kartlar (karışık + gizli + kaynak_kitaplar dahil)
        self.assertEqual(rapor["counts"]["entities"], 3)
        self.assertEqual(rapor["counts"]["relations"], 2)
        self.assertEqual(rapor["uyarilar"], [])
        klasor = self.hedef / "aero-test-korpus"
        zip_p = self.hedef / "aero-test-korpus.zip"
        self.assertTrue(klasor.is_dir() and zip_p.is_file())
        self.assertGreater(rapor["zip_boyut_mb"], 0)
        self.assertTrue(rapor["dogrulama"]["tamam"], rapor["dogrulama"]["sorunlar"])
        self.assertTrue(all(k["ok"] for k in rapor["dogrulama"]["kontroller"].values()))

        # zip: kökte SKILL.md + tek klasör aero-test-korpus/; gizli-kitap DAHİL
        with zipfile.ZipFile(zip_p) as zf:
            adlar = zf.namelist()
            ustler = {a.split("/", 1)[0] for a in adlar}
            self.assertEqual(ustler, {"SKILL.md", "aero-test-korpus"})
            self.assertIn("aero-test-korpus/manifest.json", adlar)
            self.assertIn("aero-test-korpus/index/lexical.sqlite", adlar)
            self.assertIn("aero-test-korpus/arac/space_explore.py", adlar)
            self.assertIn("aero-test-korpus/arac/lexical_indeks.py", adlar)
            self.assertIn("aero-test-korpus/cleaned/kitap-a/kitap-a.md", adlar)
            self.assertIn("aero-test-korpus/cleaned/gizli-kitap/gizli-kitap.md", adlar)
            self.assertTrue(any(a.startswith("aero-test-korpus/outputs/logs/graph_entities_clean.jsonl") for a in adlar))
            skill = zf.read("SKILL.md").decode("utf-8")
            self.assertEqual(skill.count("@@"), 0, "doldurulmamış yer tutucu")
            self.assertIn("Aero Test — Uçuş", skill)
            self.assertIn("kitap-a", skill)
            self.assertIn("Korpus Skill", skill)
            self.assertIn("aero-test-korpus/arac/space_explore.py", skill)
            self.assertIn("gizli-kitap", skill)
        # klasör: yapı ve lexical
        self.assertTrue((klasor / "cleaned" / "kitap-a").is_dir())
        self.assertTrue((klasor / "cleaned" / "gizli-kitap").is_dir())
        self.assertTrue(lx.db_hazir_mi(klasor))
        man = json.loads((klasor / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(man["korpus"]["format"], kk.FORMAT)
        self.assertEqual(man["korpus"]["kapsam"], "tum")
        self.assertEqual(man["paylasim"]["kapsam"], "tum")
        self.assertEqual(man["paylasim"]["kapsamdaki_eser"], 3)
        self.assertEqual(man["paylasim"]["paylasilabilir_eser"], 3)
        self.assertEqual(man["paylasim"]["disarida"], 0)
        self.assertEqual(man["paylasim"]["disarida_neden"], {})
        self.assertIn("Kapsam: tüm eserler", " ".join(man["notes"]))
        # pack ile korpus kart sayımı aynı kural: books ∪ kaynak_kitaplar kapsam içi
        self.assertEqual(man["counts"]["cards"], rapor["counts"]["cards"])
        self.assertIn("kaynak_imza", man["korpus"])
        # pycache yok
        self.assertEqual(list(klasor.rglob("__pycache__")), [])
        self.assertEqual(list(klasor.rglob("*.pyc")), [])

    def test_acik_kapsam_eski_davranis_uretim(self):
        """--kapsam acik (ESKİ davranış): yalnız kullanim == acik eserler; gizli hiçbir dosyaya girmez."""
        if not _fts5_var():
            self.skipTest("sqlite FTS5 yok")
        rapor = kk.korpus_uret(self.sp, kapsam="acik", hedef=self.hedef, sessiz=True)
        self.assertTrue(rapor["tamam"])
        self.assertEqual(rapor["kapsam"], "acik")
        self.assertEqual(rapor["eser_sayisi"], 2)
        self.assertEqual(rapor["counts"]["books"], 2)
        self.assertEqual(rapor["counts"]["chunks"], 3)
        self.assertEqual(rapor["counts"]["cards"], 1)     # yalnız kitap-a kartı (karışık + gizli + kaynak_kitaplar düştü)
        self.assertEqual(rapor["counts"]["entities"], 2)
        self.assertEqual(rapor["counts"]["relations"], 1)
        klasor = self.hedef / "aero-test-korpus"
        zip_p = self.hedef / "aero-test-korpus.zip"
        self.assertTrue(klasor.is_dir() and zip_p.is_file())
        self.assertTrue(rapor["dogrulama"]["tamam"], rapor["dogrulama"]["sorunlar"])
        with zipfile.ZipFile(zip_p) as zf:
            adlar = zf.namelist()
            self.assertFalse(any("gizli" in a.lower() for a in adlar), "kapsam dışı eser zip adlarında")
            # kapsam dışı slug hiçbir metin dosyasında geçmez
            for a in adlar:
                if a.endswith((".md", ".json", ".jsonl", ".tsv", ".py", ".yaml", ".txt")):
                    metin = zf.read(a).decode("utf-8", errors="replace")
                    self.assertNotIn("gizli-kitap", metin, a)
                    self.assertNotIn("GizliVarlık", metin, a)
                    self.assertNotIn("Gizli kart", metin, a)
        self.assertTrue((klasor / "cleaned" / "kitap-a").is_dir())
        self.assertFalse((klasor / "cleaned" / "gizli-kitap").exists())
        man = json.loads((klasor / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(man["korpus"]["format"], kk.FORMAT)
        self.assertEqual(man["korpus"]["kapsam"], "acik")
        self.assertEqual(man["paylasim"]["kapsam"], "acik")
        self.assertEqual(man["paylasim"]["kapsamdaki_eser"], 2)
        self.assertEqual(man["paylasim"]["disarida"], 1)
        self.assertEqual(man["paylasim"]["disarida_neden"], {"kisisel": 1})
        self.assertIn("kaynak_imza", man["korpus"])
        self.assertEqual(list(klasor.rglob("__pycache__")), [])
        self.assertEqual(list(klasor.rglob("*.pyc")), [])

    def test_cikarilan_korpus_araci_calisir(self):
        """Zip'i başka bir klasöre (boşluklu/Türkçe adlı) çıkar → space_explore search/read/overview çalışır."""
        if not _fts5_var():
            self.skipTest("sqlite FTS5 yok")
        rapor = kk.korpus_uret(self.sp, hedef=self.hedef, sessiz=True)
        self.assertTrue(rapor["tamam"])
        cikar = self.kok / "çıkar boşluk"
        with zipfile.ZipFile(self.hedef / "aero-test-korpus.zip") as zf:
            zf.extractall(cikar)
        kfolder = cikar / "aero-test-korpus"
        arac = kfolder / "arac" / "space_explore.py"
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="utf-8")
        r = subprocess.run([sys.executable, str(arac), str(kfolder), "overview"], capture_output=True,
                           text=True, encoding="utf-8", errors="replace", env=env, timeout=120)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("aero-test", r.stdout)
        r = subprocess.run([sys.executable, str(arac), str(kfolder), "search", "kararlılık stability", "--k", "3"],
                           capture_output=True, text=True, encoding="utf-8", errors="replace", env=env, timeout=120)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("kitap-a", r.stdout)
        self.assertNotIn("gizli", r.stdout.lower())
        r = subprocess.run([sys.executable, str(arac), str(kfolder), "read", "kitap-a", "1"],
                           capture_output=True, text=True, encoding="utf-8", errors="replace", env=env, timeout=120)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("kararlılığı", r.stdout)

    def test_durum_ve_bayatlik(self):
        if not _fts5_var():
            self.skipTest("sqlite FTS5 yok")
        d0 = kk.korpus_durum(self.sp)
        self.assertEqual(d0["durum"], "yok")
        self.assertFalse(d0["zip"])
        self.assertEqual(d0["kapsam"], "tum")     # D28: varsayılan kapsam tum
        self.assertEqual(d0["eser"], 3)
        kk.korpus_uret(self.sp, sessiz=True)  # varsayılan çıktı yeri: <petek>/outputs/korpus
        self.assertTrue((self.sp / "outputs" / "korpus" / "aero-test-korpus.zip").is_file())
        d1 = kk.korpus_durum(self.sp)
        self.assertEqual(d1["durum"], "hazir", d1.get("hata"))
        self.assertTrue(d1["zip"] and d1["guncel"])
        self.assertEqual(d1["eser"], 3)
        self.assertEqual(d1["chunk"], 4)
        self.assertEqual(d1["kart"], 4)
        self.assertGreater(d1["zip_boyut_mb"], 0)
        # kaynak manifest değişince bayat
        m = json.loads((self.sp / "manifest.json").read_text(encoding="utf-8"))
        m["generated_at"] = "2026-12-25T10:00:00"
        _yaz(self.sp / "manifest.json", json.dumps(m, ensure_ascii=False))
        d2 = kk.korpus_durum(self.sp)
        self.assertEqual(d2["durum"], "eski")
        self.assertFalse(d2["guncel"])
        self.assertTrue(d2["zip"])  # eski zip indirilebilir kalır

    def test_sizinti_engellenir_ve_eski_korpus_korunur(self):
        if not _fts5_var():
            self.skipTest("sqlite FTS5 yok")
        ilk = kk.korpus_uret(self.sp, hedef=self.hedef, sessiz=True)
        zip_p = Path(ilk["zip"])
        ilk_bayt = zip_p.read_bytes()
        # açık eserin metnine şifre sızıntısı koy → üretim reddedilmeli
        md = self.sp / "cleaned" / "kitap-a" / "kitap-a.md"
        md.write_text(md.read_text(encoding="utf-8") + "\nşifre: test123\n", encoding="utf-8")
        with self.assertRaises(kk.KorpusHatasi) as cm:
            kk.korpus_uret(self.sp, hedef=self.hedef, sessiz=True)
        self.assertIn("doğrulama", str(cm.exception))
        # eski zip dokunulmadan kaldı; geçici klasör artığı yok
        self.assertEqual(zip_p.read_bytes(), ilk_bayt)
        self.assertEqual([p.name for p in self.hedef.iterdir() if p.name.startswith(".tmp")], [])
        self.assertEqual([p.name for p in self.hedef.iterdir() if p.name.startswith(".eski")], [])

    def test_uzun_adli_korpus_yol_sinirina_sigar(self):
        """70 karakterlik eser adları: eski klasör adlarıyla yol 260'ı aşıyor, paket hiç üretilemiyordu."""
        if not _fts5_var():
            self.skipTest("sqlite FTS5 yok")
        uzun = "bir-iki-" * 8 + "uc-dort"
        sp = self.sp.rename(self.sp.with_name("k"))
        (sp / "cleaned" / "kitap-b" / "kitap-b.md").rename(sp / "cleaned" / "kitap-b" / f"{uzun}.md")
        (sp / "cleaned" / "kitap-b").rename(sp / "cleaned" / uzun)
        for p in (sp / "kimlikler.json", sp / "index" / "vector" / "_all.meta.jsonl", *sp.rglob("*cards.jsonl"), *sp.glob("outputs/logs/*.jsonl")):
            p.write_text(p.read_text(encoding="utf-8").replace("kitap-b", uzun), encoding="utf-8")
        for p in (sp / "config.yaml", sp / "manifest.json"):
            p.write_text(p.read_text(encoding="utf-8").replace("aero-test", "looped-transformers-recurrent-depth"), encoding="utf-8")
        kok = self.hedef
        pay = 259 - len(str(kok)) - len("//looped-transformers-korpus/cleaned//") - 2 * len(uzun) - 4
        if pay > 1:
            kok = kok / ("d" * (pay - 1))       # sınırın hemen altı: tek karakter uzasa sığmaz
        rapor = kk.korpus_uret(sp, hedef=kok, sessiz=True)
        self.assertEqual(Path(rapor["hedef"]).name, "looped-transformers-korpus")
        self.assertTrue((Path(rapor["hedef"]) / "cleaned" / uzun / f"{uzun}.md").is_file())
        with zipfile.ZipFile(rapor["zip"]) as zf:
            self.assertIn(f"looped-transformers-korpus/cleaned/{uzun}/{uzun}.md", zf.namelist())
            self.assertIn("looped-transformers-korpus/arac/space_explore.py", zf.read("SKILL.md").decode("utf-8"))
        self.assertEqual([p.name for p in kok.iterdir() if p.name.startswith(".")], [])
        if os.name == "nt":
            with self.assertRaisesRegex(kk.KorpusHatasi, "çok uzun"):
                kk.korpus_uret(sp, hedef=kok.with_name(kok.name + "d" * 40), sessiz=True)

    def test_yasak_ad_taramasi(self):
        adlar = {"gizli-kitap", "v1.2 notlari"} | {f"baska-{i}" for i in range(5000)}
        for metin, bulunan in (("x gizli-kitap, y", "gizli-kitap"), ("cok-gizli-kitap gizli-kitap-2 gizli", None),
                               ('{"b": "v1.2 notlari"}', "v1.2 notlari"), ("baska-4999", "baska-4999"), ("", None)):
            self.assertEqual(kk._yasak_ad(metin, adlar), bulunan, metin)

    def test_klasor_adi(self):
        for slug, ad in (("aero-control", "aero-control"), ("gizli-latent-iletisim", "gizli-latent-iletisim"),
                         ("looped-transformers-recurrent-depth", "looped-transformers"), ("a" * 40, "a" * 24)):
            self.assertEqual(kk.klasor_adi(slug), ad + "-korpus")

    def test_eksik_eser_varsayilan_hata_eksikleri_atla_ile_uretilir(self):
        # Collecting ile yeni eklenmiş ama henüz öğütülmemiş (cleaned'i olmayan) eser senaryosu
        if not _fts5_var():
            self.skipTest("sqlite FTS5 yok")
        k = json.loads((self.sp / "kimlikler.json").read_text(encoding="utf-8"))
        k["eserler"]["henuz-islenmemis"] = {"kullanim": "acik", "durum": "dogrulandi"}
        (self.sp / "kimlikler.json").write_text(json.dumps(k, ensure_ascii=False), encoding="utf-8")
        # varsayılan (tum): kapsam = cleaned ∪ kimlikler → eksik eser var → hata
        with self.assertRaises(kk.KorpusHatasi) as cm:
            kk.korpus_uret(self.sp, hedef=self.hedef, sessiz=True)
        self.assertIn("kaynak petek eksik", str(cm.exception))
        self.assertIn("henuz-islenmemis", str(cm.exception))
        rapor = kk.korpus_uret(self.sp, hedef=self.hedef, sessiz=True, eksikleri_atla=True)
        self.assertTrue(rapor["tamam"])
        self.assertEqual(rapor["kapsam"], "tum")
        self.assertEqual(rapor["eser_sayisi"], 3)                     # işlenmiş tüm eserler (gizli dahil)
        self.assertEqual(sorted(rapor["eserler"]), ["gizli-kitap", "kitap-a", "kitap-b"])
        self.assertTrue(any("henüz işlenmedi" in u for u in rapor["uyarilar"]))
        self.assertFalse(any("henuz-islenmemis" in u for u in rapor["uyarilar"]))   # ad manifest'e sızmasın
        self.assertFalse((self.hedef / "aero-test-korpus" / "cleaned" / "henuz-islenmemis").exists())
        readme = (self.hedef / "aero-test-korpus" / "README.md").read_text(encoding="utf-8")
        self.assertIn("henüz işlenmedi", readme)
        # --kapsam acik (ESKİ): yalnız işlenmiş açık eserler → 2
        hedef2 = self.kok / "korpus_acik"
        rapor2 = kk.korpus_uret(self.sp, kapsam="acik", hedef=hedef2, sessiz=True, eksikleri_atla=True)
        self.assertTrue(rapor2["tamam"])
        self.assertEqual(rapor2["kapsam"], "acik")
        self.assertEqual(rapor2["eser_sayisi"], 2)
        self.assertEqual(sorted(rapor2["eserler"]), ["kitap-a", "kitap-b"])
        self.assertTrue(any("henüz işlenmedi" in u for u in rapor2["uyarilar"]))
        self.assertIn("açık lisanslı eserler", (hedef2 / "aero-test-korpus" / "README.md").read_text(encoding="utf-8"))

    def test_yerel_kapsam_tumunu_alir(self):
        if not _fts5_var():
            self.skipTest("sqlite FTS5 yok")
        rapor = kk.korpus_uret(self.sp, kapsam="yerel", hedef=self.hedef, sessiz=True)
        self.assertTrue(rapor["tamam"])
        self.assertEqual(rapor["kapsam"], "yerel")
        self.assertEqual(rapor["eser_sayisi"], 3)
        self.assertIn("gizli-kitap", rapor["eserler"])
        self.assertTrue(any("yerel kapsam" in u for u in rapor["uyarilar"]))
        self.assertTrue((self.hedef / "aero-test-korpus" / "cleaned" / "gizli-kitap").is_dir())

    def test_liste_ve_petek_bul(self):
        # aynı üst klasörde ikinci petek
        sp2 = self.kok / "ikinci-petek"
        (sp2 / "cleaned" / "x").mkdir(parents=True)
        _yaz(sp2 / "cleaned" / "x" / "x.md", "# X\n\n<!-- s.1 -->\nmetin\n")
        _yaz(sp2 / "manifest.json", '{"format_version":"kovan-space/2","slug":"ikinci-petek","title":"İkinci"}')
        l = kk.korpus_listesi(self.sp)
        sluglar = [k["slug"] for k in l]
        self.assertIn("aero-test", sluglar)
        self.assertIn("ikinci-petek", sluglar)
        self.assertEqual(kk.petek_bul(self.sp, "ikinci-petek"), sp2.resolve())
        self.assertEqual(kk.petek_bul(self.sp, "aero-test"), self.sp.resolve())
        self.assertIsNone(kk.petek_bul(self.sp, "olmayan"))
        self.assertEqual(kk.petek_bul(self.sp, ""), self.sp.resolve())

    def test_sizinti_tarayici_yerel_izleri_yakalar(self):
        d = self.kok / "sizinti"
        _yaz(d / "a.md", "D:\\kovan\\spaces\\aero-control yolu")
        _yaz(d / "b.json", '{"password": "supersecret123"}')
        sorunlar = kk._sizinti_tara(d, "SKILL: test123 ve C:\\Users\\x")
        self.assertTrue(any("a.md" in s for s in sorunlar))
        self.assertTrue(any("b.json" in s for s in sorunlar))
        self.assertTrue(any(s.startswith("SKILL.md") for s in sorunlar))
        # temiz metin → sorun yok
        temiz = self.kok / "temiz"
        _yaz(temiz / "a.md", "Uçak kararlılığı. Stability and control.")
        self.assertEqual(kk._sizinti_tara(temiz, "temiz skill"), [])

    def test_baska_kullanici_yolu_belge_icerigi_olarak_muaf(self):
        # Başka bir kullanıcının yolu (yayınlanmış makalenin kod çıktısı) sızıntı sayılmaz;
        # BU makinenin kullanıcı klasörü ise yakalanır.
        d = self.kok / "baska"
        _yaz(d / "a.md", "Output directory: C:\\Users\\2060x\\Desktop\\runs\\lnio_v6_stochastic")
        self.assertEqual(kk._sizinti_tara(d), [])
        if not kk._EV_KULLANICI:
            self.skipTest("home adı boş")
        _yaz(d / "b.md", "C:\\Users\\" + kk._EV_KULLANICI + "\\Desktop\\not.txt")
        sorunlar = kk._sizinti_tara(d)
        self.assertTrue(any("b.md" in s for s in sorunlar))
        self.assertFalse(any(s.startswith("a.md") for s in sorunlar))


    def test_eser_metnindeki_ornek_parola_paketi_durdurmaz(self):
        d = self.kok / "ornek"
        _yaz(d / "cleaned" / "m" / "m.md", '{"account_name": "spotify", "password": "CgR}U-F"}')
        _yaz(d / "index" / "vector" / "_all.meta.jsonl", "login(password='ornek-deger')")
        belge = []
        self.assertEqual(kk._sizinti_tara(d, icerik=belge), [])
        self.assertEqual(len(belge), 2)
        # ayar / üst veri dosyaları ve SKILL.md için kural aynen sürer
        for ad in ("manifest.json", "index/space_map.json", "cleaned/m/_meta.json", "not.md"):
            _yaz(d / ad, '{"password": "supersecret123"}')
            self.assertEqual([s.split(":")[0] for s in kk._sizinti_tara(d)], [ad])
            (d / ad).unlink()
        self.assertTrue(kk._sizinti_tara(d, 'password: "supersecret123"'))
        # bu PC'nin gerçek parolası eser metninde de yakalanır
        with mock.patch.object(kk.tp, "_yerel_sirlar", return_value=[("service.json", "CgR}U-F")]):
            self.assertEqual(kk._sizinti_tara(d), ["cleaned/m/m.md: yerel-sir:service.json"])


if __name__ == "__main__":
    unittest.main()

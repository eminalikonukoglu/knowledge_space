# -*- coding: utf-8 -*-
"""KOVAN — graf_norm (H7 kaynak birleştirme + eş anlam, H16 karantina + ontoloji, H18 kimlik filtresi) testleri.

Torch/model/GPU/ağ GEREKTİRMEZ; tüm koşular geçici sentetik peteklerde yapılır.
Koşu (worktree kökünden):
  python -m unittest discover -s tests -p "test_graf_norm.py" -v
"""
import contextlib
import io
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

RUNTIME = Path(__file__).resolve().parent.parent
SCRIPTS = RUNTIME / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import graf_norm as GN  # noqa: E402

ONTOLOGY = """entities:
  - name: UCUS_ARACI
  - name: DINAMIK_MOD
  - name: KONTROL_YONTEMI
  - name: OLCU_BIRIM
  - name: DONGU_YAPISI
  - name: OLGU_KOSUL
  - name: KAYNAK_KISI
relations:
  - name: MODELLENER
    from: UCUS_ARACI
    to: DINAMIK_MOD
  - name: DENETLENIR
    from: KONTROL_YONTEMI
    to: DINAMIK_MOD
  - name: DUYAR
    from: OLCU_BIRIM
    to: DONGU_YAPISI
  - name: ETKILER
    from: DONGU_YAPISI
    to: OLCU_BIRIM
  - name: KOSULLAR
    from: OLGU_KOSUL
    to: KONTROL_YONTEMI
  - name: BELGELER
    from: KAYNAK_KISI
    to: OLGU_KOSUL
"""


def jl(rows):
    return "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows)


def oku(p: Path):
    if not p.is_file():
        return []
    return [json.loads(ln) for ln in p.read_text(encoding="utf-8").splitlines() if ln.strip()]


class GrafTestBase(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="kovan_grafnorm_"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.space = self.tmp / "petek"
        self.logs = self.space / "outputs" / "logs"
        self.logs.mkdir(parents=True)
        (self.space / "ontology.yaml").write_text(ONTOLOGY, encoding="utf-8")

    def yaz(self, ents=None, edges=None, ents_ham=None, edges_ham=None):
        if ents is not None:
            (self.logs / "graph_entities.jsonl").write_text(jl(ents), encoding="utf-8", newline="\n")
        if edges is not None:
            (self.logs / "graph_edges.jsonl").write_text(jl(edges), encoding="utf-8", newline="\n")
        if ents_ham is not None:
            (self.logs / "graph_entities.jsonl").write_text(ents_ham, encoding="utf-8", newline="\n")
        if edges_ham is not None:
            (self.logs / "graph_edges.jsonl").write_text(edges_ham, encoding="utf-8", newline="\n")

    def calistir(self, **kw):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rapor = GN.normalize(self.logs, self.space, **kw)
        return rapor, buf.getvalue()

    def temiz_ents(self):
        return oku(self.logs / "graph_entities_clean.jsonl")

    def temiz_edges(self):
        return oku(self.logs / "graph_edges_clean.jsonl")


class TestH7KaynakBirlestirme(GrafTestBase):
    """H7: tekrarlı varlık/ilişki kayıtları kaynaklarını birleştirir; kitaplar arası bağ korunur."""

    def test_iki_kitapta_gecen_varlik_tek_kayit_iki_kaynak(self):
        ents = [
            {"h": "a1", "file": "kitap-a", "name": "Uçak", "type": "UCUS_ARACI", "desc": "hava aracı"},
            {"h": "a2", "file": "kitap-a", "name": "Uçak", "type": "UCUS_ARACI", "desc": "hava aracı"},
            {"h": "b1", "file": "kitap-b", "name": "uçak", "type": "UCUS_ARACI", "desc": "uçan araç"},
            {"h": "c1", "file": "kitap-c", "name": "Uçak", "type": "KONTROL_YONTEMI", "desc": "farklı tip ayrı kalır"},
        ]
        self.yaz(ents=ents, edges=[])
        rapor, _out = self.calistir()
        temiz = self.temiz_ents()
        ucak = [e for e in temiz if e["name"].lower() == "uçak" and e["type"] == "UCUS_ARACI"]
        self.assertEqual(len(ucak), 1)
        u = ucak[0]
        self.assertEqual(u["kaynaklar"], [{"book": "kitap-a", "page": None}, {"book": "kitap-b", "page": None}])
        self.assertEqual(u["kaynak_sayisi"], 2)
        self.assertEqual(u["kitaplar"], ["kitap-a", "kitap-b"])
        self.assertEqual(u["desc"], "hava aracı")
        self.assertIn("uçan araç", u.get("ek_aciklamalar", []))
        # farklı tip ayrı varlık (2 kayıt: UCUS_ARACI + KONTROL_YONTEMI)
        self.assertEqual(len(temiz), 2)
        self.assertEqual(rapor["birlesen_varlik"], 2)
        self.assertEqual(rapor["cok_kaynakli_varlik"], 1)

    def test_sayfa_alanı_varsa_kaynakta_korunur_tekrar_eklenmez(self):
        ents = [
            {"h": "a1", "file": "kitap-a", "page": 12, "name": "Kanat", "type": "UCUS_ARACI", "desc": "x"},
            {"h": "a2", "file": "kitap-a", "page": 12, "name": "Kanat", "type": "UCUS_ARACI", "desc": "x"},
            {"h": "a3", "file": "kitap-a", "page": 40, "name": "Kanat", "type": "UCUS_ARACI", "desc": "x"},
        ]
        self.yaz(ents=ents, edges=[])
        rapor, _ = self.calistir()
        k = self.temiz_ents()[0]
        self.assertEqual(k["kaynaklar"], [{"book": "kitap-a", "page": 12}, {"book": "kitap-a", "page": 40}])
        self.assertEqual(k["kaynak_sayisi"], 2)
        self.assertEqual(k["kitaplar"], ["kitap-a"])
        self.assertEqual(rapor["birlesen_varlik"], 2)

    def test_iki_kitapta_gecen_iliski_kaynaklar_2_kanitlar_korunur(self):
        edges = [
            {"h": "e1", "file": "kitap-a", "from": "Uçak", "to": "Phugoid", "type": "MODELLENER",
             "evidence": "kisa kanit"},
            {"h": "e2", "file": "kitap-b", "from": "uçak", "to": "phugoid", "type": "MODELLENER",
             "evidence": "bu daha uzun ve daha bilgilendirici kanit metnidir"},
            {"h": "e3", "file": "kitap-b", "from": "Uçak", "to": "Phugoid", "type": "MODELLENER",
             "evidence": "kisa kanit"},
            {"h": "k1", "file": "kitap-a", "from": "Uçak", "to": "Uçak", "type": "MODELLENER", "evidence": "oz"},
        ]
        self.yaz(ents=[], edges=edges)
        rapor, _ = self.calistir()
        temiz = self.temiz_edges()
        self.assertEqual(len(temiz), 1)
        e = temiz[0]
        self.assertEqual(e["kaynaklar"], [{"book": "kitap-a", "page": None}, {"book": "kitap-b", "page": None}])
        self.assertEqual(e["kaynak_sayisi"], 2)
        self.assertEqual(e["kitaplar"], ["kitap-a", "kitap-b"])
        self.assertEqual(e["evidence"], "bu daha uzun ve daha bilgilendirici kanit metnidir")
        self.assertEqual(e["kanitlar"], ["kisa kanit", "bu daha uzun ve daha bilgilendirici kanit metnidir"])
        self.assertEqual(e["kanit_sayisi"], 2)
        self.assertEqual(rapor["temiz_iliski"], 1)
        self.assertEqual(rapor["cok_kaynakli_iliski"], 1)
        self.assertEqual(rapor["birlesen_iliski"], 2)
        self.assertEqual(rapor["atilan_iliski"], 1)   # kendine döngü

    def test_tek_kaynakli_varlik_ve_iliski_de_kaynaklar_alani_tasir(self):
        ents = [{"h": "a1", "file": "kitap-a", "name": "Phugoid", "type": "DINAMIK_MOD", "desc": "mod"}]
        edges = [{"h": "e1", "file": "kitap-a", "from": "Uçak", "to": "Phugoid", "type": "MODELLENER",
                  "evidence": "kanit"}]
        self.yaz(ents=ents, edges=edges)
        self.calistir()
        e = self.temiz_ents()[0]
        self.assertEqual(e["kaynaklar"], [{"book": "kitap-a", "page": None}])
        self.assertEqual(e["kaynak_sayisi"], 1)
        r = self.temiz_edges()[0]
        self.assertEqual(r["kaynaklar"], [{"book": "kitap-a", "page": None}])
        self.assertEqual(r["kanitlar"], ["kanit"])


class TestH7EsAnlam(GrafTestBase):
    """H7: elle onaylı TR/EN eş anlam tablosu; eş anlamlı olmayan benzer adlar birleşmez."""

    def test_es_anlam_tablosu_yuklenir_ve_benzersiz(self):
        tablo = GN.es_anlam_yukle()
        self.assertEqual(tablo[GN.fold("Mach number")], "Mach sayısı")
        self.assertEqual(tablo[GN.fold("mach sayisi")], "Mach sayısı")
        self.assertEqual(tablo[GN.fold("Angle of attack")], "Hücum açısı")
        # bir ad iki grupta olamaz
        bozuk = self.tmp / "bozuk_es.json"
        bozuk.write_text(json.dumps({"gruplar": [
            {"kanonik": "A", "es": ["X"]}, {"kanonik": "B", "es": ["x"]}]}), encoding="utf-8")
        with self.assertRaises(ValueError):
            GN.es_anlam_yukle(bozuk)

    def test_tr_en_es_anlam_tek_varlikta_birlesir_iliski_ucu_kanonik(self):
        ents = [
            {"h": "a1", "file": "kitap-tr", "name": "Mach sayısı", "type": "OLCU_BIRIM", "desc": "boyutsuz hız"},
            {"h": "b1", "file": "kitap-en", "name": "Mach number", "type": "OLCU_BIRIM", "desc": "speed ratio"},
            {"h": "b2", "file": "kitap-en", "name": "Uçak", "type": "UCUS_ARACI", "desc": "aircraft"},
        ]
        edges = [
            {"h": "e1", "file": "kitap-en", "from": "Uçak", "to": "Mach number", "type": "MODELLENER",
             "evidence": "mach number of the aircraft"},
            {"h": "e2", "file": "kitap-tr", "from": "Uçak", "to": "Mach sayısı", "type": "MODELLENER",
             "evidence": "uçağın mach sayısı"},
        ]
        self.yaz(ents=ents, edges=edges)
        rapor, _ = self.calistir()
        mach = [e for e in self.temiz_ents() if e["type"] == "OLCU_BIRIM"]
        self.assertEqual(len(mach), 1)
        m = mach[0]
        self.assertEqual(m["name"], "Mach sayısı")
        self.assertIn("Mach number", m["es_anlamli"])
        self.assertEqual(m["kitaplar"], ["kitap-tr", "kitap-en"])
        self.assertEqual(m["kaynak_sayisi"], 2)
        # ilişki: iki kayıt tek; uçlar kanonik ada çevrildi
        il = self.temiz_edges()
        self.assertEqual(len(il), 1)
        self.assertEqual((il[0]["from"], il[0]["to"], il[0]["type"]), ("Uçak", "Mach sayısı", "MODELLENER"))
        self.assertEqual(il[0]["kaynak_sayisi"], 2)
        self.assertEqual(il[0]["kanitlar"], ["mach number of the aircraft", "uçağın mach sayısı"])
        self.assertEqual(rapor["es_anlam_birlesen"], 1)   # "Mach number" → "Mach sayısı" eş anlam birleşmesi

    def test_es_anlamli_olmayan_benzer_adlar_birlesmez(self):
        ents = [
            {"h": "a1", "file": "kitap-a", "name": "Mach sayısı", "type": "OLCU_BIRIM", "desc": "x"},
            {"h": "b1", "file": "kitap-b", "name": "Mach sayacı", "type": "OLCU_BIRIM", "desc": "y"},
            {"h": "b2", "file": "kitap-b", "name": "Mach number indicator", "type": "OLCU_BIRIM", "desc": "z"},
            {"h": "b3", "file": "kitap-b", "name": "Mach", "type": "OLCU_BIRIM", "desc": "w"},
        ]
        self.yaz(ents=ents, edges=[])
        self.calistir()
        adlar = sorted(e["name"] for e in self.temiz_ents())
        self.assertEqual(adlar, ["Mach", "Mach number indicator", "Mach sayacı", "Mach sayısı"])
        self.assertTrue(all("es_anlamli" not in e for e in self.temiz_ents()))


class TestH16KarantinaVeOntoloji(GrafTestBase):
    """H16: bozuk satırlar karantinaya + chunk'lar yeniden çıkarıma; ontoloji dışı ilişkiler ayrılır."""

    def test_bozuk_satirlar_karantina_ve_state_ten_duser(self):
        iyi_e = {"h": "aaaa00000001", "file": "kitap-a", "name": "Uçak", "type": "UCUS_ARACI", "desc": "uçak"}
        iyi_e2 = {"h": "aaaa00000002", "file": "kitap-a", "name": "Kanat", "type": "UCUS_ARACI", "desc": "kanat"}
        iyi_g = {"h": "bbbb00000001", "file": "kitap-a", "from": "Uçak", "to": "Kanat", "type": "MODELLENER",
                 "evidence": "kanit"}
        # 1) varlık dosyası: geçerli 2 satır + h'si satır içinde olan bozuk satır + h'si olmayan bozuk fragman
        ents_ham = (jl([iyi_e, iyi_e2]) + '{"h": "cccc00000001", "file": "kitap-b", "name": "Bozuk", "type": "OLGU_KOSUL",\n'
                    + 'yarim kalan parca"}\n')
        # 2) ilişki dosyası: geçerli 1 satır + h'si olmayan bozuk fragman (h komşu satırdan çıkarılır)
        edges_ham = jl([iyi_g]) + 'kalan kanit parcasi"}\n'
        self.yaz(ents_ham=ents_ham, edges_ham=edges_ham)
        (self.logs / "extract_state.json").write_text(
            json.dumps({"aaaa00000001": "ok", "aaaa00000002": "ok", "bbbb00000001": "ok", "cccc00000001": "ok",
                        "baska0000001": "ok"}), encoding="utf-8")

        rapor, out = self.calistir()
        # temiz çıktı sağlam satırlardan oluşur
        self.assertEqual([e["name"] for e in self.temiz_ents()], ["Uçak", "Kanat"])
        self.assertEqual(len(self.temiz_edges()), 1)
        # karantina: 3 bozuk satır, satır no + neden + ham
        bozuk = oku(self.logs / "graph_bozuk.jsonl")
        self.assertEqual(len(bozuk), 3)
        self.assertTrue(all(b["neden"] and b["ham"] and b["satir_no"] >= 1 for b in bozuk))
        self.assertEqual([b["dosya"] for b in bozuk], ["graph_entities.jsonl"] * 2 + ["graph_edges.jsonl"])
        self.assertEqual([b["satir_no"] for b in bozuk], [3, 4, 2])
        # h: ilk bozuk satırda satırdan; h'si olmayanlar komşu geçerli satırdan (önceki varsa önceki)
        self.assertEqual((bozuk[0]["h"], bozuk[0]["h_kaynak"]), ("cccc00000001", "satir"))
        self.assertEqual((bozuk[1]["h"], bozuk[1]["h_kaynak"]), ("aaaa00000002", "onceki-satir"))
        self.assertEqual((bozuk[2]["h"], bozuk[2]["h_kaynak"]), ("bbbb00000001", "onceki-satir"))

        # state: bozuk satırların hash'leri düşer; ilgisiz hash kalır
        st = json.loads((self.logs / "extract_state.json").read_text(encoding="utf-8"))
        self.assertNotIn("cccc00000001", st)
        self.assertNotIn("bbbb00000001", st)
        self.assertNotIn("aaaa00000002", st)
        self.assertIn("aaaa00000001", st)
        self.assertIn("baska0000001", st)
        self.assertEqual(len(st), 2)
        self.assertEqual(rapor["bozuk_satir"]["toplam"], 3)
        self.assertEqual(rapor["yeniden_cikarilacak_hash"], 3)
        self.assertEqual(rapor["state_den_dusen"], 3)
        self.assertIn("graph_bozuk.jsonl", out)
        self.assertIn("yeniden cikarilacak chunk: 3", out)
        # rapor dosyası yazıldı
        rdisk = json.loads((self.logs / "graph_norm_raporu.json").read_text(encoding="utf-8"))
        self.assertEqual(rdisk["temiz_varlik"], 2)
        self.assertEqual(rdisk["bozuk_satir"]["toplam"], 3)

    def test_yeniden_cikar_yok_state_e_dokunmaz(self):
        ents_ham = '{"h": "cccc00000001", "file": "kitap-b", "name": "Bozuk", "type": "OLGU_KOSUL",\n'
        self.yaz(ents_ham=ents_ham, edges_ham="")
        (self.logs / "extract_state.json").write_text(json.dumps({"cccc00000001": "ok"}), encoding="utf-8")
        rapor, _ = self.calistir(yeniden_cikar=False)
        st = json.loads((self.logs / "extract_state.json").read_text(encoding="utf-8"))
        self.assertEqual(st, {"cccc00000001": "ok"})
        self.assertEqual(rapor["state_den_dusen"], 0)
        self.assertEqual(rapor["yeniden_cikarilacak_hash"], 1)
        self.assertEqual(len(oku(self.logs / "graph_bozuk.jsonl")), 1)
        self.assertFalse((self.logs / "graph_karantina_hashler.json").exists())

    def test_karantina_hash_tekrar_dusurulmez_ve_zorla(self):
        ents_ham = '{"h": "cccc00000001", "file": "kitap-b", "name": "Bozuk", "type": "OLGU_KOSUL",\n'
        self.yaz(ents_ham=ents_ham, edges_ham="")
        (self.logs / "extract_state.json").write_text(json.dumps({"cccc00000001": "ok"}), encoding="utf-8")
        rapor1, _ = self.calistir()
        self.assertEqual(rapor1["state_den_dusen"], 1)
        self.assertEqual(rapor1["yeniden_cikarim_istenen"], 1)
        self.assertEqual(json.loads((self.logs / "extract_state.json").read_text(encoding="utf-8")), {})
        isaret = json.loads((self.logs / "graph_karantina_hashler.json").read_text(encoding="utf-8"))
        self.assertEqual(isaret["hashler"], ["cccc00000001"])
        # chunk yeniden çıkarıldı (state'e geri geldi) → sonraki graf_norm onu TEKRAR düşürmez
        (self.logs / "extract_state.json").write_text(json.dumps({"cccc00000001": "ok"}), encoding="utf-8")
        rapor2, _ = self.calistir()
        self.assertEqual(rapor2["yeniden_cikarilacak_hash"], 1)
        self.assertEqual(rapor2["yeniden_cikarim_istenen"], 0)
        self.assertEqual(rapor2["state_den_dusen"], 0)
        self.assertEqual(json.loads((self.logs / "extract_state.json").read_text(encoding="utf-8")),
                         {"cccc00000001": "ok"})
        # zorla → işarete bakmadan yeniden düşürür
        rapor3, _ = self.calistir(zorla=True)
        self.assertEqual(rapor3["state_den_dusen"], 1)
        self.assertEqual(json.loads((self.logs / "extract_state.json").read_text(encoding="utf-8")), {})
        # CLI --yeniden-cikar-zorla bayrağı kabul edilir
        (self.logs / "extract_state.json").write_text(json.dumps({"cccc00000001": "ok"}), encoding="utf-8")
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = GN.main(["--petek", str(self.space), "--yeniden-cikar-zorla"])
        self.assertEqual(rc, 0)
        self.assertEqual(json.loads((self.logs / "extract_state.json").read_text(encoding="utf-8")), {})

    def test_ontoloji_disi_iliski_ayrilir_kanonikler_eslenir(self):
        edges = [
            {"h": "e1", "file": "kitap-a", "from": "Uçak", "to": "Phugoid", "type": "MODELLENER", "evidence": "a"},
            {"h": "e2", "file": "kitap-a", "from": "Uçak", "to": "Phugoid", "type": "MODELLENİR", "evidence": "b"},
            {"h": "e3", "file": "kitap-a", "from": "Uçak", "to": "Phugoid", "type": "MODELLEREN", "evidence": "c"},
            {"h": "e4", "file": "kitap-a", "from": "Uçak", "to": "Phugoid", "type": "UCUS_ARACI-MODELLENER->DINAMIK_MOD",
             "evidence": "d"},
            {"h": "e5", "file": "kitap-a", "from": "Uçak", "to": "Phugoid", "type": "KOSULLAR_AI", "evidence": "e"},
            {"h": "e6", "file": "kitap-a", "from": "Uçak", "to": "Phugoid", "type": "SEZER", "evidence": "f"},
            {"h": "e7", "file": "kitap-a", "from": "Uçak", "to": "Phugoid", "type": "OLGU_KOSUL", "evidence": "g"},
            {"h": "e8", "file": "kitap-a", "from": "Uçak", "to": "Phugoid", "type": "", "evidence": "h"},
            {"h": "e9", "file": "kitap-a", "from": "Uçak", "to": "Phugoid",
             "type": "DUYAR olarak DONGU_YAPISI yerine geçmez", "evidence": "i"},
            {"h": "e10", "file": "kitap-a", "from": "Uçak", "to": "Phugoid", "type": "DONGU_YAPISI_ETKILER", "evidence": "j"},
            {"h": "e11", "file": "kitap-a", "from": "Uçak", "to": "Kanat", "type": "ETKİLER", "evidence": "k"},
        ]
        self.yaz(ents=[{"h": "x", "file": "kitap-a", "name": "Uçak", "type": "UCUS_ARACI", "desc": "u"}], edges=edges)
        rapor, out = self.calistir()
        temiz = self.temiz_edges()
        # e1-e4 → tek MODELLENER (Uçak→Phugoid); e5 → KOSULLAR; e10+e11 → ETKILER (iki ayrı uç)
        self.assertEqual(sorted(e["type"] for e in temiz), ["ETKILER", "ETKILER", "KOSULLAR", "MODELLENER"])
        gecerli = {"MODELLENER", "DENETLENIR", "DUYAR", "ETKILER", "KOSULLAR", "BELGELER"}
        self.assertTrue(all(e["type"] in gecerli for e in temiz))
        mod = [e for e in temiz if e["type"] == "MODELLENER"][0]
        self.assertEqual((mod["from"], mod["to"]), ("Uçak", "Phugoid"))
        self.assertEqual(mod["kanit_sayisi"], 4)   # e1..e4 kanıtları birleşti
        self.assertEqual(mod["evidence"], "a")     # eşit uzunlukta ilk kanıt korunur
        self.assertEqual(mod["kanitlar"], ["a", "b", "c", "d"])
        ont_disi = oku(self.logs / "graph_edges_ontoloji_disi.jsonl")
        self.assertEqual(sorted(e["h"] for e in ont_disi), ["e6", "e7", "e8", "e9"])
        self.assertEqual(sorted(e["type"] for e in ont_disi), ["", "DUYAR olarak DONGU_YAPISI yerine geçmez",
                                                               "OLGU_KOSUL", "SEZER"])
        self.assertEqual(rapor["ontoloji_disi_iliski"], 4)
        self.assertEqual(rapor["temiz_iliski"], 4)
        self.assertIn("ontoloji disi iliski: 4", out)

    def test_canonical_rel_birim(self):
        G = {"MODELLENER", "DENETLENIR", "DUYAR", "ETKILER", "KOSULLAR", "BELGELER"}
        self.assertEqual(GN.canonical_rel("MODELLENER", G), "MODELLENER")
        self.assertEqual(GN.canonical_rel("MODELLENIR", G), "MODELLENER")
        self.assertEqual(GN.canonical_rel("MODELLENİR", G), "MODELLENER")
        self.assertEqual(GN.canonical_rel("MODELLener", G), "MODELLENER")
        self.assertEqual(GN.canonical_rel("MODELLEREN", G), "MODELLENER")
        self.assertEqual(GN.canonical_rel("MODELLER", G), "MODELLENER")
        self.assertEqual(GN.canonical_rel("MODELENER", G), "MODELLENER")
        self.assertEqual(GN.canonical_rel("BELGELERS", G), "BELGELER")
        self.assertEqual(GN.canonical_rel("ETKIER", G), "ETKILER")
        self.assertEqual(GN.canonical_rel("ETKİLER", G), "ETKILER")
        self.assertEqual(GN.canonical_rel("DUYYAR", G), "DUYAR")
        self.assertEqual(GN.canonical_rel("UCUS_ARACI-MODELLENER->DINAMIK_MOD", G), "MODELLENER")
        self.assertEqual(GN.canonical_rel("DONGU_YAPISI-[ETKILER]->OLCOBIRIM", G), "ETKILER")
        self.assertEqual(GN.canonical_rel("KOSULLAR_HATA", G), "KOSULLAR")
        self.assertEqual(GN.canonical_rel("KAYNAK_KISI-[BELGELER]->OLGU_KOSUL", G), "BELGELER")
        self.assertEqual(GN.canonical_rel("DONGU_YAPISI_ETKILER", G), "ETKILER")
        for ham in ("SEZER", "OLGU_KOSUL", "UCUS_ARACI", "", "   ", None,
                    "DUYAR olarak DONGU_YAPISI yerine geçmez", "TAMAMEN_UYDURMA"):
            self.assertIsNone(GN.canonical_rel(ham, G), ham)

    def test_ontology_yaml_ozel_iliskileri_okunur(self):
        (self.space / "ontology.yaml").write_text(
            "entities:\n  - name: A\nrelations:\n  - name: BESLER\n    from: A\n    to: A\n", encoding="utf-8")
        varl, il = GN.ontology_oku(self.space)
        self.assertEqual(il, {"BESLER"})
        self.assertEqual(varl, {"A"})
        edges = [
            {"h": "e1", "file": "kitap-a", "from": "A1", "to": "A2", "type": "BESLER", "evidence": "x"},
            {"h": "e2", "file": "kitap-a", "from": "A1", "to": "A2", "type": "MODELLENER", "evidence": "y"},
        ]
        self.yaz(ents=[], edges=edges)
        self.calistir()
        self.assertEqual([e["type"] for e in self.temiz_edges()], ["BESLER"])
        self.assertEqual(len(oku(self.logs / "graph_edges_ontoloji_disi.jsonl")), 1)

    def test_ham_dosya_yoksa_cli_hata_kodu(self):
        bos = self.tmp / "bos_petek"
        (bos / "outputs" / "logs").mkdir(parents=True)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = GN.main(["--petek", str(bos)])
        self.assertEqual(rc, 1)
        self.assertIn("ham graf dosyalari yok", buf.getvalue())

    def test_cli_normalize_ve_rapor(self):
        self.yaz(ents=[{"h": "a1", "file": "kitap-a", "name": "Uçak", "type": "UCUS_ARACI", "desc": "u"}],
                 edges=[{"h": "e1", "file": "kitap-a", "from": "Uçak", "to": "Kanat", "type": "MODELLENER",
                         "evidence": "k"}])
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = GN.main(["--petek", str(self.space)])
        self.assertEqual(rc, 0, buf.getvalue())
        self.assertEqual(len(self.temiz_ents()), 1)
        self.assertEqual(len(self.temiz_edges()), 1)
        self.assertEqual(oku(self.logs / "graph_bozuk.jsonl"), [])
        self.assertTrue((self.logs / "graph_norm_raporu.json").is_file())


class TestH18KimlikFiltresi(GrafTestBase):
    """D33/S-1: H18 kimlik filtresi varsayılan KAPALI (kisisel/belirsiz de temiz grafa girer).

    Eski davranış `KOVAN_H18=1` ile korunur; kimlikler.json yoksa/bozuksa kısıt yok.
    """

    def _kur(self):
        ents = [
            {"h": "a1", "file": "acik-eser", "name": "Uçak", "type": "UCUS_ARACI", "desc": "ortak"},
            {"h": "k1", "file": "kisisel-eser", "name": "GizliKavram", "type": "OLGU_KOSUL", "desc": "özel"},
            {"h": "b1", "file": "belirsiz-eser", "name": "BelirsizKavram", "type": "OLGU_KOSUL", "desc": "?"},
            {"h": "m1", "file": "mevcut-eser", "name": "MevcutKavram", "type": "OLGU_KOSUL", "desc": "var"},
        ]
        edges = [
            {"h": "a2", "file": "acik-eser", "from": "Uçak", "to": "Kontrol", "type": "MODELLENER", "evidence": "a"},
            {"h": "k2", "file": "kisisel-eser", "from": "GizliKavram", "to": "X", "type": "MODELLENER", "evidence": "k"},
            {"h": "b2", "file": "belirsiz-eser", "from": "BelirsizKavram", "to": "X", "type": "SEZER", "evidence": "b"},
            {"h": "m2", "file": "mevcut-eser", "from": "MevcutKavram", "to": "Kontrol", "type": "DENETLENIR", "evidence": "m"},
        ]
        self.yaz(ents=ents, edges=edges)

    KIMLIKLER = {
        "acik-eser": {"kullanim": "acik"},
        "kisisel-eser": {"kullanim": "kisisel"},
        "belirsiz-eser": {"kullanim": "belirsiz"},
        "mevcut-eser": {"kullanim": "mevcut"},
    }

    def test_varsayilan_kisisel_ve_belirsiz_de_temiz_grafa_girer(self):
        """D33: lisans bilgi amaçlı — kisisel/belirsiz eserler temiz graf dışı bırakılmaz."""
        self._kur()
        import graf_norm as GN
        self.assertEqual(GN.KAYNAK_DISI_KULLANIMLAR, frozenset())
        (self.space / "kimlikler.json").write_text(
            json.dumps({"eserler": self.KIMLIKLER}, ensure_ascii=False), encoding="utf-8")
        rapor, out = self.calistir()
        ent_adlar = sorted(e["name"] for e in self.temiz_ents())
        self.assertEqual(ent_adlar, ["BelirsizKavram", "GizliKavram", "MevcutKavram", "Uçak"])
        ed = self.temiz_edges()
        # 4 ilişkinin 3'ü ontology tipleri (MODELLENER, DENETLENIR; kisisel MODELLENER)
        # belirsiz-eser SEZER ontology dışı ayrı dosyaya gider
        self.assertEqual(sorted(e["file"] for e in ed), ["acik-eser", "kisisel-eser", "mevcut-eser"])
        self.assertEqual([e["file"] for e in oku(self.logs / "graph_edges_ontoloji_disi.jsonl")],
                         ["belirsiz-eser"])
        self.assertEqual(rapor["kimlik_haric"], {"slug_sayisi": 0, "varlik_atlanan": 0, "iliski_atlanan": 0})
        self.assertNotIn("kimlik:", out)

    def test_kovan_h18_1_eski_davranis_kisisel_belirsiz_grafa_girmez(self):
        """KOVAN_H18=1: eski H18 — kisisel/belirsiz temiz grafa alınmaz; diakritik duyarsız."""
        import os
        from unittest import mock
        self._kur()
        (self.space / "kimlikler.json").write_text(
            json.dumps({"eserler": self.KIMLIKLER}, ensure_ascii=False), encoding="utf-8")
        with mock.patch.dict(os.environ, {"KOVAN_H18": "1"}):
            rapor, out = self.calistir()
            ent_adlar = sorted(e["name"] for e in self.temiz_ents())
            self.assertEqual(ent_adlar, ["MevcutKavram", "Uçak"])
            ed = self.temiz_edges()
            self.assertEqual(sorted(e["file"] for e in ed), ["acik-eser", "mevcut-eser"])
            # kisisel/belirsiz ontology dışı satır da hiçbir çıktıya girmez
            self.assertEqual(oku(self.logs / "graph_edges_ontoloji_disi.jsonl"), [])
            self.assertEqual(rapor["kimlik_haric"], {"slug_sayisi": 2, "varlik_atlanan": 2, "iliski_atlanan": 2})
            self.assertIn("kimlik: 2 eser paylasim disi", out)
            # büyük/küçük harf + Türkçe diakritik duyarsız kullanım değeri
            (self.space / "kimlikler.json").write_text(json.dumps({"eserler": {
                "acik-eser": {"kullanim": "Kişisel"},
            }}, ensure_ascii=False), encoding="utf-8")
            rapor2, _ = self.calistir()
            self.assertEqual(rapor2["kimlik_haric"]["slug_sayisi"], 1)
            self.assertEqual(sorted(e["file"] for e in self.temiz_edges()), ["kisisel-eser", "mevcut-eser"])
            self.assertEqual(sorted(e["name"] for e in self.temiz_ents()),
                             ["BelirsizKavram", "GizliKavram", "MevcutKavram"])

    def test_kimlikler_yoksa_tum_eserler_girer(self):
        self._kur()
        rapor, _ = self.calistir()
        self.assertEqual(len(self.temiz_ents()), 4)
        self.assertEqual(len(self.temiz_edges()), 3)   # SEZER ontology dışı ayrıldı
        self.assertEqual(rapor["kimlik_haric"]["slug_sayisi"], 0)
        self.assertEqual(len(oku(self.logs / "graph_edges_ontoloji_disi.jsonl")), 1)

    def test_bozuk_kimlikler_uyari_yalniz_h18_1_eski_modda(self):
        import os
        from unittest import mock
        self._kur()
        (self.space / "kimlikler.json").write_text("{bozuk", encoding="utf-8")
        # varsayılan: kimlikler.json okunmaz -> uyarı yok, tüm eserler girer
        rapor, out = self.calistir()
        self.assertEqual(len(self.temiz_ents()), 4)
        self.assertNotIn("kimlikler.json okunamadi", out)
        # KOVAN_H18=1 eski mod: uyarı basılır, kısıt uygulanmaz
        with mock.patch.dict(os.environ, {"KOVAN_H18": "1"}):
            rapor2, out2 = self.calistir()
            self.assertEqual(len(self.temiz_ents()), 4)
            self.assertIn("kimlikler.json okunamadi", out2)


class TestH7KartVeGezginGosterimi(GrafTestBase):
    """H7: kart ve space_explore (card/entity) çıktısında kaynaklar alanı görünür; eski kayıtlar eski biçimde kalır."""

    def _card_calistir(self, name, space=None):
        import space_explore as SE
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = SE.cmd_card(space or self.space, name, 1200)
        self.assertEqual(rc, 0)
        return buf.getvalue()

    def _entity_calistir(self, name, space=None):
        import space_explore as SE
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = SE.cmd_entity(space or self.space, name, 1200)
        self.assertEqual(rc, 0)
        return buf.getvalue()

    def _kartlari_kur(self, raw_ents, raw_edges):
        import build_fact_cards as BFC
        self.yaz(ents=raw_ents, edges=raw_edges)
        with contextlib.redirect_stdout(io.StringIO()):
            GN.normalize(self.logs, self.space)
        with contextlib.redirect_stdout(io.StringIO()):
            cards = BFC.build_cards(logs_dir=self.logs)
        fc = self.space / "index" / "fact_cards"
        fc.mkdir(parents=True, exist_ok=True)
        (fc / "cards.jsonl").write_text(jl(cards), encoding="utf-8", newline="\n")
        return cards

    def test_ucak_karti_card_ciktisinda_butun_kaynak_kitaplarini_gosterir(self):
        kitaplar = ["book-a", "book-b", "book-c", "book-d", "book-e", "book-f"]
        raw_ents = [{"h": f"h{i}", "file": b, "name": "Uçak", "type": "UCUS_ARACI", "desc": "hava aracı"}
                    for i, b in enumerate(kitaplar)]
        raw_ents.append({"h": "hc", "file": "book-c", "name": "Aircraft", "type": "UCUS_ARACI", "desc": "air vehicle"})
        raw_ents.append({"h": "hk", "file": "book-a", "name": "Kanat", "type": "UCUS_ARACI", "desc": "kanat"})
        raw_edges = [{"h": "e1", "file": "book-e", "from": "Uçak", "to": "Kanat", "type": "MODELLENER",
                      "evidence": "kanit"}]
        self._kartlari_kur(raw_ents, raw_edges)

        out = self._card_calistir("Uçak")
        self.assertIn("[1] Uçak · UCUS_ARACI · deg 1", out)
        # en sık kitap (book-e: 5 varlık + 1 ilişki) önce; eşitlikte ilk görülme sırası
        self.assertIn("kaynaklar (6 kitap): book-e · book-a · book-b · book-c · book-d · book-f", out)
        self.assertIn("eş anlamlı: Aircraft", out)
        self.assertIn("(+3 kitap)", out)
        self.assertIn("Kaynak: book-e, book-a, book-b (+3 kitap).", out)
        for b in kitaplar:
            self.assertIn(b, out)
        # eş anlamlı adla arama aynı karta gider
        out2 = self._card_calistir("Aircraft")
        self.assertIn("[1] Uçak · UCUS_ARACI", out2)
        self.assertIn("kaynaklar (6 kitap):", out2)

    def test_entity_ciktisinda_kaynaklar_ve_es_anlamli_gorunur(self):
        raw_ents = [
            {"h": "a1", "file": "book-a", "name": "Uçak", "type": "UCUS_ARACI", "desc": "hava aracı"},
            {"h": "b1", "file": "book-b", "name": "Uçak", "type": "UCUS_ARACI", "desc": "uçan araç"},
            {"h": "c1", "file": "book-c", "name": "Aircraft", "type": "UCUS_ARACI", "desc": "air vehicle"},
            {"h": "d1", "file": "book-d", "name": "Kanat", "type": "UCUS_ARACI", "desc": "kanat"},
        ]
        raw_edges = [
            {"h": "e1", "file": "book-a", "from": "Uçak", "to": "Kanat", "type": "MODELLENER", "evidence": "kisa"},
            {"h": "e2", "file": "book-d", "from": "Aircraft", "to": "Kanat", "type": "MODELLENER",
             "evidence": "daha uzun kanit metni"},
        ]
        self.yaz(ents=raw_ents, edges=raw_edges)
        with contextlib.redirect_stdout(io.StringIO()):
            GN.normalize(self.logs, self.space)
        out = self._entity_calistir("Uçak")
        self.assertIn("1 varlık, 1 ilişki", out)
        self.assertIn("kaynaklar (3): book-a · book-b · book-c", out)
        self.assertIn("eş anlamlı: Aircraft", out)
        self.assertIn("kaynaklar (2): book-a · book-d", out)       # birleşik ilişkinin kaynakları
        self.assertIn('"daha uzun kanit metni"', out)
        # eş anlamlı adla entity araması
        out2 = self._entity_calistir("Aircraft")
        self.assertIn("Uçak [UCUS_ARACI]", out2)

    def test_eski_bicim_kart_ve_entity_ciktisi_degismez(self):
        fc = self.space / "index" / "fact_cards"
        fc.mkdir(parents=True, exist_ok=True)
        (fc / "cards.jsonl").write_text(jl([
            {"name": "Phugoid", "type": "DINAMIK_MOD", "text": "Phugoid (DINAMIK_MOD). mod.",
             "books": "book-a", "deg": 2}]), encoding="utf-8")
        out = self._card_calistir("Phugoid")
        self.assertIn("[1] Phugoid · DINAMIK_MOD · deg 2 · book-a", out)
        self.assertNotIn("kaynaklar (", out)
        self.assertNotIn("eş anlamlı", out)
        # kaynaklar alanı olmayan eski entity kaydı eski biçimde
        (self.logs / "graph_entities_clean.jsonl").write_text(jl([
            {"name": "Alpha", "file": "book-a", "type": "MOD", "desc": "ilk"},
            {"name": "Beta", "file": "book-a", "type": "MOD", "desc": "ikinci"}]), encoding="utf-8", newline="\n")
        (self.logs / "graph_edges_clean.jsonl").write_text(jl([
            {"file": "book-a", "from": "Alpha", "to": "Beta", "type": "ETKILER", "evidence": "kanit"}]),
            encoding="utf-8", newline="\n")
        out2 = self._entity_calistir("Alpha")
        self.assertIn("  1. Alpha [MOD] · book-a — ilk", out2)
        self.assertNotIn("kaynaklar (", out2)
        self.assertIn('· book-a · "kanit"', out2)


if __name__ == "__main__":
    unittest.main(verbosity=2)

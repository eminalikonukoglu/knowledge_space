# -*- coding: utf-8 -*-
"""KOVAN — lexical (FTS5) arama indeksi testleri: `scripts/lexical_indeks.py`, space_explore hızlı yol,
space_pack tazeleme. Sentetik temp space; GPU/LLM/ağ yok. SQLite FTS5 yoksa sınıf atlanır.

Tazelik imzası içerik tabanlıdır (`icerik:` + ad:boyut:sha256 ilk 16 hex): mtime değişikliği
(kopyalama) db'yi eski saymaz; içerik değişince (aynı boyut + farklı mtime dahil) tazelenir.
Yavaş BM25 fallback yolu çıktıda görünür `not:` satırı basar.

Koşu (runtime kökünden):
  python -m unittest discover -s tests -p "test_lexical_indeks.py" -v
"""
import contextlib
import io
import json
import os
import re
import shutil
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

RUNTIME = Path(__file__).resolve().parent.parent
SCRIPTS = RUNTIME / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import lexical_indeks as LI  # noqa: E402
import space_explore as SE  # noqa: E402
import space_pack as SP  # noqa: E402

HAS_FTS5 = LI.fts5_destekli()

ROWS = [
    {"book": "kitap-a", "p0": 1, "p1": 1, "text": "Phugoid mode longitudinal dynamics of aircraft",
     "kind": "book", "loc": "s.1"},
    {"book": "kitap-a", "p0": 2, "p1": 2, "text": "Phugoid mode phugoid oscillation period",
     "kind": "book", "loc": "s.2"},
    {"book": "kod-b", "p0": 1, "p1": 1,
     "text": "def chunk_book(items):\n    return chunk_book(items)", "kind": "py", "loc": "L10-L14"},
    {"book": "kod-b", "p0": 2, "p1": 2,
     "text": "def getHTTPResponse(status):\n    return status", "kind": "py", "loc": "L20-L22"},
    {"book": "repo-c", "p0": 1, "p1": 1, "text": "chunk_book implementation in repository",
     "kind": "repo", "loc": "scripts/x.py"},
    {"book": "tablo-d", "p0": 1, "p1": 1, "text": "chunk book sheet cells Formuller",
     "kind": "xlsx", "loc": "Formuller!A1:C3"},
    {"book": "kitap-a", "p0": 3, "p1": 3, "text": "Uçak kontrol sistemi", "loc": "s.3"},  # kind yok → book
]


def write_meta(space: Path, rows: list):
    p = space / "index" / "vector" / "_all.meta.jsonl"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8", newline="\n")
    return p


def run_main(mod, args):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        rc = mod.main([str(a) for a in args])
    return rc, out.getvalue(), err.getvalue()


@unittest.skipUnless(HAS_FTS5, "sqlite FTS5 yok")
class LexicalIndeksTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="kovan_lex_"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.space = self.tmp / "space"
        (self.space / "index" / "vector").mkdir(parents=True)
        self.meta = write_meta(self.space, ROWS)

    # --- kurulum / tazelik ---------------------------------------------------
    def test_kur_ve_gerekli_mi(self):
        sp = self.space
        db = LI.db_yolu(sp)
        self.assertEqual(db, sp / "index" / "lexical.sqlite")
        self.assertTrue(LI.gerekli_mi(sp))          # db yok
        self.assertFalse(LI.db_hazir_mi(sp))
        r = LI.kur(sp, sessiz=True)
        self.assertTrue(db.is_file())
        self.assertEqual(r["chunk"], 7)
        self.assertGreaterEqual(r["boyut_mb"], 0.0)
        self.assertGreater(db.stat().st_size, 0)
        self.assertGreaterEqual(r["sure_sn"], 0.0)
        self.assertEqual(r["db"], str(db))
        self.assertNotIn("guncel", r)
        # atomik yazım kalıntısı yok; WAL/journal yok
        adlar = [p.name for p in (sp / "index").iterdir()]
        self.assertFalse(any(n.startswith("lexical.sqlite.tmp_") for n in adlar), adlar)
        self.assertFalse(any(n.endswith(("-wal", "-journal")) for n in adlar), adlar)
        self.assertFalse(LI.gerekli_mi(sp))
        self.assertTrue(LI.db_hazir_mi(sp))
        # meta tablosu
        con = sqlite3.connect(str(db))
        try:
            meta = dict(con.execute("SELECT anahtar, deger FROM meta").fetchall())
            self.assertEqual(meta["surum"], "2")
            self.assertEqual(LI.SURUM, "2")
            self.assertEqual(meta["chunk"], "7")
            self.assertGreater(int(meta["toplam_dl"]), 0)
            self.assertEqual(meta["kaynak_imza"], LI.kaynak_imza(sp))
            # imza içerik özeti biçiminde: "icerik:" + ad:boyut:sha256_ilk16 (mtime YOK)
            self.assertTrue(meta["kaynak_imza"].startswith("icerik:"), meta["kaynak_imza"])
            self.assertRegex(meta["kaynak_imza"],
                             r"^icerik:_all\.meta\.jsonl:\d+:[0-9a-f]{16}$")
            self.assertNotIn(str(self.meta.stat().st_mtime_ns), meta["kaynak_imza"])
            self.assertIn("olusturma", meta)
            self.assertEqual(con.execute("SELECT count(*) FROM chunks").fetchone()[0], 7)
            # id = satır sırası (0-tabanlı)
            self.assertEqual([r[0] for r in con.execute("SELECT id FROM chunks ORDER BY id")], list(range(7)))
            row = con.execute("SELECT book,p0,p1,kind,loc,dl FROM chunks WHERE id=2").fetchone()
            self.assertEqual(row[:5], ("kod-b", 1, 1, "py", "L10-L14"))
            self.assertGreater(row[5], 0)
            # kind yoksa "book" yazılmış
            self.assertEqual(con.execute("SELECT kind FROM chunks WHERE id=6").fetchone()[0], "book")
        finally:
            con.close()
        # güncelken kur(zorla=False) yeniden kurmaz
        r2 = LI.kur(sp, sessiz=True)
        self.assertTrue(r2.get("guncel"))
        self.assertEqual(r2["chunk"], 7)
        self.assertEqual(r2["sure_sn"], 0.0)
        # zorla yeniden kurar
        r3 = LI.kur(sp, sessiz=True, zorla=True)
        self.assertFalse(r3.get("guncel"))
        self.assertEqual(r3["chunk"], 7)
        self.assertFalse(LI.gerekli_mi(sp))

    def test_meta_degisince_gerekli_ve_tazeleme(self):
        sp = self.space
        LI.kur(sp, sessiz=True)
        self.assertFalse(LI.gerekli_mi(sp))
        # içerik aynı, yalnız mtime değişir (kopyalama/taşıma benzeri) → imza aynı, db taze kalır
        imza_once = LI.kaynak_imza(sp)
        eski = self.meta.stat().st_mtime_ns
        os.utime(self.meta, ns=(eski, eski + 2_000_000))
        self.assertNotEqual(self.meta.stat().st_mtime_ns, eski)
        self.assertEqual(LI.kaynak_imza(sp), imza_once)
        self.assertFalse(LI.gerekli_mi(sp))
        self.assertTrue(LI.db_hazir_mi(sp))
        r0 = LI.kur(sp, sessiz=True)
        self.assertTrue(r0.get("guncel"))            # mtime değişti diye yeniden kurmaz
        # içerik değişir (satır ekle) → imza değişir → gerekli → kur tazeler
        ROWS2 = ROWS + [{"book": "yeni-k", "p0": 1, "p1": 1, "text": "yeni terim burada var",
                         "kind": "book", "loc": "s.1"}]
        write_meta(sp, ROWS2)
        imza_yeni = LI.kaynak_imza(sp)
        self.assertNotEqual(imza_yeni, imza_once)
        self.assertTrue(imza_yeni.startswith("icerik:"))
        self.assertTrue(LI.gerekli_mi(sp))
        self.assertFalse(LI.db_hazir_mi(sp))
        r = LI.kur(sp, sessiz=True)
        self.assertEqual(r["chunk"], 8)
        self.assertFalse(LI.gerekli_mi(sp))
        self.assertEqual(LI._db_meta(LI.db_yolu(sp))["kaynak_imza"], imza_yeni)

    def test_icerik_ayni_boyut_farkli_icerik_yeniden_hash(self):
        """Boyut aynı kalsa bile içerik + mtime değişince önbellek yeniden hash eder, imza değişir."""
        sp = self.space
        LI.kur(sp, sessiz=True)
        imza1 = LI.kaynak_imza(sp)
        ham = self.meta.read_bytes()
        yeni = ham.replace(b"Phugoid", b"Xhugoid")   # aynı bayt boyu, farklı içerik
        self.assertEqual(len(yeni), len(ham))
        self.assertNotEqual(yeni, ham)
        self.meta.write_bytes(yeni)
        st = self.meta.stat()
        os.utime(self.meta, ns=(st.st_atime_ns, st.st_mtime_ns + 3_000_000))
        self.assertEqual(self.meta.stat().st_size, len(ham))
        imza2 = LI.kaynak_imza(sp)
        self.assertNotEqual(imza2, imza1)
        self.assertTrue(LI.gerekli_mi(sp))
        LI.kur(sp, sessiz=True)
        self.assertFalse(LI.gerekli_mi(sp))
        self.assertIn("xhugoid", LI.ara(sp, ["xhugoid"], k=5)["df"])

    def test_kopya_farkli_mtime_ile_taze(self):
        """Uzayı farklı mtime'lı temp kopyaya kopyala → içerik aynı → db hazır (hızlı yol)."""
        sp = self.space
        LI.kur(sp, sessiz=True)
        kopya = self.tmp / "kopya"
        shutil.copytree(sp, kopya)
        kmeta = kopya / "index" / "vector" / "_all.meta.jsonl"
        eski = kmeta.stat().st_mtime_ns
        os.utime(kmeta, ns=(eski, eski + 5_000_000))
        # kopyadaki db meta imzası da içerik özeti (kopyalamayla değişmez, içerik aynı)
        self.assertEqual(LI.kaynak_imza(kopya), LI.kaynak_imza(sp))
        self.assertFalse(LI.gerekli_mi(kopya))
        self.assertTrue(LI.db_hazir_mi(kopya))
        km = LI._db_meta(LI.db_yolu(kopya))
        self.assertEqual(km["kaynak_imza"], LI.kaynak_imza(kopya))
        self.assertTrue(km["kaynak_imza"].startswith("icerik:"))
        # hızlı yol kopyada da çalışır (lexical db yeniden kurulmadan)
        self.assertEqual(LI.ara(kopya, ["phugoid"], k=5)["eslesen"], 2)
        rc, out, err = run_main(SE, [kopya, "search", "phugoid"])
        self.assertEqual(rc, 0, err)
        self.assertNotIn("lexical indeks taze değil", out)
        self.assertIn("2 eşleşme", out)

    def test_eski_mtime_imzali_db_gerekli_ve_tazelenir(self):
        """Eski format (ad:boyut:mtime_ns) imzalı db içerik imzasıyla eşleşmez → gerekli → kur tazeler."""
        sp = self.space
        LI.kur(sp, sessiz=True)
        db = LI.db_yolu(sp)
        st = self.meta.stat()
        eski_imza = f"{self.meta.name}:{st.st_size}:{st.st_mtime_ns}"
        con = sqlite3.connect(str(db))
        try:
            con.execute("UPDATE meta SET deger=? WHERE anahtar='kaynak_imza'", (eski_imza,))
            con.execute("UPDATE meta SET deger='1' WHERE anahtar='surum'")
            con.commit()
        finally:
            con.close()
        self.assertTrue(LI.gerekli_mi(sp))
        self.assertFalse(LI.db_hazir_mi(sp))
        r = LI.kur(sp, sessiz=True)
        self.assertFalse(r.get("guncel"))
        self.assertEqual(r["chunk"], 7)
        self.assertFalse(LI.gerekli_mi(sp))
        meta = LI._db_meta(db)
        self.assertEqual(meta["surum"], "2")
        self.assertEqual(meta["kaynak_imza"], LI.kaynak_imza(sp))
        self.assertTrue(meta["kaynak_imza"].startswith("icerik:"))

    def test_bos_meta_noop_ve_cli(self):
        sp = self.tmp / "bos"
        sp.mkdir()
        r = LI.kur(sp, sessiz=True)
        self.assertTrue(r.get("atlandi"))
        self.assertEqual(r["chunk"], 0)
        self.assertFalse(LI.db_yolu(sp).exists())
        self.assertTrue(LI.gerekli_mi(sp))  # db yok
        rc, out, err = run_main(LI, [sp, "--sessiz"])
        self.assertEqual(rc, 0, err)
        self.assertTrue(LI.gerekli_mi(sp))  # meta yok, db kurulmadı
        # dolu space: CLI --zorla / normal
        sp2 = self.space
        rc, out, err = run_main(LI, [sp2, "--zorla"])
        self.assertEqual(rc, 0, err)
        self.assertIn("lexical:", out)
        self.assertIn("7 chunk", out)
        rc2, out2, err2 = run_main(LI, [sp2])
        self.assertEqual(rc2, 0, err2)
        self.assertIn("güncel", out2)
        self.assertIn("7 chunk", out2)
        rc3, _o, err3 = run_main(LI, [self.tmp / "yok-boyle"])
        self.assertEqual(rc3, 2)
        self.assertIn("hata:", err3)

    # --- arama ---------------------------------------------------------------
    def test_ara_df_siralama_ve_avgdl(self):
        sp = self.space
        LI.kur(sp, sessiz=True)
        res = LI.ara(sp, ["chunk", "book"], k=5)
        self.assertEqual(res["N"], 7)
        self.assertEqual(res["df"]["chunk"], 3)   # satır 2 (kod-b), 4 (repo-c), 5 (tablo-d)
        self.assertEqual(res["df"]["book"], 3)
        self.assertEqual(res["eslesen"], 3)
        self.assertGreater(res["avgdl"], 1.0)
        self.assertEqual(len(res["top"]), 3)
        for skor, cid, row in res["top"]:
            self.assertGreaterEqual(skor, 0.0)
            self.assertIsInstance(cid, int)
            self.assertEqual(set(row), {"book", "p0", "p1", "text", "kind", "loc"})
        # sıralama: skor azalan (büyük = iyi)
        skorlar = [t[0] for t in res["top"]]
        self.assertEqual(skorlar, sorted(skorlar, reverse=True))
        # k=1: top 1, eslesen tam
        res1 = LI.ara(sp, ["chunk", "book"], k=1)
        self.assertEqual(len(res1["top"]), 1)
        self.assertEqual(res1["eslesen"], 3)
        # tek terim
        res2 = LI.ara(sp, ["phugoid"], k=5)
        self.assertEqual(res2["df"]["phugoid"], 2)
        self.assertEqual(res2["eslesen"], 2)
        self.assertEqual({t[2]["book"] for t in res2["top"]}, {"kitap-a"})
        # eşleşmeyen terim
        res3 = LI.ara(sp, ["zzzz"], k=5)
        self.assertEqual(res3["df"]["zzzz"], 0)
        self.assertEqual(res3["eslesen"], 0)
        self.assertEqual(res3["top"], [])
        # camelCase tokenizer: getHTTPResponse -> get, http, response, gethttpresponse
        res4 = LI.ara(sp, SE.tokens("getHTTPResponse"), k=5)
        self.assertEqual(res4["eslesen"], 1)
        self.assertEqual(res4["top"][0][2]["book"], "kod-b")
        self.assertIn("http", res4["df"])

    def test_ara_kind_suzgeci(self):
        sp = self.space
        LI.kur(sp, sessiz=True)
        # py: 2 chunk (kod-b)
        r = LI.ara(sp, ["chunk", "book"], k=5, kind="py")
        self.assertEqual(r["N"], 2)
        self.assertEqual(r["df"]["chunk"], 1)
        self.assertEqual(r["df"]["book"], 1)
        self.assertEqual(r["eslesen"], 1)
        self.assertEqual(r["top"][0][2]["book"], "kod-b")
        # code = py + repo: 3 chunk; ikisinde de chunk_book geçer
        r = LI.ara(sp, ["chunk", "book"], k=5, kind="code")
        self.assertEqual(r["N"], 3)
        self.assertEqual(r["df"]["chunk"], 2)
        self.assertEqual(r["df"]["book"], 2)
        self.assertEqual(r["eslesen"], 2)
        self.assertEqual({t[2]["book"] for t in r["top"]}, {"kod-b", "repo-c"})
        self.assertEqual(r["top"][0][2]["kind"], "py")   # tf yüksek + kısa doküman
        # xlsx: 1 chunk
        r = LI.ara(sp, ["chunk", "book"], k=5, kind="xlsx")
        self.assertEqual(r["N"], 1)
        self.assertEqual(r["eslesen"], 1)
        self.assertEqual(r["top"][0][2]["book"], "tablo-d")
        self.assertEqual(r["top"][0][2]["loc"], "Formuller!A1:C3")
        # book: 3 chunk (kind yok satırı dahil); phugoid 2 eşleşme
        r = LI.ara(sp, ["phugoid"], k=5, kind="book")
        self.assertEqual(r["N"], 3)
        self.assertEqual(r["df"]["phugoid"], 2)
        self.assertEqual(r["eslesen"], 2)
        # olmayan tür: N=0, eşleşme 0
        r = LI.ara(sp, ["phugoid"], k=5, kind="pptx")
        self.assertEqual(r["N"], 0)
        self.assertEqual(r["eslesen"], 0)
        self.assertEqual(r["top"], [])

    def test_ara_db_yoksa_hata(self):
        with self.assertRaises(Exception):
            LI.ara(self.space, ["phugoid"], k=5)

    # --- space_explore: hızlı yol / fallback / CLI ---------------------------
    def _search(self, *args):
        return run_main(SE, [self.space, *args])

    def test_explore_search_fts_hizli_yol(self):
        sp = self.space
        LI.kur(sp, sessiz=True)
        # kind=code
        rc, out, err = self._search("search", "chunk_book", "--kind", "code")
        self.assertEqual(rc, 0, err)
        self.assertIn('sorgu: "chunk_book"', out)
        self.assertIn("3 chunk", out)
        self.assertIn("[kind=code]", out)
        self.assertIn("terimler: chunk (df 2), book (df 2)", out)
        self.assertIn("2 eşleşme", out)
        self.assertIn("kod-b", out)
        self.assertIn("[kind=py]", out)
        self.assertIn("atıf: [K: kitap, s.X]", out)
        self.assertIn("def chunk_book", out)  # bağlam (make_context) tokenizer üzerinden bulunur
        self.assertRegex(out.rstrip().splitlines()[-1], r"^\[~\d+ token\]$")
        self.assertNotIn("lexical indeks taze değil", out)  # hızlı yolda yavaş-yol notu yok
        # --k 1: "ilk 1 / 2" satırı
        rc, out, err = self._search("search", "chunk_book", "--kind", "code", "--k", "1")
        self.assertEqual(rc, 0, err)
        self.assertIn("(ilk 1 / 2 eşleşme; --k N ile artırın)", out)
        # camelCase arama: getHTTPResponse
        rc, out, err = self._search("search", "getHTTPResponse")
        self.assertEqual(rc, 0, err)
        self.assertIn("kod-b", out)
        self.assertIn("[kind=py]", out)
        self.assertIn("L20-L22", out)
        # kitap araması
        rc, out, err = self._search("search", "phugoid")
        self.assertEqual(rc, 0, err)
        self.assertIn("2 eşleşme", out)
        self.assertIn("kitap-a s.1", out)
        # eşleşmeyen
        rc, out, err = self._search("search", "zzzz")
        self.assertEqual(rc, 0, err)
        self.assertIn("Bulunamadı", out)
        self.assertIn("df 0", out)

    def test_explore_search_fallback_db_yoksa_ayni_sayi_ve_ilk_sonuc(self):
        sp = self.space
        LI.kur(sp, sessiz=True)
        rc_f, out_f, err_f = self._search("search", "chunk_book", "--kind", "code")
        rc_s, out_s, err_s = self._search("search", "getHTTPResponse")
        self.assertEqual(rc_f, 0, err_f)
        # db'yi devre dışı bırak → fallback (yavaş yol)
        db = LI.db_yolu(sp)
        db.rename(db.with_name("lexical.sqlite.off"))
        self.assertFalse(LI.db_hazir_mi(sp))
        rc_slow, out_slow, err_slow = self._search("search", "chunk_book", "--kind", "code")
        self.assertEqual(rc_slow, 0, err_slow)
        # başlık sayıları (N, df, eşleşme) aynı
        def sayilar(out):
            m = re.search(r"· (\S+) chunk(?: · \[kind=[^\]]+\])? · terimler: ([^·]+) · (\S+) eşleşme", out)
            self.assertIsNotNone(m, out.splitlines()[0])
            return m.group(1), m.group(2).strip(), m.group(3)
        self.assertEqual(sayilar(out_f), sayilar(out_slow))
        self.assertEqual(sayilar(out_f), ("3", "chunk (df 2), book (df 2)", "2"))
        # ilk sonuç aynı (hem skor hem satır: skor formatı farklı olabilir; kitap/sayfa aynı)
        def ilk_satir(out):
            for ln in out.splitlines():
                if ln.startswith("1. ["):
                    return re.sub(r"^1\. \[[0-9.]+\] ", "", ln)
            return ""
        self.assertEqual(ilk_satir(out_f), ilk_satir(out_slow))
        self.assertEqual(ilk_satir(out_slow), "kod-b s.1 [kind=py] · L10-L14")
        # yavaş yolda görünür not (yalnız yavaş yolda): sebep + kurulum komutu
        self.assertIn("not: lexical indeks taze değil", out_slow)
        self.assertIn("lexical db yok", out_slow)
        self.assertIn("yavaş BM25 yolu kullanıldı", out_slow)
        self.assertIn("python scripts/lexical_indeks.py", out_slow)
        self.assertNotIn("lexical indeks taze değil", out_f)
        # fallback camelCase de çalışır
        rc2, out2, err2 = self._search("search", "getHTTPResponse")
        self.assertEqual(rc2, 0, err2)
        self.assertIn("kod-b", out2)
        self.assertIn("[kind=py]", out2)

    def test_explore_search_yavas_yol_uyarisi_eski_ve_fts5_yok(self):
        sp = self.space
        # 1) db eski (içerik imzası değişmiş: meta'ya satır eklendi, db tazelenmedi) → yavaş yol + not
        LI.kur(sp, sessiz=True)
        write_meta(sp, ROWS + [{"book": "yeni-k", "p0": 1, "p1": 1, "text": "phugoid yeni satir",
                                 "kind": "book", "loc": "s.1"}])
        self.assertTrue(LI.gerekli_mi(sp))
        rc, out, err = self._search("search", "phugoid")
        self.assertEqual(rc, 0, err)
        self.assertIn("not: lexical indeks taze değil", out)
        self.assertIn("kaynak içeriği değişmiş", out)
        self.assertIn("yavaş BM25 yolu kullanıldı", out)
        self.assertIn("lexical_indeks.py", out)
        self.assertIn("3 eşleşme", out)   # yeni satır dahil 3 phugoid (kitap-a 2 + yeni-k 1)
        # 2) FTS5 yok → hızlı yol kapalı; not nedeni (FTS5) yazar, sonuçlar yavaş yoldan gelir
        LI.kur(sp, sessiz=True)
        with mock.patch.object(LI, "fts5_destekli", return_value=False):
            rc, out, err = self._search("search", "phugoid")
        self.assertEqual(rc, 0, err)
        self.assertIn("not: lexical indeks taze değil", out)
        self.assertIn("FTS5", out)
        self.assertIn("yavaş BM25 yolu kullanıldı", out)
        self.assertIn("3 eşleşme", out)
        self.assertNotIn("lexical_indeks.py", out)   # FTS5 yoksa kurulum önerilmez

    def test_explore_search_meta_yoksa_hata(self):
        bos = self.tmp / "bos_space"
        bos.mkdir()
        rc, out, err = run_main(SE, [bos, "search", "x"])
        self.assertEqual(rc, 1)
        self.assertIn("hata: vektör meta dosyası yok", err)

    # --- space_pack tazeleme -------------------------------------------------
    def test_space_pack_lexical_tazeler(self):
        sp = self.space
        rc, out, err = run_main(SP, [sp])
        self.assertEqual(rc, 0, err)
        self.assertIn("lexical:", out)
        self.assertIn("7 chunk", out)
        db = LI.db_yolu(sp)
        self.assertTrue(db.is_file())
        self.assertFalse(LI.gerekli_mi(sp))
        mtime1 = db.stat().st_mtime_ns
        # ikinci pack: db güncel → yeniden kurulmaz, "lexical:" satırı basılmaz
        rc2, out2, err2 = run_main(SP, [sp])
        self.assertEqual(rc2, 0, err2)
        self.assertNotIn("lexical: 7 chunk", out2)
        self.assertEqual(db.stat().st_mtime_ns, mtime1)
        # meta değişti → pack tazeler; yeni terim aranabilir (hızlı yol)
        write_meta(sp, ROWS + [{"book": "kitap-a", "p0": 9, "p1": 9, "text": "yepyeni kelime burada",
                                 "kind": "book", "loc": "s.9"}])
        rc3, out3, err3 = run_main(SP, [sp])
        self.assertEqual(rc3, 0, err3)
        self.assertIn("lexical:", out3)
        self.assertIn("8 chunk", out3)
        self.assertFalse(LI.gerekli_mi(sp))
        rc4, out4, err4 = self._search("search", "yepyeni")
        self.assertEqual(rc4, 0, err4)
        self.assertIn("kitap-a s.9", out4)
        self.assertIn("1 eşleşme", out4)
        # manifest notunda lexical kaydı
        man = json.loads((sp / "manifest.json").read_text(encoding="utf-8"))
        self.assertTrue(any("lexical:" in n for n in man["notes"]))


if __name__ == "__main__":
    unittest.main()

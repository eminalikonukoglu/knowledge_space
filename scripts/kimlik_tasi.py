#!/usr/bin/env python3
"""KOVAN — eser slug taşıma aracı (H1 / Ajan 1).

Bir eserin slug'ını dosya adlarında, vektör meta kayıtlarında, grafta, kartlarda, toc /
entity_index / edge_pages / manifest / space_map / rapor / eval kaynaklarında birlikte
değiştirir; ayrılan eserleri `sources/ayrilan/<slug>/` altına gerekçesiyle taşır.

VARSAYILAN KURU ÇALIŞMADIR: hiçbir dosya değişmez/taşınmaz, yalnız sayım raporu basılır.
Uygulamak için `--uygula` gerekir; uygulamadan önce değişecek dosyalar
`<petek>/outputs/logs/_bak_tasima_<ts>/` altına yedeklenir (ham PDF'lerin yalnız taşıma
kaydı TASIMA.json'a yazılır) ve `index/lexical.sqlite` yeniden kurulur.

Kullanım:
  python scripts/kimlik_tasi.py <petek> [--esleme esleme.json | --kimlikler kimlikler.json]
         [--ayrilan slug1,slug2 | --ayrilan-dosya ayrilan.json]
         [--bak-dizini DIR] [--uygula] [--lexical-yok] [--rapor MD]

Eşleme kaynağı:
  - Hiç seçenek yoksa gömülü plan karar tablosu (`kimlik.KARAR_TABLOSU`: 16 adını düzelt,
    6 ayrılan) kullanılır.
  - `--esleme <json>`: {eski: yeni} sözlüğü (veya [{"eski","yeni"}]) — gömülü eşlemenin yerine.
  - `--kimlikler <json>`: `kimlikler.json`; gömülü tabloya ek olarak sha256 eşleşmesiyle
    eski→yeni bulur, `durum="reddedildi"` / üst düzey `ayrilan` kayıtlarını ayrılan sayar.
  - `--ayrilan` / `--ayrilan-dosya`: ayrılan listesini açıkça verir (verilmezse gömülü 6).

Ayrılan eser: `cleaned/<slug>/`, `sources/raw/<slug>.*`, `sources/figures/<slug>/` ve
`index/vector/<slug>.*` → `sources/ayrilan/<slug>/...` (+ NEDEN.md, neden.json);
`_all.meta.jsonl` satırları ve `_all.npy` vektör satırları çıkarılır (hizalama korunur),
`graph_*_clean.jsonl` satırları silinir ve `edge_pages.tsv` edge_idx'leri yeni satır
sırasına göre yeniden numaralanır; `cards.jsonl`/`cards.npy` satırları ve `cards.pages.tsv`
girdileri temizlenir; eval'de kalan referanslar raporlanır.

Dokunulmayanlar (bilinçli): `index/lightrag/` (H3 ile varsayılan yoldan çıkarılıyor),
`outputs/logs/_bak*` yedek klasörleri, `outputs/logs/esik_kalibrasyon.json`, `grind*.json`,
`meta_onar*.json`, `*.log`, `outputs/raporlar/*` (tarihsel kayıtlar) ve `cleaned/*.md`
içeriği (tazelik damgası `md_sha1` geçerli kalsın diye).
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import kimlik as km
from kaynak_veri import replace_dayanikli

_DOSYA_ADI = re.compile(rb'^(\{"book": ")([^"]+)(")')
_FILE_RX = re.compile(r'^\{"h": "[0-9a-f]+", "file": "([^"]*)"')
_BOOKS_RX = re.compile(rb'"books": "([^"]*)"')

_ESLEME_SAYAC = ("dosya_adi", "vektor_kaydi", "graf_satiri", "kart", "kart_sayfa", "toc",
                 "edge_pages", "entity_index", "eval", "testler_md", "csv", "metin")
_AYRILAN_SAYAC = ("dosya", "vektor_kaydi", "graf_satiri", "kart", "kart_sayfa", "toc",
                  "edge_pages", "entity_index")


def _bos_sayac(tur):
    alanlar = _ESLEME_SAYAC if tur == "esleme" else _AYRILAN_SAYAC
    return {a: 0 for a in alanlar}


def _npy_satir_sec(src: Path, keep_mask, uygula: bool, log=print) -> dict:
    """`.npy` (N, D) dosyasından keep_mask[i]==0 olan satırları çıkar; hizalama korunur."""
    n = len(keep_mask)
    kalan = sum(1 for x in keep_mask if x)
    atilan = n - kalan
    sonuc = {"satir": n, "kalan": kalan, "atilan": atilan, "yazildi": False}
    if atilan == 0 or not uygula:
        return sonuc
    if not src.is_file():
        log(f"  uyarı: {src.name} yok; vektör satırları çıkarılamadı")
        return sonuc
    import numpy as np
    arr = np.load(src, mmap_mode="r")
    if arr.shape[0] != n:
        raise RuntimeError(f"hizalama hatası: {src.name} satır {arr.shape[0]} ≠ meta satır {n}")
    tmp = src.with_name(src.name + f".tmp_tasima_{os.getpid()}")
    if tmp.exists():
        tmp.unlink()
    out = np.lib.format.open_memmap(tmp, mode="w+", dtype=arr.dtype, shape=(kalan,) + tuple(arr.shape[1:]))
    blok = 4096
    yaz = 0
    for i in range(0, n, blok):
        idx = [j for j in range(i, min(n, i + blok)) if keep_mask[j]]
        if idx:
            out[yaz:yaz + len(idx)] = arr[idx]
            yaz += len(idx)
    out.flush()
    del out
    del arr
    replace_dayanikli(tmp, src)
    sonuc["yazildi"] = True
    return sonuc


class Tasima:
    """Kuru tarama (uygula=False) ve uygulama (uygula=True) aynı kod yolundan geçer."""

    def __init__(self, space, esleme, ayrilan, log=print):
        self.space = Path(space)
        self.esleme = dict(esleme)
        self.ayrilan = dict(ayrilan)
        self.log = log
        self.sayac = {}
        for s in self.esleme:
            self.sayac[("esleme", s)] = _bos_sayac("esleme")
        for s in self.ayrilan:
            self.sayac[("ayrilan", s)] = _bos_sayac("ayrilan")
        self.ek = {
            "varlik_rename": {}, "iliski_rename": {}, "varlik_drop": {}, "iliski_drop": {},
            "edge_pages_silinen": 0, "edge_pages_yeniden": 0, "kart_silinen": 0,
            "toc_silinen": 0, "entity_index_silinen": 0, "cards_pages_silinen": 0,
            "eval_ayrilan": [], "ayrilan_metin": {}, "lexical": {}, "atlanan": {},
            "zaten": [], "cards_npy": {}, "all_npy": {}, "degisen": set(),
            "hareketler": [], "kaydedilen_ham": [],
        }
        self._rename_rx = None
        self._ayrilan_rx = None
        if self.esleme:
            self._rename_rx = re.compile(
                r"(?<![A-Za-z0-9_-])("
                + "|".join(re.escape(k) for k in sorted(self.esleme, key=len, reverse=True))
                + r")(?![A-Za-z0-9_-])")
        if self.ayrilan:
            self._ayrilan_rx = re.compile(
                r"(?<![A-Za-z0-9_-])("
                + "|".join(re.escape(k) for k in sorted(self.ayrilan, key=len, reverse=True))
                + r")(?![A-Za-z0-9_-])")
        self._all_keep = None
        self._all_drop_toplam = 0
        self._cards_keep = None
        self._cards_drop_toplam = 0
        self._graph_drop = {"ent": 0, "ent_clean": 0, "edge": 0, "edge_clean": 0}
        self._edge_map = None

    # ------------------------------------------------------------------ #
    # Yardımcılar
    # ------------------------------------------------------------------ #
    def _rel(self, p: Path) -> str:
        try:
            return p.resolve().relative_to(self.space.resolve()).as_posix()
        except Exception:
            return p.as_posix()

    def _say(self, tur, slug, alan, n=1):
        anahtar = (tur, slug)
        if n and anahtar in self.sayac and alan in self.sayac[anahtar]:
            self.sayac[anahtar][alan] += n

    def _degisti(self, yol: Path):
        self.ek["degisen"].add(self._rel(yol))

    def _yaz_atomik(self, hedef: Path, veri: bytes):
        tmp = hedef.with_name(hedef.name + f".tmp_tasima_{os.getpid()}")
        with open(tmp, "wb") as f:
            f.write(veri)
        replace_dayanikli(tmp, hedef)

    def _slug_yollari(self, slug):
        raw = self.space / "sources" / "raw"
        raws = []
        if raw.is_dir():
            raws = [p for p in sorted(raw.glob(slug + ".*")) if p.is_file()]
            raws += [p for p in sorted(raw.glob(slug + "__*")) if p.is_file()]
        vec = self.space / "index" / "vector"
        vecs = [vec / f"{slug}.{e}" for e in ("npy", "meta.jsonl", "stamp.json")
                if (vec / f"{slug}.{e}").is_file()]
        return {
            "cleaned": self.space / "cleaned" / slug,
            "raw": raws,
            "figures": self.space / "sources" / "figures" / slug,
            "vector": vecs,
        }

    def slug_var_mi(self, slug) -> bool:
        y = self._slug_yollari(slug)
        return y["cleaned"].exists() or bool(y["raw"]) or y["figures"].exists() or bool(y["vector"])

    # ------------------------------------------------------------------ #
    # 1) Dosya/dizin adları: cleaned, raw, figures, vector
    # ------------------------------------------------------------------ #
    def _dosya_vektor(self, uygula: bool):
        sp = self.space
        # --- eşleme: eski → yeni ---
        for old, new in self.esleme.items():
            if old in self.ayrilan:
                continue
            y = self._slug_yollari(old)
            if y["cleaned"].is_dir():
                hedef = sp / "cleaned" / new
                if hedef.exists():
                    raise RuntimeError(f"çakışma: cleaned/{new} zaten var ({old} → {new})")
                ad_say = 1
                ic_ad = []
                for p in sorted(y["cleaned"].iterdir()):
                    if not p.is_file() or p.is_symlink():
                        continue
                    if p.name == f"{old}.md":
                        ic_ad.append((p.name, f"{new}.md"))
                        ad_say += 1
                    elif p.name == f"{old}_meta.json":
                        ic_ad.append((p.name, f"{new}_meta.json"))
                        ad_say += 1
                    elif p.name == old:
                        ic_ad.append((p.name, new))
                        ad_say += 1
                self._say("esleme", old, "dosya_adi", ad_say)
                self.ek["hareketler"].append((self._rel(y["cleaned"]), self._rel(hedef), "dizin"))
                if uygula:
                    os.replace(y["cleaned"], hedef)
                    for eski_ad, yeni_ad in ic_ad:
                        os.replace(hedef / eski_ad, hedef / yeni_ad)
            for rp in y["raw"]:
                if rp.name == old + rp.suffix:
                    yeni_ad = new + rp.suffix
                elif rp.name.startswith(old + "__"):
                    yeni_ad = new + rp.name[len(old):]
                else:
                    continue
                hedef = rp.with_name(yeni_ad)
                if hedef.exists():
                    raise RuntimeError(f"çakışma: sources/raw/{hedef.name} zaten var")
                self._say("esleme", old, "dosya_adi", 1)
                self.ek["hareketler"].append((self._rel(rp), self._rel(hedef), "ham"))
                if rp.suffix.lower() == ".pdf":
                    self.ek["kaydedilen_ham"].append([self._rel(rp), self._rel(hedef)])
                if uygula:
                    os.replace(rp, hedef)
            if y["figures"].is_dir():
                hedef = sp / "sources" / "figures" / new
                if not hedef.exists():
                    self._say("esleme", old, "dosya_adi", 1)
                    self.ek["hareketler"].append((self._rel(y["figures"]), self._rel(hedef), "dizin"))
                    if uygula:
                        os.replace(y["figures"], hedef)
            for vp in y["vector"]:
                ext = vp.name[len(old):]
                hedef = vp.with_name(new + ext)
                if hedef.exists():
                    raise RuntimeError(f"çakışma: index/vector/{hedef.name} zaten var")
                self._say("esleme", old, "dosya_adi", 1)
                self.ek["hareketler"].append((self._rel(vp), self._rel(hedef), "vektor"))
                if uygula:
                    if ext == ".meta.jsonl":
                        ham = vp.read_bytes()
                        parcalar = []
                        for ln in ham.splitlines(keepends=True):
                            m = _DOSYA_ADI.match(ln)
                            if m:
                                ln = ln[:m.start(2)] + new.encode("utf-8") + ln[m.end(2):]
                            parcalar.append(ln)
                        tmp = vp.with_name(vp.name + f".tmp_tasima_{os.getpid()}")
                        with open(tmp, "wb") as f:
                            f.write(b"".join(parcalar))
                        replace_dayanikli(tmp, hedef)
                        vp.unlink()
                    else:
                        os.replace(vp, hedef)
        # --- ayrılan ---
        for slug, gerekce in self.ayrilan.items():
            y = self._slug_yollari(slug)
            hedef_kok = sp / "sources" / "ayrilan" / slug
            var = y["cleaned"].exists() or bool(y["raw"]) or y["figures"].exists() or bool(y["vector"])
            if not var:
                continue
            if hedef_kok.exists():
                raise RuntimeError(f"çakışma: sources/ayrilan/{slug} zaten var")
            dosyalar = 0
            if y["cleaned"].is_dir():
                dosyalar += sum(1 for p in y["cleaned"].rglob("*") if p.is_file())
            dosyalar += len(y["raw"]) + len(y["vector"])
            if y["figures"].is_dir():
                dosyalar += sum(1 for p in y["figures"].rglob("*") if p.is_file())
            self._say("ayrilan", slug, "dosya", dosyalar)
            if y["cleaned"].is_dir():
                self.ek["hareketler"].append((self._rel(y["cleaned"]), self._rel(hedef_kok / "cleaned"), "dizin"))
            for rp in y["raw"]:
                hedef = hedef_kok / "raw" / rp.name
                self.ek["hareketler"].append((self._rel(rp), self._rel(hedef), "ham"))
                if rp.suffix.lower() == ".pdf":
                    self.ek["kaydedilen_ham"].append([self._rel(rp), self._rel(hedef)])
            if y["figures"].is_dir():
                self.ek["hareketler"].append((self._rel(y["figures"]), self._rel(hedef_kok / "figures"), "dizin"))
            for vp in y["vector"]:
                hedef = hedef_kok / "index" / vp.name
                self.ek["hareketler"].append((self._rel(vp), self._rel(hedef), "vektor"))
            if not uygula:
                continue
            (hedef_kok / "raw").mkdir(parents=True, exist_ok=True)
            if y["cleaned"].is_dir():
                os.replace(y["cleaned"], hedef_kok / "cleaned")
            for rp in y["raw"]:
                os.replace(rp, hedef_kok / "raw" / rp.name)
            if y["figures"].is_dir():
                os.replace(y["figures"], hedef_kok / "figures")
            if y["vector"]:
                (hedef_kok / "index").mkdir(parents=True, exist_ok=True)
                for vp in y["vector"]:
                    os.replace(vp, hedef_kok / "index" / vp.name)
            self._neden_yaz(hedef_kok, slug, gerekce)

    def _neden_yaz(self, hedef_kok: Path, slug, gerekce):
        s = self.sayac.get(("ayrilan", slug), {})
        neden = {
            "slug": slug,
            "gerekce": gerekce,
            "karar": "ayir",
            "tarih": datetime.now().isoformat(timespec="seconds"),
            "kaynak": "kimlik.KARAR_TABLOSU (plan: Yanlış etiketli 21 eser için karar)",
            "sayim": {k: s.get(k, 0) for k in ("dosya", "vektor_kaydi", "graf_satiri", "kart",
                                                "toc", "edge_pages", "entity_index")},
            "not": "Bu eser korpustan ayrıldı; dosyaları silinmedi, bu klasörde arşivlendi. "
                   "Geri almak için dosyaları eski yerlerine taşıyıp indeksleri yeniden kurun (bkz. docs/kimlik.md).",
        }
        (hedef_kok / "neden.json").write_text(json.dumps(neden, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        md = [f"# Neden ayrıldı: `{slug}`", "", f"**Gerekçe:** {gerekce}", "",
              "- Karar: korpustan ayır (`kimlik.KARAR_TABLOSU`)",
              f"- Tarih: {neden['tarih']}", "",
              "## Taşınan dosyalar", "- `cleaned/` → `cleaned/`", "- `sources/raw/` → `raw/`",
              "- varsa `sources/figures/` → `figures/`", "- `index/vector/<slug>.*` → `index/`", "",
              "Vektör (`_all.npy` / `_all.meta.jsonl`), graf, kart, toc, edge_pages ve entity_index "
              "kayıtları indekslerden çıkarıldı; `sources/ayrilan/` altındaki bu klasör silinmedi.", ""]
        (hedef_kok / "NEDEN.md").write_text("\n".join(md), encoding="utf-8")

    # ------------------------------------------------------------------ #
    # 2) index/vector/_all.meta.jsonl (+ _all.npy)
    # ------------------------------------------------------------------ #
    def _all_meta(self, uygula: bool):
        path = self.space / "index" / "vector" / "_all.meta.jsonl"
        if not path.is_file():
            return
        keep = bytearray()
        changed = False
        tmp = path.with_name(path.name + f".tmp_tasima_{os.getpid()}") if uygula else None
        fout = open(tmp, "wb") if uygula else None
        try:
            with open(path, "rb") as f:
                for ln in f:
                    m = _DOSYA_ADI.match(ln)
                    if not m:
                        keep.append(1)
                        if fout:
                            fout.write(ln)
                        continue
                    book = m.group(2).decode("utf-8", "replace")
                    if book in self.esleme:
                        changed = True
                        keep.append(1)
                        ln = ln[:m.start(2)] + self.esleme[book].encode("utf-8") + ln[m.end(2):]
                        self._say("esleme", book, "vektor_kaydi", 1)
                        if fout:
                            fout.write(ln)
                    elif book in self.ayrilan:
                        changed = True
                        keep.append(0)
                        self._all_drop_toplam += 1
                        self._say("ayrilan", book, "vektor_kaydi", 1)
                    else:
                        keep.append(1)
                        if fout:
                            fout.write(ln)
            if fout:
                fout.close()
                fout = None
            if changed:
                self._degisti(path)
                if uygula:
                    replace_dayanikli(tmp, path)
                self._all_keep = keep
        finally:
            if fout:
                fout.close()
            if uygula and tmp and tmp.exists() and not changed:
                tmp.unlink()
        if self._all_drop_toplam:
            npy = self.space / "index" / "vector" / "_all.npy"
            if npy.is_file():
                self.ek["all_npy"] = _npy_satir_sec(npy, self._all_keep if self._all_keep is not None else keep,
                                                    uygula, self.log)
                if uygula:
                    self._degisti(npy)
            else:
                self.log("  uyarı: index/vector/_all.npy yok; vektör satırları çıkarılamayacak")

    # ------------------------------------------------------------------ #
    # 3) Graf jsonl dosyaları
    # ------------------------------------------------------------------ #
    def _graf(self, uygula: bool):
        logs = self.space / "outputs" / "logs"
        dosyalar = [
            ("graph_entities.jsonl", "varlik", "ent", False),
            ("graph_entities_clean.jsonl", "varlik", "ent_clean", False),
            ("graph_edges.jsonl", "iliski", "edge", False),
            ("graph_edges_clean.jsonl", "iliski", "edge_clean", True),
        ]
        for ad, tur, anahtar, idx_takip in dosyalar:
            path = logs / ad
            if not path.is_file():
                continue
            changed = False
            satirlar = []
            harita = {} if idx_takip else None
            yeni_idx = 0
            with open(path, encoding="utf-8", errors="replace", newline="") as f:
                for i, satir in enumerate(f):
                    m = _FILE_RX.match(satir)
                    book = m.group(1) if m else None
                    if book is None:
                        try:
                            o = json.loads(satir)
                            book = o.get("file") if isinstance(o, dict) else None
                        except Exception:
                            book = None
                    if isinstance(book, str) and book in self.esleme:
                        changed = True
                        eski_parca = f'"file": "{book}"'
                        yeni_parca = f'"file": "{self.esleme[book]}"'
                        if eski_parca in satir:
                            satir = satir.replace(eski_parca, yeni_parca, 1)
                        else:
                            o = json.loads(satir)
                            o["file"] = self.esleme[book]
                            satir = json.dumps(o, ensure_ascii=False) + "\n"
                        self._say("esleme", book, "graf_satiri", 1)
                        k = "varlik_rename" if tur == "varlik" else "iliski_rename"
                        self.ek[k][book] = self.ek[k].get(book, 0) + 1
                        satirlar.append(satir)
                        if idx_takip:
                            harita[i] = yeni_idx
                            yeni_idx += 1
                    elif isinstance(book, str) and book in self.ayrilan:
                        changed = True
                        self._say("ayrilan", book, "graf_satiri", 1)
                        k = "varlik_drop" if tur == "varlik" else "iliski_drop"
                        self.ek[k][book] = self.ek[k].get(book, 0) + 1
                        self._graph_drop[anahtar] += 1
                    else:
                        satirlar.append(satir)
                        if idx_takip:
                            harita[i] = yeni_idx
                            yeni_idx += 1
            if idx_takip:
                self._edge_map = harita if self._graph_drop["edge_clean"] > 0 else None
            if changed:
                self._degisti(path)
                if uygula:
                    self._yaz_atomik(path, "".join(satirlar).encode("utf-8"))

    # ------------------------------------------------------------------ #
    # 4) index/edge_pages.tsv (edge_idx = graph_edges_clean.jsonl fiziksel satır sırası)
    # ------------------------------------------------------------------ #
    def _edge_pages(self, uygula: bool):
        path = self.space / "index" / "edge_pages.tsv"
        if not path.is_file():
            return
        changed = False
        out = []
        emap = self._edge_map
        with open(path, encoding="utf-8", errors="replace", newline="") as f:
            for i, satir in enumerate(f):
                if i == 0 and satir.startswith("edge_idx"):
                    out.append(satir)
                    continue
                govde = satir.rstrip("\r\n")
                parca = govde.split("\t")
                if len(parca) < 2:
                    out.append(satir)
                    continue
                try:
                    idx = int(parca[0])
                except ValueError:
                    out.append(satir)
                    continue
                book = parca[1]
                if book in self.ayrilan:
                    changed = True
                    self._say("ayrilan", book, "edge_pages", 1)
                    self.ek["edge_pages_silinen"] += 1
                    continue
                if emap is not None and idx not in emap:
                    changed = True
                    self.ek["edge_pages_silinen"] += 1
                    continue
                yeni_idx = emap.get(idx, idx) if emap is not None else idx
                yeni_book = self.esleme.get(book, book)
                if yeni_book != book or yeni_idx != idx:
                    changed = True
                    if yeni_book != book:
                        self._say("esleme", book, "edge_pages", 1)
                    if yeni_idx != idx:
                        self.ek["edge_pages_yeniden"] += 1
                    parca[0], parca[1] = str(yeni_idx), yeni_book
                    out.append("\t".join(parca) + "\n")
                else:
                    out.append(satir)
        if changed:
            self._degisti(path)
            if uygula:
                self._yaz_atomik(path, "".join(out).encode("utf-8"))

    # ------------------------------------------------------------------ #
    # 5) index/entity_index.tsv
    # ------------------------------------------------------------------ #
    def _entity_index(self, uygula: bool):
        path = self.space / "index" / "entity_index.tsv"
        if not path.is_file():
            return
        changed = False
        out = []
        with open(path, encoding="utf-8", errors="replace", newline="") as f:
            for i, satir in enumerate(f):
                if i == 0 and satir.startswith("name\t"):
                    out.append(satir)
                    continue
                govde = satir.rstrip("\r\n")
                parca = govde.split("\t")
                if len(parca) < 5:
                    out.append(satir)
                    continue
                name, typ, degree, books_s = parca[0], parca[1], parca[2], parca[3]
                desc = "\t".join(parca[4:])
                tokens = [b.strip() for b in books_s.split(",") if b.strip()]
                hit_r = [t for t in tokens if t in self.esleme]
                hit_a = [t for t in tokens if t in self.ayrilan]
                if not hit_r and not hit_a:
                    out.append(satir)
                    continue
                changed = True
                yeni_tokens = []
                for t in tokens:
                    if t in self.ayrilan:
                        continue
                    yt = self.esleme.get(t, t)
                    if yt not in yeni_tokens:
                        yeni_tokens.append(yt)
                for t in set(hit_r):
                    self._say("esleme", t, "entity_index", 1)
                for t in set(hit_a):
                    self._say("ayrilan", t, "entity_index", 1)
                if not yeni_tokens:
                    self.ek["entity_index_silinen"] += 1
                    continue
                yeni_desc = self._rename_rx.sub(lambda m: self.esleme[m.group(1)], desc) if self._rename_rx else desc
                out.append("\t".join([name, typ, degree, ", ".join(yeni_tokens), yeni_desc]) + "\n")
        if changed:
            self._degisti(path)
            if uygula:
                self._yaz_atomik(path, "".join(out).encode("utf-8"))

    # ------------------------------------------------------------------ #
    # 6) index/toc.jsonl
    # ------------------------------------------------------------------ #
    def _toc(self, uygula: bool):
        path = self.space / "index" / "toc.jsonl"
        if not path.is_file():
            return
        changed = False
        out = []
        with open(path, encoding="utf-8", errors="replace", newline="") as f:
            for satir in f:
                if not satir.strip():
                    out.append(satir)
                    continue
                try:
                    o = json.loads(satir)
                except Exception:
                    out.append(satir)
                    continue
                if not isinstance(o, dict):
                    out.append(satir)
                    continue
                book = o.get("book")
                if book in self.ayrilan:
                    changed = True
                    self._say("ayrilan", book, "toc", 1)
                    self.ek["toc_silinen"] += 1
                    continue
                if book in self.esleme:
                    changed = True
                    yeni = self.esleme[book]
                    o["book"] = yeni
                    if o.get("title") == book:
                        o["title"] = yeni
                    self._say("esleme", book, "toc", 1)
                    out.append(json.dumps(o, ensure_ascii=False) + "\n")
                else:
                    out.append(satir)
        if changed:
            self._degisti(path)
            if uygula:
                self._yaz_atomik(path, "".join(out).encode("utf-8"))

    # ------------------------------------------------------------------ #
    # 7) index/fact_cards/cards.jsonl (+ cards.npy) ve cards.pages.tsv
    # ------------------------------------------------------------------ #
    def _cards(self, uygula: bool):
        fc = self.space / "index" / "fact_cards"
        path = fc / "cards.jsonl"
        if not path.is_file():
            return
        keep = bytearray()
        changed = False
        tmp = path.with_name(path.name + f".tmp_tasima_{os.getpid()}") if uygula else None
        fout = open(tmp, "wb") if uygula else None
        try:
            with open(path, "rb") as f:
                for ln in f:
                    m = _BOOKS_RX.search(ln)
                    if not m:
                        keep.append(1)
                        if fout:
                            fout.write(ln)
                        continue
                    tokens = [t.strip() for t in m.group(1).decode("utf-8", "replace").split(",") if t.strip()]
                    hit_r = [t for t in tokens if t in self.esleme]
                    hit_a = [t for t in tokens if t in self.ayrilan]
                    if not hit_r and not hit_a:
                        keep.append(1)
                        if fout:
                            fout.write(ln)
                        continue
                    changed = True
                    yeni_tokens = []
                    for t in tokens:
                        if t in self.ayrilan:
                            continue
                        yt = self.esleme.get(t, t)
                        if yt not in yeni_tokens:
                            yeni_tokens.append(yt)
                    for t in set(hit_r):
                        self._say("esleme", t, "kart", 1)
                    for t in set(hit_a):
                        self._say("ayrilan", t, "kart", 1)
                    if not yeni_tokens:
                        keep.append(0)
                        self._cards_drop_toplam += 1
                        self.ek["kart_silinen"] += 1
                        continue
                    try:
                        o = json.loads(ln)
                    except Exception:
                        o = None
                    if isinstance(o, dict) and "books" in o:
                        o["books"] = ", ".join(yeni_tokens)
                        ln = (json.dumps(o, ensure_ascii=False) + "\n").encode("utf-8")
                    keep.append(1)
                    if fout:
                        fout.write(ln)
            if fout:
                fout.close()
                fout = None
            if changed:
                self._degisti(path)
                if uygula:
                    replace_dayanikli(tmp, path)
                self._cards_keep = keep
        finally:
            if fout:
                fout.close()
            if uygula and tmp and tmp.exists() and not changed:
                tmp.unlink()
        if self._cards_drop_toplam:
            npy = fc / "cards.npy"
            if npy.is_file():
                self.ek["cards_npy"] = _npy_satir_sec(
                    npy, self._cards_keep if self._cards_keep is not None else keep, uygula, self.log)
                if uygula:
                    self._degisti(npy)
            else:
                self.log("  uyarı: index/fact_cards/cards.npy yok; kart vektör satırları çıkarılamayacak")

    def _cards_pages(self, uygula: bool):
        path = self.space / "index" / "fact_cards" / "cards.pages.tsv"
        if not path.is_file():
            return
        changed = False
        out = []
        with open(path, encoding="utf-8", errors="replace", newline="") as f:
            for i, satir in enumerate(f):
                if i == 0 and satir.startswith("name\t"):
                    out.append(satir)
                    continue
                govde = satir.rstrip("\r\n")
                parca = govde.split("\t")
                if len(parca) < 3:
                    out.append(satir)
                    continue
                entries = parca[2].split(",")
                hit = False
                for e in entries:
                    book = e.rsplit(":", 1)[0] if ":" in e else e
                    if book in self.esleme or book in self.ayrilan:
                        hit = True
                        break
                if not hit:
                    out.append(satir)
                    continue
                changed = True
                yeni = []
                for e in entries:
                    if ":" in e:
                        book, pg = e.rsplit(":", 1)
                        ek = ":" + pg
                    else:
                        book, ek = e, ""
                    if book in self.ayrilan:
                        self._say("ayrilan", book, "kart_sayfa", 1)
                        continue
                    if book in self.esleme:
                        self._say("esleme", book, "kart_sayfa", 1)
                        book = self.esleme[book]
                    yeni.append(book + ek)
                if not yeni:
                    self.ek["cards_pages_silinen"] += 1
                    continue
                out.append("\t".join(parca[:2] + [",".join(yeni)]) + "\n")
        if changed:
            self._degisti(path)
            if uygula:
                self._yaz_atomik(path, "".join(out).encode("utf-8"))

    # ------------------------------------------------------------------ #
    # 8) manifest.json + index/space_map.json
    # ------------------------------------------------------------------ #
    def _json_paket(self, uygula: bool):
        for rel, varsayilan_girinti in (("manifest.json", 2), ("index/space_map.json", 1)):
            path = self.space / rel
            if not path.is_file():
                continue
            ham = path.read_text(encoding="utf-8", errors="replace")
            try:
                obj = json.loads(ham)
            except Exception:
                self.log(f"  uyarı: {rel} JSON okunamadı, atlandı")
                continue
            if not isinstance(obj, dict):
                continue
            changed = False
            books = obj.get("books")
            if isinstance(books, list):
                yeni = []
                for e in books:
                    if isinstance(e, dict):
                        s = e.get("slug")
                        if s in self.ayrilan:
                            changed = True
                            continue
                        if s in self.esleme:
                            changed = True
                            e["slug"] = self.esleme[s]
                    yeni.append(e)
                obj["books"] = yeni
            if not changed:
                continue
            c = obj.get("counts")
            if isinstance(c, dict):
                if isinstance(books, list):
                    c["books"] = len(obj["books"])
                c["chunks"] = max(0, int(c.get("chunks") or 0) - self._all_drop_toplam)
                c["entities"] = max(0, int(c.get("entities") or 0) - self._graph_drop["ent_clean"])
                c["relations"] = max(0, int(c.get("relations") or 0) - self._graph_drop["edge_clean"])
                c["cards"] = max(0, int(c.get("cards") or 0) - self._cards_drop_toplam)
            kinds = obj.get("kinds")
            if isinstance(kinds, dict) and isinstance(obj.get("books"), list):
                say = {}
                for e in obj["books"]:
                    if isinstance(e, dict) and e.get("kind"):
                        say[e["kind"]] = say.get(e["kind"], 0) + 1
                for k in list(kinds.keys()):
                    if k in say:
                        kinds[k] = say[k]
            if rel == "index/space_map.json":
                te = obj.get("top_entities")
                if isinstance(te, list):
                    yeni_te = []
                    for e in te:
                        if isinstance(e, dict) and isinstance(e.get("books"), list):
                            yb = []
                            for b in e["books"]:
                                if b in self.ayrilan:
                                    continue
                                nb = self.esleme.get(b, b)
                                if nb not in yb:
                                    yb.append(nb)
                            if not yb:
                                continue
                            e["books"] = yb
                        yeni_te.append(e)
                    obj["top_entities"] = yeni_te
                toc = obj.get("toc")
                if isinstance(toc, dict) and isinstance(toc.get("books_with_sections"), list):
                    yb = []
                    for b in toc["books_with_sections"]:
                        if b in self.ayrilan:
                            continue
                        nb = self.esleme.get(b, b)
                        if nb not in yb:
                            yb.append(nb)
                    toc["books_with_sections"] = yb
                    if isinstance(toc.get("rows"), int):
                        toc["rows"] = max(0, toc["rows"] - self.ek["toc_silinen"])
                ei = obj.get("entity_index")
                if isinstance(ei, dict) and isinstance(ei.get("rows"), int):
                    ei["rows"] = max(0, ei["rows"] - self.ek["entity_index_silinen"])
            notlar = obj.get("notes")
            if isinstance(notlar, list):
                notlar.append(
                    "kimlik_tasima: eser slug'ları taşındı, ayrılan eserler çıkarıldı "
                    f"({datetime.now().strftime('%Y-%m-%d %H:%M')}); sayım/notlar için space_pack.py yeniden çalıştırılmalı.")
            girinti = varsayilan_girinti
            try:
                orij = json.loads(ham)
                for aday in (varsayilan_girinti, 2, 1, 4):
                    if json.dumps(orij, ensure_ascii=False, indent=aday) + "\n" == ham:
                        girinti = aday
                        break
            except Exception:
                pass
            yeni_metin = json.dumps(obj, ensure_ascii=False, indent=girinti) + "\n"
            self._degisti(path)
            if uygula:
                self._yaz_atomik(path, yeni_metin.encode("utf-8"))

    # ------------------------------------------------------------------ #
    # 9) Metin dosyaları: SPACE_GUIDE, outputs/testler/*.md, outputs/logs/*.csv, manifest.yaml
    # ------------------------------------------------------------------ #
    def _metin_isle(self, path: Path, kind: str, uygula: bool):
        try:
            ham = path.read_text(encoding="utf-8", errors="replace")
        except Exception:
            return
        if self._rename_rx:
            sayac = {}

            def _rep(m):
                old = m.group(1)
                sayac[old] = sayac.get(old, 0) + 1
                return self.esleme[old]

            yeni = self._rename_rx.sub(_rep, ham)
            if sayac:
                for old, n in sayac.items():
                    self._say("esleme", old, kind, n)
                self._degisti(path)
                if uygula:
                    self._yaz_atomik(path, yeni.encode("utf-8"))
        if self._ayrilan_rx and kind in ("testler_md", "csv"):
            for m in self._ayrilan_rx.finditer(ham):
                sl = m.group(1)
                self.ek["ayrilan_metin"][sl] = self.ek["ayrilan_metin"].get(sl, 0) + 1

    def _metin_dosyalari(self, uygula: bool):
        sp = self.space
        adaylar = []
        for rel, kind in (("SPACE_GUIDE.md", "metin"), ("sources/manifest.yaml", "metin")):
            p = sp / rel
            if p.is_file():
                adaylar.append((p, kind))
        td = sp / "outputs" / "testler"
        if td.is_dir():
            for p in sorted(td.glob("*.md")):
                if p.is_file():
                    adaylar.append((p, "testler_md"))
        ld = sp / "outputs" / "logs"
        if ld.is_dir():
            for p in sorted(ld.glob("*.csv")):
                if p.is_file() and not p.name.startswith("_"):
                    adaylar.append((p, "csv"))
        for p, kind in adaylar:
            self._metin_isle(p, kind, uygula)

    # ------------------------------------------------------------------ #
    # 10) eval/questions.yaml
    # ------------------------------------------------------------------ #
    def _eval(self, uygula: bool):
        path = self.space / "eval" / "questions.yaml"
        if not path.is_file():
            return
        ham = path.read_text(encoding="utf-8", errors="replace")
        if self._rename_rx:
            sayac = {}

            def _rep(m):
                old = m.group(1)
                sayac[old] = sayac.get(old, 0) + 1
                return self.esleme[old]

            yeni = self._rename_rx.sub(_rep, ham)
            if sayac:
                for old, n in sayac.items():
                    self._say("esleme", old, "eval", n)
                self._degisti(path)
                if uygula:
                    self._yaz_atomik(path, yeni.encode("utf-8"))
        if self._ayrilan_rx:
            try:
                import yaml
                sorular = yaml.safe_load(ham) or []
            except Exception:
                sorular = []
            if isinstance(sorular, list):
                for s in sorular:
                    if not isinstance(s, dict):
                        continue
                    for alan in ("kaynak_eser", "kaynak_yer", "dogrulama", "beklenen_kisa", "soru"):
                        deger = s.get(alan)
                        if not isinstance(deger, str):
                            continue
                        for m in self._ayrilan_rx.finditer(deger):
                            self.ek["eval_ayrilan"].append({"id": s.get("id"), "alan": alan, "slug": m.group(1)})

    # ------------------------------------------------------------------ #
    # Tüm tarama / uygulama
    # ------------------------------------------------------------------ #
    def tara(self, uygula: bool = False):
        self._dosya_vektor(uygula)
        self._all_meta(uygula)
        self._graf(uygula)
        self._edge_pages(uygula)
        self._entity_index(uygula)
        self._toc(uygula)
        self._cards(uygula)
        self._cards_pages(uygula)
        self._json_paket(uygula)
        self._metin_dosyalari(uygula)
        self._eval(uygula)
        return self

    def degisiklik_var_mi(self) -> bool:
        if self.ek["degisen"] or self.ek["hareketler"]:
            return True
        return any(any(s.values()) for s in self.sayac.values())

    # ------------------------------------------------------------------ #
    # Rapor
    # ------------------------------------------------------------------ #
    def rapor_satirlari(self):
        satirlar = []
        for old, new in self.esleme.items():
            s = self.sayac[("esleme", old)]
            if old in self.ek["atlanan"] and not any(s.values()):
                satirlar.append(f"  {old} → {new}: ATLANDI ({self.ek['atlanan'][old]})")
                continue
            satirlar.append(
                f"  {old} → {new}: {s['dosya_adi']} dosya adı, {s['vektor_kaydi']} vektör kaydı, "
                f"{s['graf_satiri']} graf satırı, {s['kart']} kart (+{s['kart_sayfa']} kart-sayfa), "
                f"{s['toc']} toc, {s['edge_pages']} edge_pages, {s['entity_index']} entity_index, "
                f"{s['eval']} eval, {s['testler_md']} test-md, {s['csv']} csv, {s['metin']} metin")
        for slug, gerekce in self.ayrilan.items():
            s = self.sayac[("ayrilan", slug)]
            if slug in self.ek["atlanan"] and not any(s.values()):
                satirlar.append(f"  {slug} → AYRILAN: ATLANDI ({self.ek['atlanan'][slug]})")
                continue
            satirlar.append(
                f"  {slug} → AYRILAN ({gerekce}): {s['dosya']} dosya, {s['vektor_kaydi']} vektör kaydı, "
                f"{s['graf_satiri']} graf satırı, {s['kart']} kart (+{s['kart_sayfa']} kart-sayfa), "
                f"{s['toc']} toc, {s['edge_pages']} edge_pages, {s['entity_index']} entity_index")
        for z in self.ek["zaten"]:
            if z not in " ".join(satirlar):
                satirlar.append(f"  {z}")
        return satirlar

    def toplamlar(self):
        t = {"dosya_adi": 0, "vektor_kaydi": 0, "graf_satiri": 0, "kart": 0, "kart_sayfa": 0,
             "toc": 0, "edge_pages": 0, "entity_index": 0, "eval": 0, "testler_md": 0,
             "csv": 0, "metin": 0, "ayrilan_dosya": 0}
        for (tur, _sl), s in self.sayac.items():
            if tur == "esleme":
                for k in t:
                    if k in s:
                        t[k] += s[k]
            else:
                t["vektor_kaydi"] += s.get("vektor_kaydi", 0)
                t["graf_satiri"] += s.get("graf_satiri", 0)
                t["kart"] += s.get("kart", 0)
                t["kart_sayfa"] += s.get("kart_sayfa", 0)
                t["toc"] += s.get("toc", 0)
                t["edge_pages"] += s.get("edge_pages", 0)
                t["entity_index"] += s.get("entity_index", 0)
                t["ayrilan_dosya"] += s.get("dosya", 0)
        return t


# --------------------------------------------------------------------------- #
# Eşleme / ayrılan kaynaklarını birleştir
# --------------------------------------------------------------------------- #
def _esleme_oku(path):
    veri = json.loads(Path(path).read_text(encoding="utf-8"))
    if isinstance(veri, dict) and "esleme" in veri and isinstance(veri["esleme"], dict):
        veri = veri["esleme"]
    out = {}
    if isinstance(veri, dict):
        for k, v in veri.items():
            out[str(k)] = str(v)
    elif isinstance(veri, list):
        for r in veri:
            if isinstance(r, dict):
                eski = r.get("eski") or r.get("eski_slug") or r.get("old")
                yeni = r.get("yeni") or r.get("yeni_slug") or r.get("new")
                if eski and yeni:
                    out[str(eski)] = str(yeni)
    return out


def _ayrilan_dosya_oku(path):
    veri = json.loads(Path(path).read_text(encoding="utf-8"))
    out = {}
    if isinstance(veri, dict):
        for k, v in veri.items():
            if isinstance(v, dict):
                out[str(k)] = str(v.get("gerekce") or v.get("neden") or "")
            else:
                out[str(k)] = str(v or "")
    elif isinstance(veri, list):
        for r in veri:
            if isinstance(r, str):
                out[r] = ""
            elif isinstance(r, dict):
                sl = r.get("slug") or r.get("eski_slug")
                if sl:
                    out[str(sl)] = str(r.get("gerekce") or r.get("neden") or "")
    return out


def kaynaklari_coz(space, esleme_dosya=None, kimlikler_dosya=None,
                   ayrilan_liste=None, ayrilan_dosya=None):
    """(esleme, ayrilan, kaynaklar) döndürür."""
    space = Path(space)
    esleme, ayrilan, kaynak = {}, {}, {}
    if kimlikler_dosya:
        esleme = km.esleme_varsayilan()
        for k in esleme:
            kaynak[k] = "varsayilan"
        ayrilan = km.ayrilan_varsayilan()
        veri = json.loads(Path(kimlikler_dosya).read_text(encoding="utf-8"))
        eserler = veri.get("eserler") or {}
        for sl, gr in (veri.get("ayrilan") or {}).items():
            if sl in eserler or (space / "cleaned" / sl).exists():
                if sl not in esleme:
                    ayrilan.setdefault(sl, str(gr or "kimlikler.json: ayrilan"))
        for sl, rec in eserler.items():
            if isinstance(rec, dict) and rec.get("durum") == "reddedildi":
                if sl not in esleme and (space / "cleaned" / sl).exists():
                    ayrilan.setdefault(sl, "kimlikler.json: durum=reddedildi")
        sha_map = {}
        for sl, rec in eserler.items():
            if isinstance(rec, dict) and rec.get("sha256"):
                sha_map[rec["sha256"]] = sl
        cdir = space / "cleaned"
        if cdir.is_dir() and sha_map:
            for d in sorted(cdir.iterdir()):
                sl = d.name
                if not d.is_dir() or sl in esleme or sl in ayrilan:
                    continue
                raw = None
                for p in sorted((space / "sources" / "raw").glob(sl + ".*")) if (space / "sources" / "raw").is_dir() else []:
                    if p.is_file():
                        raw = p
                        break
                if raw is None:
                    continue
                hedef = sha_map.get(km.sha256_file(raw))
                if hedef and hedef != sl:
                    esleme[sl] = hedef
                    kaynak[sl] = "kimlikler(sha256)"
    elif esleme_dosya:
        esleme = _esleme_oku(esleme_dosya)
        for k in esleme:
            kaynak[k] = "--esleme"
    else:
        esleme = km.esleme_varsayilan()
        for k in esleme:
            kaynak[k] = "varsayilan"

    if ayrilan_liste is not None or ayrilan_dosya is not None:
        ayrilan = {}
        if ayrilan_liste:
            varsayilan = km.ayrilan_varsayilan()
            for sl in [x.strip() for x in ayrilan_liste.split(",") if x.strip()]:
                ayrilan[sl] = varsayilan.get(sl) or "kullanıcı listesi (--ayrilan)"
        if ayrilan_dosya:
            varsayilan = km.ayrilan_varsayilan()
            for sl, gr in _ayrilan_dosya_oku(ayrilan_dosya).items():
                ayrilan[sl] = gr or varsayilan.get(sl) or "kullanıcı dosyası (--ayrilan-dosya)"
    elif not esleme_dosya and not kimlikler_dosya:
        ayrilan = km.ayrilan_varsayilan()
    elif esleme_dosya and not kimlikler_dosya:
        ayrilan = {}
    return esleme, ayrilan, kaynak


def _dogrula(esleme, ayrilan):
    for old, new in esleme.items():
        if not km.slug_gecerli(old):
            raise ValueError(f"geçersiz eski slug: {old!r}")
        if not km.slug_gecerli(new):
            raise ValueError(f"geçersiz yeni slug: {new!r} ({old})")
        if old == new:
            raise ValueError(f"eski ve yeni slug aynı: {old}")
        if old in ayrilan:
            raise ValueError(f"slug hem eşlemede hem ayrılan listesinde: {old}")
    hedefler = list(esleme.values())
    if len(set(hedefler)) != len(hedefler):
        raise ValueError("aynı yeni slug iki eski slug'a hedeflenmiş")
    for sl in ayrilan:
        if not km.slug_gecerli(sl):
            raise ValueError(f"geçersiz ayrılan slug: {sl!r}")


# --------------------------------------------------------------------------- #
# Yedek + uygulama
# --------------------------------------------------------------------------- #
def _yedek_al(space: Path, plan: "Tasima", bak_dir: Path, log=print):
    """Değişecek dosyaları (içerik) ve taşınan küçük dosyaları _bak_tasima_<ts>/ altına yedekle."""
    bak_dir.mkdir(parents=True, exist_ok=True)
    yedeklenen = []
    for rel in sorted(plan.ek["degisen"]):
        src = space / rel
        if not src.is_file():
            continue
        hedef = bak_dir / rel
        hedef.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, hedef)
        yedeklenen.append(rel)
    for kaynak, _hedef_rel, tur in plan.ek["hareketler"]:
        src = space / kaynak
        if not src.exists():
            continue
        if tur == "ham":
            continue
        if tur == "dizin":
            if not kaynak.startswith("cleaned/"):
                continue  # figures/ gibi büyük görsel klasörlerinin yalnız taşıma kaydı tutulur
            for p in sorted(src.rglob("*")):
                if p.is_file():
                    rel = plan._rel(p)
                    hedef = bak_dir / "tasinan" / rel
                    hedef.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(p, hedef)
                    yedeklenen.append(rel)
            continue
        if tur == "vektor" and src.suffix.lower() == ".npy":
            continue
        hedef = bak_dir / "tasinan" / kaynak
        hedef.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, hedef)
        yedeklenen.append(kaynak)
    return yedeklenen


def calistir(space, esleme=None, ayrilan=None, uygula=False, bak_dizini=None,
             lexical_kur=True, log=print):
    """Taşımayı planla (uygula=False, kuru) veya uygula (uygula=True). Özet sözlüğü döndürür."""
    space = Path(space)
    if not space.is_dir():
        raise FileNotFoundError(f"petek yok: {space}")
    esleme = dict(esleme or {})
    ayrilan = dict(ayrilan or {})
    _dogrula(esleme, ayrilan)

    plan_on = Tasima(space, esleme, ayrilan, log=log)
    for old, new in esleme.items():
        ov, nv = plan_on.slug_var_mi(old), plan_on.slug_var_mi(new)
        if ov and nv:
            raise RuntimeError(f"çakışma: {old} ve {new} ikisi de petekte var (önce elle çözün)")
        if not ov and not nv:
            plan_on.ek["atlanan"][old] = "kaynak yok (eski ve yeni slug petekte yok)"
        elif not ov and nv:
            plan_on.ek["atlanan"][old] = "zaten taşınmış (yeni slug var)"
            plan_on.ek["zaten"].append(f"{old} → {new}: zaten taşınmış")
    for slug in ayrilan:
        y = plan_on._slug_yollari(slug)
        var = y["cleaned"].exists() or bool(y["raw"]) or y["figures"].exists() or bool(y["vector"])
        if not var:
            if (space / "sources" / "ayrilan" / slug).exists():
                plan_on.ek["atlanan"][slug] = "zaten ayrılmış (sources/ayrilan altında)"
                plan_on.ek["zaten"].append(f"{slug}: zaten ayrılmış")
            else:
                plan_on.ek["atlanan"][slug] = "kaynak yok (eser petekte yok)"
    plan_on.tara(uygula=False)

    for (_tur, sl), s in plan_on.sayac.items():
        if sl in plan_on.ek["atlanan"]:
            for k in s:
                s[k] = 0
    degisiklik = plan_on.degisiklik_var_mi()

    ozet = {"uygulandi": False, "degisiklik_var": degisiklik, "esleme": esleme, "ayrilan": ayrilan,
            "plan": plan_on, "bak_dir": None, "lexical": {}, "zaman": datetime.now().isoformat(timespec="seconds")}

    if not degisiklik:
        log("zaten uygulanmış / yapılacak değişiklik yok (idempotent).")
        for z in plan_on.ek["zaten"]:
            log(f"  {z}")
        return ozet

    if not uygula:
        log("KURU ÇALIŞMA — hiçbir dosya değiştirilmedi/taşınmadı (uygulamak için --uygula):")
        for s in plan_on.rapor_satirlari():
            log(s)
        t = plan_on.toplamlar()
        log(f"  TOPLAM: {t['dosya_adi']} dosya adı, {t['vektor_kaydi']} vektör kaydı, "
            f"{t['graf_satiri']} graf satırı, {t['kart']} kart, {t['toc']} toc, {t['edge_pages']} edge_pages, "
            f"{t['entity_index']} entity_index, {t['eval']} eval, {t['testler_md']} test-md, {t['csv']} csv")
        if plan_on.ek["kart_silinen"] or plan_on.ek["cards_pages_silinen"]:
            log(f"  silinecek: {plan_on.ek['kart_silinen']} kart satırı (cards.npy satırları dahil), "
                f"{plan_on.ek['cards_pages_silinen']} cards.pages satırı")
        if plan_on.ek["edge_pages_silinen"] or plan_on.ek["edge_pages_yeniden"]:
            log(f"  edge_pages: {plan_on.ek['edge_pages_silinen']} satır silinecek, "
                f"{plan_on.ek['edge_pages_yeniden']} satır yeniden numaralanacak")
        if plan_on.ek["all_npy"]:
            log(f"  _all.npy: {plan_on.ek['all_npy'].get('atilan')} vektör satırı çıkarılacak")
        if plan_on.ek["eval_ayrilan"]:
            log(f"  eval'de ayrılan referansı: {len(plan_on.ek['eval_ayrilan'])} (dokunulmaz, raporlanır)")
        if plan_on.ek["ayrilan_metin"]:
            log(f"  test/csv'de ayrılan adı geçen satır: {sum(plan_on.ek['ayrilan_metin'].values())} (dokunulmaz)")
        log("  lexical.sqlite: uygulamada yeniden kurulacak (lexical_indeks.kur)")
        return ozet

    # ---------------- UYGULA ----------------
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    bak = Path(bak_dizini) if bak_dizini else (space / "outputs" / "logs" / f"_bak_tasima_{ts}")
    if bak.exists():
        i = 2
        while (bak.parent / f"{bak.name}__{i}").exists():
            i += 1
        bak = bak.parent / f"{bak.name}__{i}"
    yedeklenen = _yedek_al(space, plan_on, bak, log=log)

    u = Tasima(space, esleme, ayrilan, log=log)
    for old in esleme:
        if old in plan_on.ek["atlanan"]:
            u.ek["atlanan"][old] = plan_on.ek["atlanan"][old]
    for slug in ayrilan:
        if slug in plan_on.ek["atlanan"]:
            u.ek["atlanan"][slug] = plan_on.ek["atlanan"][slug]
    u.tara(uygula=True)

    if lexical_kur:
        try:
            import lexical_indeks as li
            sonuc = li.kur(space, sessiz=True, zorla=True)
            u.ek["lexical"] = sonuc
            log(f"  lexical.sqlite yeniden kuruldu: {sonuc}")
        except Exception as e:
            u.ek["lexical"] = {"hata": f"{type(e).__name__}: {e}"}
            log(f"  uyarı: lexical.sqlite yeniden kurulamadı ({type(e).__name__}: {e}); "
                f"Ajan 4: python scripts/lexical_indeks.py {space} --zorla")

    kayit = {
        "zaman": datetime.now().isoformat(timespec="seconds"),
        "petek": str(space),
        "esleme": esleme,
        "ayrilan": ayrilan,
        "sayim": {f"{tur}:{sl}": s for (tur, sl), s in u.sayac.items() if any(s.values())},
        "ek": {k: v for k, v in u.ek.items() if k not in ("degisen", "hareketler", "kaydedilen_ham")},
        "tasinan": [[a, b, t] for a, b, t in u.ek["hareketler"]],
        "yedeklenen": yedeklenen,
        "kaydedilen_ham": u.ek["kaydedilen_ham"],
        "not": "Geri almak için: yedeklenen dosyaları bu klasörden peteğe kopyalayın, TASIMA.json "
               "içindeki tasinan listesini ters yönde uygulayın, ayrılan klasörleri eski yerlerine "
               "taşıyın ve lexical.sqlite'ı yeniden kurun.",
    }
    try:
        (bak / "TASIMA.json").write_text(json.dumps(kayit, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    except Exception as e:
        log(f"  uyarı: TASIMA.json yazılamadı: {e}")

    ozet.update({"uygulandi": True, "bak_dir": str(bak), "lexical": u.ek["lexical"], "uygulama": u})
    log("UYGULANDI:")
    for s in u.rapor_satirlari():
        log(s)
    t = u.toplamlar()
    log(f"  TOPLAM: {t['dosya_adi']} dosya adı, {t['vektor_kaydi']} vektör kaydı, "
        f"{t['graf_satiri']} graf satırı, {t['kart']} kart, {t['toc']} toc, {t['edge_pages']} edge_pages, "
        f"{t['entity_index']} entity_index, {t['eval']} eval; ayrılan dosya: {t['ayrilan_dosya']}")
    log(f"  yedek: {bak} ({len(yedeklenen)} dosya)")
    return ozet


def main(argv=None):
    ap = argparse.ArgumentParser(
        prog="kimlik_tasi.py",
        description="KOVAN eser slug taşıma aracı (varsayılan KURU çalışma; uygulamak için --uygula).")
    ap.add_argument("petek", help="petek kökü (ör. D:\\kovan\\spaces\\aero-control)")
    ap.add_argument("--esleme", default=None, help="{eski: yeni} JSON eşlemesi (gömülü yerine)")
    ap.add_argument("--kimlikler", default=None, help="kimlikler.json (sha256 + ayrılan tespiti)")
    ap.add_argument("--ayrilan", default=None, help="virgülle ayrılan eski slug listesi")
    ap.add_argument("--ayrilan-dosya", default=None, help="ayrılan gerekçeleri JSON'u ({slug: gerekce} veya liste)")
    ap.add_argument("--bak-dizini", default=None,
                    help="yedek klasörü (varsayılan <petek>/outputs/logs/_bak_tasima_<ts>)")
    ap.add_argument("--uygula", action="store_true", help="değişiklikleri gerçekten uygula (yedek + lexical)")
    ap.add_argument("--lexical-yok", action="store_true", help="uygulamada lexical.sqlite'ı yeniden kurma")
    ap.add_argument("--rapor", default=None, help="rapor metnini bu dosyaya da yaz")
    a = ap.parse_args(argv)

    esleme, ayrilan, _kaynak = kaynaklari_coz(
        a.petek, esleme_dosya=a.esleme, kimlikler_dosya=a.kimlikler,
        ayrilan_liste=a.ayrilan, ayrilan_dosya=a.ayrilan_dosya)

    satirlar = []

    def log(msg=""):
        satirlar.append(str(msg))
        print(msg, flush=True)

    try:
        calistir(a.petek, esleme=esleme, ayrilan=ayrilan, uygula=a.uygula,
                 bak_dizini=a.bak_dizini, lexical_kur=not a.lexical_yok, log=log)
    except Exception as e:
        log(f"HATA: {type(e).__name__}: {e}")
        return 2
    if a.rapor:
        p = Path(a.rapor)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("\n".join(satirlar) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())

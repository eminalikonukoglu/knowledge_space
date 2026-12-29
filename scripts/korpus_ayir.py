# -*- coding: utf-8 -*-
"""Karışmış bir peteği eser listesine göre ayrı korpuslara böler (kaynak petek DEĞİŞMEZ).

Çıktı klasöründe her grup için yeni petek, kalan eserler için kaynağın adıyla küçülmüş bir kopya kurulur.
Metin, vektör, ham graf ve çıkarım durumu eser eser taşınır; birleşik katmanlar (_all, temiz graf, kartlar,
lexical, manifest) sonra öğütücüyle yeniden üretilir:
  python kovan_grind.py --space <çıktı>/<slug> --once --stages vector,norm,cards,pack

Kullanım: python korpus_ayir.py --space <petek> --liste gruplar.json --cikti <klasör>
  gruplar.json: {"<slug>": {"baslik": "...", "eserler": ["<eser-slug>", ...]}}
"""
import argparse
import json
import os
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import yeni_petek as yp

GRAF = ("graph_entities.jsonl", "graph_edges.jsonl")
VEKTOR_EK = (".npy", ".meta.jsonl", ".stamp.json")


def _json(p, yedek):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return yedek


def _yaz(p, nesne):
    Path(p).write_text(json.dumps(nesne, ensure_ascii=False, indent=1), encoding="utf-8")


def _bagla(src: Path, dst: Path):
    """Büyük, değişmeyen dosya: sabit bağ (olmazsa kopya)."""
    dst.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.link(src, dst)
    except OSError:
        shutil.copy2(src, dst)


def _eser_hashleri(space: Path, eserler) -> set:
    import batch_extract as be
    out = set()
    for s in eserler:
        for md in sorted((space / "cleaned" / s).glob("*.md")):
            out |= be.chunk_hashleri(be.chunk_file(md))
    return out


def _eser_tasi(space: Path, hedef: Path, eserler):
    for s in eserler:
        shutil.copytree(space / "cleaned" / s, hedef / "cleaned" / s, dirs_exist_ok=True)
        for ek in VEKTOR_EK:
            p = space / "index" / "vector" / (s + ek)
            if p.is_file():
                shutil.copy2(p, hedef / "index" / "vector" / p.name)
        fig = space / "sources" / "figures" / s
        if fig.is_dir():
            for f in fig.rglob("*"):
                if f.is_file():
                    _bagla(f, hedef / "sources" / "figures" / s / f.relative_to(fig))


def ayir(space, gruplar: dict, cikti) -> dict:
    space, cikti = Path(space), Path(cikti)
    tum = {d.name for d in (space / "cleaned").iterdir() if d.is_dir()}
    sahip = {}
    for ad, g in gruplar.items():
        if ad == space.name:
            raise ValueError(f"grup adı kaynak petekle aynı: {ad}")
        for s in g["eserler"]:
            if s not in tum:
                raise ValueError(f"eser kaynakta yok: {s}")
            if s in sahip:
                raise ValueError(f"eser iki grupta: {s}")
            sahip[s] = ad
    hedefler = {ad: cikti / ad for ad in [space.name, *gruplar]}
    for h in hedefler.values():
        if h.exists():
            raise ValueError(f"zaten var: {h}")
    kalan = sorted(tum - set(sahip))
    if not kalan:
        raise ValueError("kaynak petekte eser kalmıyor")

    for ad, g in gruplar.items():
        yp.olustur(ad, cikti, baslik=g.get("baslik"))
        # Ham graf kaynağın ontolojisiyle çıkarıldı; aynı şema olmazsa ilişkiler "ontoloji dışı" sayılıp atılır.
        if (space / "ontology.yaml").is_file():
            shutil.copy2(space / "ontology.yaml", hedefler[ad] / "ontology.yaml")
    ana = hedefler[space.name]
    for alt in ("cleaned", "index/vector", "index/fact_cards", "outputs/logs", "outputs/testler", "sources/raw", "inbox"):
        (ana / alt).mkdir(parents=True, exist_ok=True)
    for p in space.iterdir():
        if p.is_file():
            shutil.copy2(p, ana / p.name)
    if (space / "eval").is_dir():
        shutil.copytree(space / "eval", ana / "eval", dirs_exist_ok=True)
    for ad in ("graph_karantina_hashler.json",):
        if (space / "outputs" / "logs" / ad).is_file():
            shutil.copy2(space / "outputs" / "logs" / ad, ana / "outputs" / "logs" / ad)

    grup_eser = {space.name: kalan, **{ad: list(g["eserler"]) for ad, g in gruplar.items()}}
    for ad, es in grup_eser.items():
        _eser_tasi(space, hedefler[ad], es)

    # ham kaynak dosyaları: adı eser slug'ı olanlar; eşleşmeyen dosya kaynak petekte kalır
    raw = space / "sources" / "raw"
    if raw.is_dir():
        for f in raw.iterdir():
            if f.is_file():
                _bagla(f, hedefler[sahip.get(f.stem, space.name)] / "sources" / "raw" / f.name)

    # kimlikler
    kim = _json(space / "kimlikler.json", None)
    if isinstance(kim, dict) and isinstance(kim.get("eserler"), dict):
        for ad, h in hedefler.items():
            _yaz(h / "kimlikler.json", {**kim, "ayrilan": kim.get("ayrilan") if ad == space.name else {},
                                        "eserler": {s: v for s, v in kim["eserler"].items()
                                                    if sahip.get(s, space.name) == ad}})

    # ham graf: her satır "file" alanındaki esere gider; çözülemeyen satır kaynakta kalır
    logs, say = space / "outputs" / "logs", {ad: {} for ad in hedefler}
    for dosya in GRAF:
        if not (logs / dosya).is_file():
            continue
        cikis = {ad: open(h / "outputs" / "logs" / dosya, "wb") for ad, h in hedefler.items()}
        try:
            with open(logs / dosya, "rb") as f:
                for satir in f:
                    try:
                        ad = sahip.get(json.loads(satir).get("file"), space.name)
                    except (ValueError, AttributeError):
                        ad = space.name
                    cikis[ad].write(satir)
                    say[ad][dosya] = say[ad].get(dosya, 0) + 1
        finally:
            for c in cikis.values():
                c.close()

    durum = _json(logs / "extract_state.json", None)
    if isinstance(durum, dict):
        kalan_h = _eser_hashleri(space, kalan)
        tasinan = set()
        for ad, g in gruplar.items():
            h = _eser_hashleri(space, g["eserler"])
            tasinan |= h
            _yaz(hedefler[ad] / "outputs" / "logs" / "extract_state.json", {k: v for k, v in durum.items() if k in h})
        _yaz(ana / "outputs" / "logs" / "extract_state.json",
             {k: v for k, v in durum.items() if k not in tasinan or k in kalan_h})

    # eski kartlar tohum olarak konur: build_fact_cards metni aynı kalanların vektörünü yeniden kullanır
    for ad, h in hedefler.items():
        (h / "index" / "fact_cards").mkdir(parents=True, exist_ok=True)
        for dosya in ("cards.jsonl", "cards.npy"):
            p = space / "index" / "fact_cards" / dosya
            if p.is_file():
                shutil.copy2(p, h / "index" / "fact_cards" / dosya)
        # taban çizgisi boş: öğütücü kartları mutlaka yeniden üretsin
        _yaz(h / "outputs" / "logs" / "grind_state.json", {"cards": {"books": [], "hashes": {}}})
    return {ad: {"eser": len(es), **say[ad]} for ad, es in grup_eser.items()}


def main(argv=None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    ap = argparse.ArgumentParser(description="Karışmış peteği ayrı korpuslara böler (kaynak değişmez)")
    ap.add_argument("--space", required=True)
    ap.add_argument("--liste", required=True, help='{"slug": {"baslik": "...", "eserler": [...]}}')
    ap.add_argument("--cikti", required=True, help="yeni peteklerin kurulacağı klasör")
    a = ap.parse_args(argv)
    try:
        r = ayir(a.space, json.loads(Path(a.liste).read_text(encoding="utf-8")), a.cikti)
    except (ValueError, KeyError) as e:
        print(f"HATA: {e}", file=sys.stderr)
        return 2
    print(json.dumps(r, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

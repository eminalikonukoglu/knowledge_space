"""KOVAN — meta onarımı (6. tur, P0-1): 500-kar kırpılmış vektör meta'sını yeniden gömmeden onarır.

Ne yapar:
  1. cleaned/<slug>/<slug>.md -> build_vector_index.chunk_book(md) ile TAM METİNLİ chunk'ları üretir.
  2. <slug>.npy satır sayısı == chunk sayısı ise (ve varsa eski stamp md_sha1'i ile çelişmiyorsa)
     <slug>.meta.jsonl dosyasını v2 şemasıyla (tam metin + kind/loc/symbol...) yeniden yazar ve
     <slug>.stamp.json tazelik damgasını üretir. npy dosyasına DOKUNMAZ (vektörler zaten tam
     chunk'tan üretilmişti). Eşit değilse kitaba dokunmaz, "yeniden_gomme_gerekli" listesine ekler.
  3. index/vector/_all.meta.jsonl + _all.npy dosyalarını kitap sırasıyla, tam-metin sha1 dedupe
     maskesiyle (aynı maske hem meta satırlarına hem npy satırlarına) atomik yeniden kurar.
     Onarılamayan ama eski meta'sı kendi npy'siyle hizalı olan kitap eski satırlarıyla _all'da
     kalır; hizası doğrulanamayan (bozuk/eksik meta) kitap _all dışına çıkar ve raporlanır.
     Eski 500-kar dedupe'u tam metinle farklı kopya sayısı verebilir; rapor öncesi/sonrası satır
     sayılarını gösterir.
  4. Yazmadan önce (kuru koşu değilse) mevcut per-kitap *.meta.jsonl + _all.meta.jsonl (+ _all.npy)
     dosyalarını index/vector/_meta_bak_<YYYYmmdd_HHMMSS>/ altına kopyalar (taşıma/silme yok).
  5. outputs/logs/meta_onar_<YYYYmmdd_HHMMSS>.json raporunu yazar; stdout'a kısa özet basar.

Rapor alanları:
  kitap_sayisi, onarilan (slug listesi), onarilan_sayisi, yeniden_gomme_gerekli (slug listesi),
  yeniden_gomme_neden ({slug: neden}), atlanan ({md_yok, bos, npy_yok}), all_disi, hatalar,
  satirlar {kitap_toplami, all_oncesi, all_sonrasi, kopya_sayisi},
  metin {medyan, max, tam_500_orani, toplam_kar, satir_sayisi, kapsam},
  sure_sn, kuru_kosu, zaman, yedek, rapor.

Kullanım:
  python scripts/meta_onar.py [space] [--kuru-kosu]
  --kuru-kosu: hiçbir şey yazmaz (yedek/rapor/meta/stamp yok); yalnız ölçüm + özet.
"""
import argparse, json, os, shutil, statistics, sys, time
from datetime import datetime
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import kovan_paths as kp
import build_vector_index as bvi


def _benzersiz_yol(p: Path) -> Path:
    """Ayni adli dosya/klasor varsa _2, _3 ... ekiyle ilk bos yolu dondurur."""
    p = Path(p)
    if not p.exists():
        return p
    i = 2
    while True:
        if p.suffix:
            cand = p.with_name(f"{p.stem}_{i}{p.suffix}")
        else:
            cand = p.with_name(f"{p.name}_{i}")
        if not cand.exists():
            return cand
        i += 1


def _yedek_al(vec: Path, ts: str):
    """Mevcut per-kitap *.meta.jsonl + _all.meta.jsonl (+ _all.npy) dosyalarini kopyalar.

    Kopyalar index/vector/_meta_bak_<ts>/ altina shutil.copy2 ile alinir; tasima/silme yoktur.
    Kopyalanacak dosya yoksa None dondurur.
    """
    dosyalar = []
    if vec.is_dir():
        for p in sorted(vec.glob("*.meta.jsonl")):
            if p.is_file():
                dosyalar.append(p)
        extra = vec / "_all.npy"
        if extra.is_file():
            dosyalar.append(extra)
    if not dosyalar:
        return None
    hedef = _benzersiz_yol(vec / f"_meta_bak_{ts}")
    hedef.mkdir(parents=True, exist_ok=False)
    for p in dosyalar:
        shutil.copy2(p, hedef / p.name)
    return hedef


def _eski_meta_oku(met: Path, beklenen_satir: int):
    """Onarilamayan kitabin eski meta'sini _all'a katmak icin okur; hizali/gecerli degilse None."""
    try:
        met = Path(met)
        if not met.is_file():
            return None
        lines = bvi.jsonl_satirlari(met.read_text(encoding="utf-8"))
    except Exception:
        return None
    if len(lines) != int(beklenen_satir):
        return None
    satirlar, hata = bvi._meta_satirlari_coz(lines)
    if hata:
        return None
    return satirlar

def isle(space, kuru_kosu: bool = False) -> dict:
    """Meta onarimini calistirir ve rapor sozlugunu dondurur (JSON raporun aynisi).

    kuru_kosu=True: hicbir dosya/klasor yazilmaz (yedek, rapor, meta, stamp yok).
    space: petek koku (Path veya str).
    """
    t0 = time.time()
    space = Path(space)
    clean = space / "cleaned"
    vec = space / "index" / "vector"
    outd = space / "outputs" / "logs"
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    rapor = {
        "kitap_sayisi": 0,
        "onarilan": [],
        "onarilan_sayisi": 0,
        "yeniden_gomme_gerekli": [],
        "yeniden_gomme_neden": {},
        "atlanan": {"md_yok": [], "bos": [], "npy_yok": []},
        "all_disi": [],
        "hatalar": [],
        "satirlar": {"kitap_toplami": 0, "all_oncesi": 0, "all_sonrasi": 0, "kopya_sayisi": 0},
        "metin": {"medyan": 0, "max": 0, "tam_500_orani": 0.0, "toplam_kar": 0,
                  "satir_sayisi": 0, "kapsam": "onarilan_kitap_chunklari"},
        "sure_sn": 0.0,
        "kuru_kosu": bool(kuru_kosu),
        "zaman": ts,
        "yedek": None,
        "rapor": None,
    }
    if not clean.is_dir():
        rapor["hatalar"].append(f"cleaned yok: {clean}")
        rapor["sure_sn"] = round(time.time() - t0, 2)
        return rapor

    # 1) yedek: yazmadan ONCE mevcut meta dosyalarini kopyala (kuru kosuda yok)
    if not kuru_kosu:
        try:
            yedek = _yedek_al(vec, ts)
            rapor["yedek"] = str(yedek) if yedek else None
        except Exception as e:
            rapor["hatalar"].append(f"yedek alinamadi: {e}; yazma yapilmadi")
            rapor["sure_sn"] = round(time.time() - t0, 2)
            return rapor

    kitaplar = sorted(d for d in clean.iterdir() if d.is_dir())
    hazir = []  # (slug, satirlar: list[dict], E, kaynak: "yeni"|"eski") — kitap sirasi korunur
    metin_uzunluklari = []
    for d in kitaplar:
        slug = d.name
        md = d / f"{slug}.md"
        if not md.is_file():
            rapor["atlanan"]["md_yok"].append(slug)
            continue
        rapor["kitap_sayisi"] += 1
        chunks = bvi.chunk_book(md)
        if not chunks:
            rapor["atlanan"]["bos"].append(slug)
            continue
        npy = vec / f"{slug}.npy"
        if not npy.is_file():
            rapor["atlanan"]["npy_yok"].append(slug)
            rapor["yeniden_gomme_gerekli"].append(slug)
            rapor["yeniden_gomme_neden"][slug] = "npy yok"
            continue
        try:
            E = np.load(npy, mmap_mode="r")
            er = int(E.shape[0])
        except Exception as e:
            rapor["hatalar"].append(f"{slug}: npy okunamadi: {e}")
            rapor["yeniden_gomme_gerekli"].append(slug)
            rapor["yeniden_gomme_neden"][slug] = f"npy okunamadi: {e}"
            continue
        md_sha = bvi.dosya_sha1(md)
        eski_stamp = bvi.stamp_oku(vec, slug)
        stamp_celisir = (isinstance(eski_stamp, dict) and bool(eski_stamp.get("md_sha1"))
                         and eski_stamp.get("md_sha1") != md_sha)
        neden = None
        if er != len(chunks):
            neden = f"npy satiri {er} != chunk {len(chunks)}"
        elif stamp_celisir:
            neden = "stamp.md_sha1 != md sha1 (md degismis; vektorler bayat olabilir)"
        if neden:
            # kitaba DOKUNMA; eski meta'si npy'siyle hizaliysa eski haliyle _all'a katilir
            rapor["yeniden_gomme_gerekli"].append(slug)
            rapor["yeniden_gomme_neden"][slug] = neden
            eski = _eski_meta_oku(vec / f"{slug}.meta.jsonl", er)
            if eski is not None:
                hazir.append((slug, eski, E, "eski"))
            else:
                rapor["all_disi"].append(slug)
                rapor["hatalar"].append(f"{slug}: {neden}; eski meta hizalanamadi -> _all disi")
            continue
        ek = bvi._meta_ek_bilgi(d)
        satirlar = [bvi.meta_satiri(b, a, z, t, ek) for b, a, z, t in chunks]
        if not kuru_kosu:
            try:
                bvi.atomik_yaz_metin(vec / f"{slug}.meta.jsonl", bvi.jsonl_metni(satirlar))
                bvi.stamp_yaz(vec, slug, md, len(chunks))
            except Exception as e:
                rapor["hatalar"].append(f"{slug}: meta/stamp yazilamadi: {e}")
                continue
        rapor["onarilan"].append(slug)
        metin_uzunluklari.extend(len(s["text"]) for s in satirlar)
        hazir.append((slug, satirlar, E, "yeni"))

    # 2) _all: kitap sirasi + tam-metin sha1 dedupe maskesi (meta satirlari ve npy satirlari ayni maske)
    all_meta, all_parca = [], []
    gorulen = set()
    kopya = 0
    kitap_toplami = 0
    for slug, satirlar, E, kaynak in hazir:
        try:
            er = int(E.shape[0])
            if er != len(satirlar):
                rapor["all_disi"].append(slug)
                rapor["hatalar"].append(f"{slug}: _all hizasiz (npy {er} != meta {len(satirlar)})")
                continue
            keep, yerel = [], set()
            for j, s in enumerate(satirlar):
                h = bvi.metin_sha1(s.get("text", ""))
                if h in gorulen or h in yerel:
                    kopya += 1
                    continue
                yerel.add(h)
                keep.append(j)
            parca = None
            if keep:
                if len(keep) != er:
                    parca = np.asarray(E[keep], dtype=np.float32)
                else:
                    parca = np.asarray(E, dtype=np.float32)
            gorulen.update(yerel)
            kitap_toplami += len(satirlar)
            if keep:
                all_meta.extend(satirlar[j] for j in keep)
                all_parca.append(parca)
        except Exception as e:
            rapor["all_disi"].append(slug)
            rapor["hatalar"].append(f"{slug}: _all eklenemedi: {e}")

    all_meta_yolu = vec / "_all.meta.jsonl"
    all_oncesi = 0
    try:
        if all_meta_yolu.is_file():
            all_oncesi = len(bvi.jsonl_satirlari(all_meta_yolu.read_text(encoding="utf-8")))
    except Exception:
        all_oncesi = 0
    rapor["satirlar"] = {
        "kitap_toplami": int(kitap_toplami),
        "all_oncesi": int(all_oncesi),
        "all_sonrasi": len(all_meta),
        "kopya_sayisi": int(kopya),
    }
    rapor["onarilan_sayisi"] = len(rapor["onarilan"])

    # 3) metin istatistikleri (onarilan kitaplarin yeni tam-metin chunk satirlari uzerinden)
    if metin_uzunluklari:
        L = sorted(metin_uzunluklari)
        n = len(L)
        rapor["metin"] = {
            "medyan": statistics.median(L),
            "max": int(L[-1]),
            "tam_500_orani": round(sum(1 for x in L if x == 500) / n, 5),
            "toplam_kar": int(sum(L)),
            "satir_sayisi": n,
            "kapsam": "onarilan_kitap_chunklari",
        }

    # 4) _all yazimi (atomik; yalniz kuru kosu degilse)
    if not kuru_kosu:
        if all_meta and all_parca:
            try:
                E_all = np.vstack(all_parca).astype(np.float32, copy=False)
                if E_all.shape[0] == len(all_meta):
                    bvi.atomik_kaydet_npy(vec / "_all.npy", E_all)
                    bvi.atomik_yaz_metin(all_meta_yolu, bvi.jsonl_metni(all_meta))
                else:
                    rapor["hatalar"].append(
                        f"_all hizasiz: npy {E_all.shape[0]} != meta {len(all_meta)}; yazilmadi")
            except Exception as e:
                rapor["hatalar"].append(f"_all yazilamadi: {e}")
        elif not all_meta:
            rapor["hatalar"].append("_all icin gecerli kitap yok; _all yazilmadi")

    # 5) rapor (kuru kosuda yazilmaz)
    rapor["sure_sn"] = round(time.time() - t0, 2)
    if not kuru_kosu:
        try:
            outd.mkdir(parents=True, exist_ok=True)
            rp = _benzersiz_yol(outd / f"meta_onar_{ts}.json")
            rapor["rapor"] = str(rp)
            bvi.atomik_yaz_metin(rp, json.dumps(rapor, ensure_ascii=False, indent=2) + "\n")
        except Exception as e:
            rapor["rapor"] = None
            rapor["hatalar"].append(f"rapor yazilamadi: {e}")
    return rapor


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="KOVAN meta onarimi: tam metin meta v2 + stamp (yeniden gomme yok)")
    ap.add_argument("space", nargs="?", default=None,
                    help="space koku (varsayilan: kovan_paths.space_root())")
    ap.add_argument("--kuru-kosu", action="store_true", help="hicbir sey yazma (olcum + ozet)")
    args = ap.parse_args(argv)
    space = kp.space_root(args.space) if args.space else kp.space_root()
    if not Path(space).is_dir():
        print(f"hata: space bulunamadi: {space}", file=sys.stderr)
        return 2
    r = isle(space, kuru_kosu=args.kuru_kosu)
    s, m = r["satirlar"], r["metin"]
    etiket = "meta_onar (kuru kosu)" if r["kuru_kosu"] else "meta_onar"
    yg = r["yeniden_gomme_gerekli"]
    ek = ""
    if yg:
        ek = f" ({', '.join(yg[:5])}{' ...' if len(yg) > 5 else ''})"
    print(f"{etiket}: kitap {r['kitap_sayisi']} | onarilan {len(r['onarilan'])} | "
          f"yeniden_gomme_gerekli {len(yg)}{ek}", flush=True)
    print(f"satirlar: kitap_toplami={s['kitap_toplami']} all_oncesi={s['all_oncesi']} "
          f"all_sonrasi={s['all_sonrasi']} kopya={s['kopya_sayisi']}", flush=True)
    print(f"metin: medyan={m['medyan']} max={m['max']} tam_500_orani={m['tam_500_orani']} "
          f"toplam_kar={m['toplam_kar']} | sure {r['sure_sn']} sn", flush=True)
    if r.get("yedek"):
        print("yedek:", r["yedek"], flush=True)
    if r.get("rapor"):
        print("rapor:", r["rapor"], flush=True)
    for h in r.get("hatalar", [])[:10]:
        print("UYARI:", h, flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())

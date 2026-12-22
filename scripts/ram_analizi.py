#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""KOVAN — Sistem RAM analizi (canli anlik goruntu + kaynak bazli dagilim).

Kullanim:
  python scripts/ram_analizi.py [--top 15] [--json <dosya>] [--space <petek-koku>]

Bolumler:
  1) Sistem ozeti: toplam / kullanilan / bos RAM, commit (pagefile dahil), swap
  2) Kaynak bazli gruplama: her surec adi icin adet + ozel (private/commit) + calisma kumesi (WS)
  3) En buyuk surecler (tek tek) + komut satiri ozeti
  4) KOVAN surecleri: hangi KOVAN bileseni ne kadar RAM kullaniyor (marker, batch_extract, shim, ask...)
  5) KOVAN veri katmani: bellek-dostu mi? (dosya boyutlari, mmap kullanan dosyalar)

Yalniz psutil (ve stdlib) kullanir; GPU/model yuklemez. Cikti UTF-8'dir.
"""
import argparse
import json
import os
import sys
import time
from collections import defaultdict
from pathlib import Path

try:
    import psutil
except Exception as e:  # pragma: no cover
    print("HATA: psutil gerekli:", e)
    sys.exit(2)


def _mb(n):
    return round(n / 1048576, 1)


def _gb(n):
    return round(n / 1073741824, 2)


def _short(s, n=130):
    s = " ".join((s or "").split())
    return s if len(s) <= n else s[: n - 1] + "…"


def _kategori(proc):
    """Surecu kaynak sinifina ayir: wsl, kovan, ivmex, ide_tarayici, diger."""
    name = (proc.info.get("name") or "").lower()
    cmd = (proc.info.get("cmdline") or [])
    cmd_s = " ".join(cmd).lower()
    if "vmmem" in name or "wsl" in name:
        return "WSL / Docker VM"
    if "ivme" in name:
        return "ivmeX (harness/CLI)"
    if ("python" in name or "marker" in name) and any(
            k in cmd_s for k in ("kovan", "marker", "batch_extract", "shim_server", "ask_kovan",
                                 "hybrid_ask", "build_fact_cards", "build_vector_index", "ram_analizi")):
        return "KOVAN (python)"
    if name in ("code", "code.exe", "chrome.exe", "msedge.exe", "firefox.exe", "chatgpt.exe",
                "claude.exe", "copilotapp.exe", "powershell.exe", "pwsh.exe", "windowsterminal.exe"):
        return "IDE / tarayici / kabuk"
    return "Diger"


def snapshot(top=15):
    vm = psutil.virtual_memory()
    sm = psutil.swap_memory()
    procs = []
    for p in psutil.process_iter(["pid", "name", "username", "cmdline", "memory_info", "create_time"]):
        try:
            mi = p.info.get("memory_info")
            if mi is None:
                continue
            pr = p.info.get("memory_info")
            priv = getattr(mi, "private", None) or getattr(mi, "private_usage", 0) or 0
            procs.append({
                "pid": p.info["pid"],
                "name": p.info.get("name") or "?",
                "cmd": _short(" ".join(p.info.get("cmdline") or []), 180),
                "cmdline": p.info.get("cmdline") or [],
                "ws_mb": _mb(mi.rss),
                "private_mb": _mb(priv),
                "kategori": _kategori(p),
                "created": p.info.get("create_time") or 0,
            })
        except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
            continue

    # isim bazinda gruplama
    by_name = defaultdict(lambda: {"adet": 0, "ws_mb": 0.0, "private_mb": 0.0})
    for r in procs:
        g = by_name[r["name"]]
        g["adet"] += 1
        g["ws_mb"] = round(g["ws_mb"] + r["ws_mb"], 1)
        g["private_mb"] = round(g["private_mb"] + r["private_mb"], 1)
    groups = sorted(({"ad": k, **v} for k, v in by_name.items()),
                    key=lambda x: -x["private_mb"])

    # kategori bazinda
    by_cat = defaultdict(lambda: {"adet": 0, "ws_mb": 0.0, "private_mb": 0.0})
    for r in procs:
        g = by_cat[r["kategori"]]
        g["adet"] += 1
        g["ws_mb"] = round(g["ws_mb"] + r["ws_mb"], 1)
        g["private_mb"] = round(g["private_mb"] + r["private_mb"], 1)
    cats = sorted(({"kategori": k, **v} for k, v in by_cat.items()),
                  key=lambda x: -x["private_mb"])

    top_procs = sorted(procs, key=lambda r: -r["private_mb"])[:top]
    kovan = sorted([r for r in procs if r["kategori"] == "KOVAN (python)"],
                   key=lambda r: -r["private_mb"])

    return {
        "tarih": time.strftime("%Y-%m-%d %H:%M:%S"),
        "ram": {"toplam_gb": _gb(vm.total), "kullanilan_gb": _gb(vm.used),
                "bos_gb": _gb(vm.available), "yuzde": vm.percent},
        "swap": {"toplam_gb": _gb(sm.total), "kullanilan_gb": _gb(sm.used), "yuzde": sm.percent},
        "surec_sayisi": len(procs),
        "kategori": cats,
        "isim_gruplari": groups,
        "en_buyuk_surecler": [{k: r[k] for k in ("pid", "name", "ws_mb", "private_mb", "kategori", "cmd")} for r in top_procs],
        "kovan_surecleri": [{k: r[k] for k in ("pid", "name", "ws_mb", "private_mb", "cmd")} for r in kovan],
    }


def veri_katmani(space=None):
    """KOVAN space veri dosyalarinin disk boyutlari (RAM yuku icin ipucu)."""
    if space is None:
        try:
            sys.path.insert(0, str(Path(__file__).resolve().parent))
            import kovan_paths as kp
            space = kp.space_root()
        except Exception:
            return []
    space = Path(space)
    out = []
    for rel in ("index/vector/_all.npy", "index/vector/_all.meta.jsonl",
                "index/fact_cards/cards.npy", "index/fact_cards/cards.jsonl",
                "index/fact_cards/cards.pages.tsv", "index/entity_index.tsv",
                "index/edge_pages.tsv", "outputs/logs/graph_entities_clean.jsonl",
                "outputs/logs/graph_edges_clean.jsonl"):
        p = space / rel
        if p.exists():
            out.append({"dosya": rel, "mb": _mb(p.stat().st_size)})
    return out


def print_report(snap, veri):
    r = snap["ram"]
    print(f"KOVAN RAM analizi — {snap['tarih']}")
    print(f"RAM : {r['kullanilan_gb']} / {r['toplam_gb']} GB kullaniliyor (%{r['yuzde']}) · bos {r['bos_gb']} GB")
    s = snap["swap"]
    print(f"Swap: {s['kullanilan_gb']} / {s['toplam_gb']} GB (%{s['yuzde']}) · surec: {snap['surec_sayisi']}")
    print("\n== Kategori bazinda (commit/private, GB) ==")
    for c in snap["kategori"]:
        print(f"  {c['kategori']:<26} adet {c['adet']:>3} · private {c['private_mb']/1024:5.2f} GB · WS {c['ws_mb']/1024:5.2f} GB")
    print("\n== Surec adi bazinda ilk 12 (private GB) ==")
    for g in snap["isim_gruplari"][:12]:
        print(f"  {g['ad']:<22} adet {g['adet']:>3} · private {g['private_mb']/1024:5.2f} GB · WS {g['ws_mb']/1024:5.2f} GB")
    print("\n== En buyuk surecler (tek tek) ==")
    for p in snap["en_buyuk_surecler"]:
        print(f"  pid {p['pid']:>6} {p['name']:<12} private {p['private_mb']:>7} MB · WS {p['ws_mb']:>6} MB · {p['cmd'][:95]}")
    if snap["kovan_surecleri"]:
        print("\n== KOVAN surecleri ==")
        for p in snap["kovan_surecleri"]:
            print(f"  pid {p['pid']:>6} {p['name']:<10} private {p['private_mb']:>7} MB · WS {p['ws_mb']:>6} MB · {p['cmd'][:95]}")
    if veri:
        print("\n== KOVAN veri katmani (disk, MB) ==")
        for v in veri:
            print(f"  {v['mb']:>8} MB  {v['dosya']}")


def main(argv=None):
    ap = argparse.ArgumentParser(description="KOVAN sistem RAM analizi (anlik goruntu)")
    ap.add_argument("--top", type=int, default=15, help="en buyuk kac surec listelenecek")
    ap.add_argument("--json", default="", help="snapshot JSON olarak bu dosyaya yaz")
    ap.add_argument("--space", default=None, help="veri katmani icin space koku")
    a = ap.parse_args(argv)
    snap = snapshot(a.top)
    veri = veri_katmani(a.space)
    print_report(snap, veri)
    if a.json:
        out = {"snapshot": snap, "veri_katmani": veri}
        Path(a.json).parent.mkdir(parents=True, exist_ok=True)
        Path(a.json).write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
        print("\nJSON yazildi:", a.json)
    return 0


if __name__ == "__main__":
    sys.exit(main())

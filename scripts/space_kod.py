"""KOVAN — kod/repo gezgini (sadece stdlib; space_explore.py'dan import etmez).

Komutlar (çıktı `str`; hata `hata: ...` ile başlar):
  cmd_symbol(space, ad, limit=10) -> str
      index/symbols.tsv üzerinde fold + alt-dizi araması; tam ad eşleşmeleri önce.
      Her sonuç: `1. <kitap>: <path> Lx-Ly · <tür> <ad> · <doc90>` + `   oku: read <kitap> <no>`.
  cmd_repo(space, ad, tree=False, symbols=None, hot=False, file=None) -> str
      index/repos/<slug>.json · index/repo_map.md · index/files.tsv · index/symbols.tsv kesitleri.

Kullanım:
  python space_kod.py <space> symbol "<ad>" [--limit 10]
  python space_kod.py <space> repo "<ad>" [--tree] [--symbols "<ad>"] [--hot] [--file "<yol>"]
"""
from __future__ import annotations

import argparse
import re
import sys
import unicodedata
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sembol_indeksi as si


# --------------------------------------------------------------------------- #
# Küçük yardımcılar (space_explore.py'dan bağımsız kopya)
# --------------------------------------------------------------------------- #
def _fold_tablosu():
    tbl = {"ı": "i", "\u0307": None}
    for cp in range(0x00C0, 0x0250):
        ch = chr(cp)
        base = "".join(c for c in unicodedata.normalize("NFD", ch) if not unicodedata.combining(c))
        if base != ch and base.isascii() and base.isalpha():
            tbl[ch] = base
    return str.maketrans(tbl)


FOLD_TABLE = _fold_tablosu()


def fold(s) -> str:
    """Türkçe-duyarlı katlama: İ/I/ı/i → i, diakritikler sadeleşir."""
    return (s or "").casefold().translate(FOLD_TABLE)


def _clean(s) -> str:
    return re.sub(r"\s+", " ", (s or "").replace("\t", " ")).strip()


def _cut(s, n: int) -> str:
    s = _clean(s)
    if n <= 0 or len(s) <= n:
        return s
    return s[: n - 1].rstrip() + "…"


# --------------------------------------------------------------------------- #
# Sembol arama
# --------------------------------------------------------------------------- #
def _sembol_eslesmeler(rows: list[dict], sorgu: str, kitap: str | None = None) -> list[tuple]:
    """(grup, ad_uzunlugu, book, path, line_start, no, satir, tam_ad) sıralı eşleşmeler."""
    needle = fold(_clean(sorgu))
    hits = []
    for r in rows:
        if kitap is not None and r.get("book") != kitap:
            continue
        name = r.get("name") or ""
        cont = r.get("container") or ""
        tam = f"{cont}.{name}" if cont else name
        fn, ft = fold(name), fold(tam)
        if fn == needle or ft == needle:
            grup = 0
        elif fn.startswith(needle) or ft.startswith(needle):
            grup = 1
        elif needle in fn or needle in ft:
            grup = 2
        else:
            continue
        hits.append((grup, len(fn), fold(r.get("book") or ""), fold(r.get("path") or ""),
                     int(r.get("line_start") or 0), int(r.get("no") or 0), r, tam))
    hits.sort(key=lambda x: (x[0], x[1], x[2], x[3], x[4], x[5]))
    return hits


def _sembol_satiri(sira: int, r: dict, tam: str, girinti: str = "") -> str:
    yer = f"{r.get('book') or '?'}: "
    if r.get("path"):
        yer += f"{r['path']} "
    yer += f"L{r.get('line_start') or 0}-L{r.get('line_end') or 0}"
    sat = f"{girinti}{sira}. {yer} · {r.get('type') or '?'} {tam}"
    doc = _clean(r.get("doc90") or "")
    if doc:
        sat += f" · {doc}"
    return sat


def cmd_symbol(space, ad, limit: int = 10) -> str:
    """index/symbols.tsv'de sembol ara: tam ad önce, sonra önek/alt-dizi; ≤ limit sonuç."""
    space = Path(space)
    if not (space / "index" / "symbols.tsv").is_file():
        return "hata: index/symbols.tsv yok — önce: python scripts/kod_donustur.py <space> (veya repo_donustur.py)"
    sorgu = _clean(ad)
    needle = fold(sorgu)
    if len(needle) < 2:
        return f"hata: sembol adı en az 2 karakter olmalı: '{sorgu}'"
    try:
        limit = max(1, int(limit))
    except (TypeError, ValueError):
        limit = 10
    rows = si.oku(space)
    hits = _sembol_eslesmeler(rows, sorgu)
    if not hits:
        return (f"bulunamadı: '{sorgu}' için sembol yok (denenmiş: tam ad ve alt-dizi '{needle}'; "
                f"{len(rows)} sembol tarandı).")
    top = hits[:limit]
    bas = f"'{sorgu}' → {len(hits)} sembol" + (f" (ilk {len(top)}):" if len(hits) > len(top) else ":")
    lines = [bas]
    for i, (_g, _ln, _b, _p, _ls, _no, r, tam) in enumerate(top, 1):
        lines.append(_sembol_satiri(i, r, tam))
        lines.append(f"   oku: read {r.get('book') or '?'} {r.get('no') or 0}")
    if len(hits) > len(top):
        lines.append(f"(ilk {len(top)} / {len(hits)}; --limit N ile artırın)")
    return "\n".join(lines)


# --------------------------------------------------------------------------- #
# Repo komutları
# --------------------------------------------------------------------------- #
def _repo_sluglari(space: Path) -> list[str]:
    slugs: set[str] = set()
    rd = space / "index" / "repos"
    if rd.is_dir():
        try:
            for p in rd.glob("*.json"):
                slugs.add(p.stem)
        except OSError:
            pass
    ft = space / "index" / "files.tsv"
    if ft.is_file():
        try:
            with open(ft, encoding="utf-8", errors="replace") as f:
                f.readline()
                for line in f:
                    parts = line.rstrip("\r\n").split("\t")
                    if parts and "/" in parts[0]:
                        onek = parts[0].split("/", 1)[0]
                        if onek:
                            slugs.add(onek)
        except OSError:
            pass
    return sorted(slugs, key=lambda s: (fold(s), s))


def _repo_bul(ad: str, slugs: list[str]) -> tuple[str | None, str]:
    sorgu = _clean(ad)
    n = fold(sorgu)
    if not n:
        return None, "hata: repo adı boş olamaz"
    exact = [s for s in slugs if fold(s) == n]
    if len(exact) == 1:
        return exact[0], ""
    sub = [s for s in slugs if n in fold(s)]
    if len(sub) == 1:
        return sub[0], ""
    if len(sub) > 1:
        return None, f"hata: repo adı belirsiz: '{sorgu}' — adaylar: {', '.join(sub[:10])}"
    return None, f"hata: repo bulunamadı: '{sorgu}' (kayıtlı repolar: {', '.join(slugs[:10])})"


def _repo_meta(space: Path, slug: str) -> dict:
    p = space / "index" / "repos" / f"{slug}.json"
    try:
        import json
        d = json.loads(p.read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def _repo_dosyalari(space: Path, slug: str) -> list[dict] | None:
    """files.tsv'deki `slug/` önekli satırlar → [{path(rel), lang, loc, sha256, kind, converted}]."""
    p = space / "index" / "files.tsv"
    if not p.is_file():
        return None
    out: list[dict] = []
    onek = slug + "/"
    try:
        with open(p, encoding="utf-8", errors="replace") as f:
            f.readline()
            for line in f:
                parts = line.rstrip("\r\n").split("\t")
                if len(parts) < 6 or not parts[0].startswith(onek):
                    continue
                out.append({"path": parts[0][len(onek):], "lang": parts[1], "loc": parts[2],
                            "sha256": parts[3], "kind": parts[4], "converted": parts[5]})
    except OSError:
        return []
    out.sort(key=lambda r: (fold(r["path"]), r["path"]))
    return out


def _harita_bolumu(metin: str, slug: str) -> str:
    satirlar = metin.splitlines()
    bolum_sayisi = sum(1 for s in satirlar if s.startswith("## "))
    if bolum_sayisi <= 1:
        return metin.strip()
    bas = None
    for i, s in enumerate(satirlar):
        if s.strip() == f"## {slug}":
            bas = i
            break
    if bas is None:
        return metin.strip()
    son = len(satirlar)
    for j in range(bas + 1, len(satirlar)):
        if satirlar[j].startswith("## "):
            son = j
            break
    return "\n".join(satirlar[bas:son]).strip()


def _repo_harita(space: Path, slug: str, kes: int = 4000) -> str:
    p = space / "index" / "repo_map.md"
    if not p.is_file():
        return "hata: index/repo_map.md yok — önce: python scripts/repo_donustur.py <space> --repo <klasör>"
    try:
        metin = p.read_text(encoding="utf-8", errors="replace")
    except OSError as e:
        return f"hata: index/repo_map.md okunamadı: {e}"
    bolum = _harita_bolumu(metin, slug)
    if len(bolum) > kes:
        kisa = bolum[:kes]
        nl = kisa.rfind("\n")
        if nl > kes * 0.7:
            kisa = kisa[:nl]
        bolum = kisa.rstrip() + (f"\n… (kısaltıldı; tam harita: index/repo_map.md · "
                                 f"makine: index/repos/{slug}.json)")
    return bolum


def _repo_agac(slug: str, rows: list[dict] | None) -> str:
    if rows is None:
        return "hata: index/files.tsv yok — önce: python scripts/repo_donustur.py <space> --repo <klasör>"
    if not rows:
        return f"hata: index/files.tsv'de '{slug}' repo kaydı yok"
    donusen = sum(1 for r in rows if r["converted"] == "1")
    lines = [f"repo {slug} · {len(rows)} dosya ({donusen} dönüştürülen, {len(rows) - donusen} atlanan):"]
    sinir = 60
    for r in rows[:sinir]:
        ek = f"[{r['lang']}, {r['loc']} satır]" if r["converted"] == "1" else f"[{r['kind']}]"
        lines.append(f"  {r['path']} {ek}")
    if len(rows) > sinir:
        lines.append(f"  … +{len(rows) - sinir} dosya daha (toplam {len(rows)}; tam liste: index/files.tsv)")
    return "\n".join(lines)


def _repo_sicak(slug: str, meta: dict) -> str:
    hots = meta.get("hot_files") or []
    if not hots:
        return (f"repo {slug} · sıcak dosyalar: yok (git geçmişi bulunamadı; repo git deposu değilse "
                "veya git yoksa boş kalır).")
    lines = [f"repo {slug} · sıcak dosyalar (git son 200 commit değişikliği; {len(hots)} dosya):"]
    for i, h in enumerate(hots[:20], 1):
        lines.append(f"{i}. {h.get('path')} — {h.get('commits', 0)} değişiklik")
    return "\n".join(lines)


def _repo_semboller(space: Path, slug: str, sorgu: str, limit: int = 15) -> str:
    if not (space / "index" / "symbols.tsv").is_file():
        return "hata: index/symbols.tsv yok — önce: python scripts/sembol_indeksi.py <space>"
    temiz = _clean(sorgu)
    needle = fold(temiz)
    if len(needle) < 2:
        return f"hata: sembol adı en az 2 karakter olmalı: '{temiz}'"
    rows = si.oku(space)
    hits = _sembol_eslesmeler(rows, temiz, kitap=slug)
    if not hits:
        return (f"bulunamadı: '{temiz}' için '{slug}' reposunda sembol yok "
                f"(denenmiş: tam ad ve alt-dizi '{needle}'; "
                f"{sum(1 for r in rows if r.get('book') == slug)} sembol tarandı).")
    top = hits[:limit]
    lines = [f"'{temiz}' → {slug} içinde {len(hits)} sembol"
             + (f" (ilk {len(top)}):" if len(hits) > len(top) else ":")]
    for i, (_g, _ln, _b, _p, _ls, _no, r, tam) in enumerate(top, 1):
        lines.append(_sembol_satiri(i, r, tam))
        lines.append(f"   oku: read {slug} {r.get('no') or 0}")
    if len(hits) > limit:
        lines.append(f"(ilk {limit} / {len(hits)}; daha fazlası: index/symbols.tsv · book={slug})")
    return "\n".join(lines)


def _repo_dosya(space: Path, slug: str, rows: list[dict] | None, file: str) -> str:
    if rows is None:
        return "hata: index/files.tsv yok — önce: python scripts/repo_donustur.py <space> --repo <klasör>"
    q = _clean(file).replace("\\", "/")
    while q.startswith("./"):
        q = q[2:]
    onek = slug + "/"
    if q.startswith(onek):
        q = q[len(onek):]
    qf = fold(q)
    hedef = None
    for r in rows:
        if fold(r["path"]) == qf:
            hedef = r
            break
    if hedef is None:
        adaylar = [r for r in rows if qf and qf in fold(r["path"])]
        if len(adaylar) == 1:
            hedef = adaylar[0]
        elif len(adaylar) > 1:
            return (f"hata: dosya adı belirsiz: '{q}' — adaylar: "
                    + ", ".join(a["path"] for a in adaylar[:10]))
        else:
            return f"hata: dosya bulunamadı: '{q}' (repo {slug})"
    r = hedef
    satirlar = [f"repo: {slug} · dosya: {r['path']}",
                f"dil: {r['lang']} · loc: {r['loc']} · kind: {r['kind']} · converted: {r['converted']}"
                + (f" · sha256: {r['sha256'][:16]}…" if r["sha256"] else "")]
    if r["converted"] != "1":
        satirlar.append(f"not: dosya dönüştürülmedi (kind={r['kind']}) — sembol yok.")
        return "\n".join(satirlar)
    if not (space / "index" / "symbols.tsv").is_file():
        satirlar.append("semboller: index/symbols.tsv yok (önce: python scripts/sembol_indeksi.py <space>).")
        return "\n".join(satirlar)
    syms = [x for x in si.oku(space) if x.get("book") == slug and x.get("path") == r["path"]]
    if not syms:
        satirlar.append("semboller: yok (bu dosyada çıkarılmış sembol yok).")
        return "\n".join(satirlar)
    syms.sort(key=lambda x: (int(x.get("line_start") or 0), int(x.get("no") or 0)))
    satirlar.append(f"semboller ({len(syms)}):")
    for i, s in enumerate(syms[:25], 1):
        tam = f"{s['container']}.{s['name']}" if s.get("container") else s.get("name")
        doc = _clean(s.get("doc90") or "")
        sat = f"  {i}. L{s['line_start']}-L{s['line_end']} · {s.get('type')} {tam}"
        if doc:
            sat += f" · {doc}"
        satirlar.append(sat)
        satirlar.append(f"     oku: read {slug} {s['no']}")
    if len(syms) > 25:
        satirlar.append(f"  … +{len(syms) - 25} sembol daha (index/symbols.tsv · book={slug})")
    return "\n".join(satirlar)


def cmd_repo(space, ad, tree: bool = False, symbols=None, hot: bool = False, file=None) -> str:
    """Repo haritası/agac/sembol/sıcak dosya/dosya kesiti; öncelik: file > symbols > hot > tree > harita."""
    space = Path(space)
    slugs = _repo_sluglari(space)
    if not slugs:
        return ("hata: repo kaydı yok — önce: python scripts/repo_donustur.py <space> --repo <klasör> "
                f"(aranan: '{_clean(ad)}')")
    slug, hata = _repo_bul(ad, slugs)
    if hata:
        return hata
    if file is not None:
        return _repo_dosya(space, slug, _repo_dosyalari(space, slug), str(file))
    if symbols is not None and str(symbols).strip():
        return _repo_semboller(space, slug, str(symbols))
    meta = _repo_meta(space, slug)
    if hot:
        return _repo_sicak(slug, meta)
    if tree:
        return _repo_agac(slug, _repo_dosyalari(space, slug))
    return _repo_harita(space, slug)


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #
def main(argv=None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    ap = argparse.ArgumentParser(prog="space_kod.py", description="KOVAN kod/repo gezgini (stdlib)")
    ap.add_argument("space", help="space kök klasörü")
    sub = ap.add_subparsers(dest="cmd", metavar="<komut>")
    ps = sub.add_parser("symbol", help="sembol ara (index/symbols.tsv)")
    ps.add_argument("ad", help="sembol adı/parçası (en az 2 kar)")
    ps.add_argument("--limit", type=int, default=10, help="en fazla sonuç (varsayılan 10)")
    pr = sub.add_parser("repo", help="repo haritası / kesitleri")
    pr.add_argument("ad", help="repo slug'ı/parçası")
    pr.add_argument("--tree", action="store_true", help="dosya ağacı (files.tsv)")
    pr.add_argument("--symbols", default=None, metavar="AD", help="repoda sembol ara")
    pr.add_argument("--hot", action="store_true", help="git sıcak dosyalar")
    pr.add_argument("--file", default=None, metavar="YOL", help="dosya satırı + sembolleri")
    args = ap.parse_args(argv)
    space = Path(args.space).expanduser()
    if not space.is_dir():
        print(f"hata: space klasörü bulunamadı: {space}")
        return 2
    if not args.cmd:
        print("hata: komut gerekli (symbol | repo)")
        return 2
    if args.cmd == "symbol":
        out = cmd_symbol(space, args.ad, limit=args.limit)
    else:
        out = cmd_repo(space, args.ad, tree=args.tree, symbols=args.symbols,
                       hot=args.hot, file=args.file)
    print(out)
    return 1 if out.startswith("hata:") else 0


if __name__ == "__main__":
    raise SystemExit(main())

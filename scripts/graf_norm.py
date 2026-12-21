"""KOVAN — graf normalleştirici.

graph_entities/edges.jsonl -> tip varyantlarını birleştir, aptal varlıkları at,
ekranda istatistik. Faz-2 graph engine'e girmeden önce temizlik.

Cikti: outputs/logs/graph_entities_clean.jsonl / graph_edges_clean.jsonl
"""
import json, re, sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import kovan_paths as kp

P = kp.space_root() / "outputs" / "logs"

TYPE_FIX = {
    "OLCU_BIRIM_REPLACE": "OLCU_BIRIM", "OLCU_BIRIM_PLACEHOLDER": "OLCU_BIRIM",
    "OLCUBIRIM_PLACEHOLDER": "OLCU_BIRIM", "OLCU_BIRIM_YOK": "OLCU_BIRIM",
    "OLCOBIRIM": "OLCU_BIRIM", "OLCO_BIRIM": "OLCU_BIRIM",
    "MODELENER": "MODELLENER", "MODELLENER_": "MODELLENER",
    "OLGU_KOŞUL": "OLGU_KOSUL", "UCUS_ARAC": "UCUS_ARACI",
    "UÇUŞ_ARACI": "UCUS_ARACI", "KAYNAK_KIŞI": "KAYNAK_KISI",
    "DÖNGÜ_YAPISI": "DONGU_YAPISI", "KONTROL_YÖNTEMİ": "KONTROL_YONTEMI",
    "DINAMIK_MODE": "DINAMIK_MOD",
    "OLCU_KOSUL": "OLGU_KOSUL",
    "OLGO_KOSUL": "OLGU_KOSUL", "OLGO_KOSUL_X": "OLGU_KOSUL", "OLGE_KOSUL": "OLGU_KOSUL",
    "DİNAMİK_MOD": "DINAMIK_MOD", "DINAMIC_MOD_DUMMY": "DINAMIK_MOD",
    "KONTROK_YONTEMI": "KONTROL_YONTEMI", "KOSULLAR_YERINE_KAYNAK_KISI": "KAYNAK_KISI",
}
# LLM'in urettigi sinirli yazim varyantlari icin onek-tabanli kanoniklestirme
TYPE_PREFIX = [
    (re.compile(r"^(ÖLÇÜ|OLCU|OLCO)", re.I), "OLCU_BIRIM"),
    (re.compile(r"^KAYNAK", re.I), "KAYNAK_KISI"),
    (re.compile(r"^(OLGU|OLGU_)", re.I), "OLGU_KOSUL"),
    (re.compile(r"^KONTROL", re.I), "KONTROL_YONTEMI"),
]

def canonical_type(t):
    t = TYPE_FIX.get(t, t)
    if t in ("OLGU_KOSUL", "KONTROL_YONTEMI", "OLCU_BIRIM", "DINAMIK_MOD",
             "DONGU_YAPISI", "KAYNAK_KISI", "UCUS_ARACI"):
        return t
    for rx, hedef in TYPE_PREFIX:
        if rx.match(t or ""):
            return hedef
    return t

NAME_DROP = re.compile(r"^(n/?a|yok|belirsiz|unknown|-{1,3}|\.+)$", re.I)

def safe_jsonl(path):
    """UTF-8 hatalarini hosgorle: bozuk satirlari atla, say."""
    raw = path.read_bytes().decode("utf-8", errors="replace")
    ok, bad = [], 0
    for ln in raw.splitlines():
        if not ln.strip():
            continue
        try:
            ok.append(json.loads(ln))
        except Exception:
            bad += 1
    return ok, bad

def main():
    raw_ents, ebad = safe_jsonl(P / "graph_entities.jsonl")
    raw_edges, rbad = safe_jsonl(P / "graph_edges.jsonl")
    if ebad or rbad:
        print(f"UYARI: bozuk satir atlandi -> varlik {ebad}, iliski {rbad}")

    ents, seen, drop = [], set(), 0
    for e in raw_ents:
        e["type"] = canonical_type(e.get("type", ""))
        nm = (e.get("name") or "").strip()
        if not nm or NAME_DROP.match(nm) or len(nm) < 2:
            drop += 1
            continue
        key = (nm.lower(), e.get("type", ""))
        if key in seen:
            drop += 1
            continue
        seen.add(key)
        ents.append(e)

    edges, eseen = [], set()
    for r in raw_edges:
        r["type"] = canonical_type(r.get("type", ""))
        fr, to = (r.get("from") or "").strip().lower(), (r.get("to") or "").strip().lower()
        if not fr or not to or fr == to:
            drop += 1
            continue
        key = (fr, to, r.get("type", ""))
        if key in eseen:
            drop += 1
            continue
        eseen.add(key)
        edges.append(r)
    for name, rows in (("graph_entities_clean.jsonl", ents), ("graph_edges_clean.jsonl", edges)):
        with open(P / name, "w", encoding="utf-8") as f:
            for r in rows:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"temiz varlik: {len(ents)} | temiz iliski: {len(edges)} | atilan: {drop}")
    print("tipler:", dict(Counter(e['type'] for e in ents).most_common(12)))

if __name__ == "__main__":
    main()

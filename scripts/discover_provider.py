"""KOVAN — ivmeX provider bağlantı bilgisini keşfet (salt-okunur).

ivmex.db içinde 127.0.0.1:4096 / apiKey / provider izi arar; bulunursa
runtime/.env'e yazar (anahtar stdout'ta maskeli) ve smoke test yapar.
"""
import json, os, re, sqlite3, sys, urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import kovan_paths as kp

# DB yolu: KOVAN_IVMEX_DB env'i veya ev dizinindeki standart konum
_db_env = os.environ.get("KOVAN_IVMEX_DB")
DB = (Path(_db_env).expanduser() if _db_env
      else Path.home() / ".local" / "share" / "ivmex" / "ivmex.db")
ENV = kp.env_file()   # varsayılan: <runtime>/.env
PORT_HOST = "127.0.0.1:4096"

def find_candidates(text, source):
    hits = []
    for m in re.finditer(r'(https?://' + re.escape(PORT_HOST) + r'[^\s"\'\},]*)', text or ""):
        hits.append(("base", m.group(1), source))
    for m in re.finditer(r'\b(sk-[A-Za-z0-9_\-]{8,}|Bearer\s+[A-Za-z0-9_\-\.]{12,})', text or ""):
        hits.append(("key", m.group(1), source))
    return hits

def walk_json(obj, source, out):
    if isinstance(obj, dict):
        for k, v in obj.items():
            if isinstance(v, str):
                out.extend(find_candidates(v, f"{source}:{k}"))
            else:
                walk_json(v, f"{source}:{k}", out)
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            walk_json(v, f"{source}[{i}]", out)
    elif isinstance(obj, str):
        out.extend(find_candidates(obj, source))

bases, keys = {}, {}
con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
con.row_factory = sqlite3.Row
tables = [r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")]
print("tablolar:", tables)
for t in tables:
    try:
        cols = [r[1] for r in con.execute(f"PRAGMA table_info('{t}')")]
        for row in con.execute(f"SELECT * FROM '{t}' LIMIT 400"):
            for c in cols:
                v = row[c]
                if isinstance(v, bytes):
                    continue
                s = v if isinstance(v, str) else (json.dumps(v) if isinstance(v, (dict, list)) else "")
                if not s or PORT_HOST not in s and "sk-" not in s and "Bearer" not in s and "api" not in s.lower():
                    continue
                walk_json(s, f"{t}.{c}", (h := []))
                for kind, val, src in h:
                    (bases if kind == "base" else keys)[val] = src
    except Exception as e:
        print(f"  ({t} atlandı: {e})")

print("\nBASE adayları:", {b: bases[b] for b in list(bases)[:10]})
print("KEY adayları :", [(k[:6] + "..." + k[-4:], keys[k]) for k in list(keys)[:10]])

base = next((b for b in bases if PORT_HOST in b), None)
key = next(iter(keys), None)
if not base:
    sys.exit("BASE bulunamadı — .env güncellenmedi.")
env_now = ENV.read_text(encoding="utf-8") if ENV.exists() else ""
if key:
    env_now = re.sub(r'^GENEL_API_KEY=.*$', f'GENEL_API_KEY={key}', env_now, flags=re.M)
env_now = re.sub(r'^GENEL_API_BASE=.*$', f'GENEL_API_BASE={base}', env_now, flags=re.M)
ENV.write_text(env_now, encoding="utf-8")
print(f"\n.env güncellendi: BASE={base} KEY={key[:6]}...{key[-4:] if key else '(değişmedi)'}")

# --- smoke test: doğru yolu bul ---
paths = ["/v1/chat/completions", "/api/v1/chat/completions", "/api/chat/completions"]
models_paths = ["/v1/models", "/api/v1/models", "/api/models"]
for mp in models_paths:
    try:
        req = urllib.request.Request(base.rstrip("/") + mp, headers={"Authorization": f"Bearer {key}"})
        r = urllib.request.urlopen(req, timeout=15)
        print(f"MODELS OK {mp}: {r.read()[:400]}")
        break
    except Exception as e:
        print(f"models {mp}: {e}")
for cp in paths:
    body = json.dumps({"model": "default", "messages": [{"role": "user", "content": "Sadece 'ok' yaz."}], "max_tokens": 8}).encode()
    try:
        req = urllib.request.Request(base.rstrip("/") + cp, data=body,
                                     headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"})
        r = urllib.request.urlopen(req, timeout=30)
        print(f"CHAT OK {cp}: {r.read()[:500]}")
        break
    except urllib.error.HTTPError as e:
        print(f"chat {cp}: HTTP {e.code} {e.read()[:150]}")
    except Exception as e:
        print(f"chat {cp}: {e}")

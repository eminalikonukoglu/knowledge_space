"""KOVAN LLM istemcisi — ivmeX harness API uzerinden model erisimi.

Kesif ozeti (kanit: docs/api_kesif.md):
  - Gateway: http://127.0.0.1:4096 (ivmeX harness servisi; "server_start.bat" ile
    OPENCODE_PASSWORD ile verilen parola ile ayaga kalkar — parolayi .env'den /
    ortamdan verin; varsayilan parola YOK)
  - Auth: HTTP Basic, kullanici "opencode", sifre KOVAN_GATEWAY_PASSWORD env'i
    (.env'den otomatik yuklenir)
  - Ucantilar: POST /api/session {} -> yeni oturum
              POST /api/session/:id/prompt {"text": ..., "delivery": "queue"}
              GET  /api/session/:id/message -> mesajlar (assistant.content[].text)
  - Model: oturum, harness'in varsayilan modeliyle calisir (2026-12-21: genel/deepseek;
    onceden GLM-5.3-Flash idi). KovanLLM model secmez; hangi modelin aktif oldugu
    harness'ta belirlenir.
  - Verim: cost=0 (sinirsiz), prefix-cache otomatik (ilk cagri cache.write,
           sonrakiler cache.read)

GATEWAY KESFI (otomatik kurtarma):
  Makine yeniden baslayinca ivmeX arka plan servisi rastgele bir portta + kendi
  token'iyla ayaga kalkabilir; bu durumda .env'deki sabit adres/sifre (ornek 4096)
  cevap vermez. KovanLLM bu durumda bir kez ivmeX servis dosyalarini
  (~/.local/state/ivmex/service.json: {"url", "password"}) okur ve calisan adresi
  + sifreyi kendisi bulur. Boylece port/sifre degisince KOVAN kirilmaz.

HARICI OpenAI-UYUMLU MOD (tasinabilir paket / kullanici kendi anahtari):
  KOVAN_LLM_API_KEY doluysa gateway (ve kesif) KULLANILMAZ; istek dogrudan
  {KOVAN_LLM_API_URL}/chat/completions adresine gider (Authorization: Bearer <key>).
  Env'ler calisma aninda (KovanLLM.__init__) okunur; modul import anindaki
  BASE/USER/PW/AUTH sabitleri yalniz ivmeX gateway yolu icindir:
    KOVAN_LLM_API_KEY      anahtar (bos/yalniz bosluk -> gateway yolu, eski davranis)
    KOVAN_LLM_API_URL      taban adres (varsayilan https://api.openai.com/v1)
    KOVAN_LLM_MODEL        model adi (varsayilan gpt-4o-mini)
    KOVAN_LLM_TIMEOUT      saniye (varsayilan 120)
    KOVAN_LLM_TEMPERATURE  sicaklik (varsayilan 0.2)
  Donus: {"text": metin, "seconds": yuvarlak_sn, "error": None} veya hata durumunda
  istisna firlatmadan {"text": "", "seconds": ..., "error": "<etiket>"}:
    "http-<kod>: <kisa govde>" | "zaman asimi" | "baglanti hatasi: ..." |
    "gecersiz yanit: ..."

Kullanim:
    from kovan_llm import KovanLLM
    llm = KovanLLM()
    print(llm.ask("Tek kelime: OK"))
"""
import base64, json, os, socket, sys, threading, time, urllib.error, urllib.request
from pathlib import Path

try:
    try:
        import kovan_paths as kp
    except ImportError:  # farkli cwd'den import edilirse
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import kovan_paths as kp
    from dotenv import load_dotenv
    for cand in kp.env_files():  # KOVAN_ENV_FILE -> <runtime>/.env -> eski ev .env
        if cand.exists():
            load_dotenv(cand)
            break
except Exception:
    pass

# H13: bos/yalniz bosluk KOVAN_GATEWAY_USER -> varsayilan "opencode"; bos URL -> varsayilan adres.
BASE = (os.environ.get("KOVAN_GATEWAY_URL", "") or "").strip().rstrip("/") or "http://127.0.0.1:4096"
USER = (os.environ.get("KOVAN_GATEWAY_USER", "") or "").strip() or "opencode"
PW = os.environ.get("KOVAN_GATEWAY_PASSWORD", os.environ.get("OPENCODE_PASSWORD", ""))
AUTH = {"Authorization": "Basic " + base64.b64encode(f"{USER}:{PW}".encode()).decode()}


def _basic(user, pw):
    return {"Authorization": "Basic " + base64.b64encode(f"{user}:{pw}".encode()).decode()}


# --- harici OpenAI-uyumlu mod varsayilanlari (env'ler calisma aninda okunur) ----------
HARICI_API_URL_VARSAYILAN = "https://api.openai.com/v1"
HARICI_MODEL_VARSAYILAN = "gpt-4o-mini"
HARICI_TIMEOUT_VARSAYILAN = 120.0
HARICI_TEMPERATURE_VARSAYILAN = 0.2
HARICI_HATA_GOVDE_KAR = 300


def _harici_float(ad, varsayilan, en_az=None):
    """Env'den sonlu float oku; bos/gecersiz/aralik disi -> varsayilan."""
    ham = (os.environ.get(ad, "") or "").strip()
    if not ham:
        return varsayilan
    try:
        x = float(ham.replace(",", "."))
    except (TypeError, ValueError):
        return varsayilan
    if x != x or x in (float("inf"), float("-inf")):
        return varsayilan
    if en_az is not None and x < en_az:
        return varsayilan
    return x


def _icerik_metni(content):
    """choices[0].message.content -> metin: str ya da [{"type":"text","text":...}] listesi."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parcalar = []
        for p in content:
            if isinstance(p, str):
                parcalar.append(p)
            elif isinstance(p, dict) and isinstance(p.get("text"), str):
                parcalar.append(p["text"])
        return "\n".join(parcalar)
    return None


def default_service_files():
    """ivmeX servis bilgisinin (url + password) yazildigi aday dosyalar."""
    out = []
    v = os.environ.get("KOVAN_IVME_SERVICE_JSON", "").strip()
    if v:
        out.append(Path(v).expanduser())
    home = Path.home()
    out += [
        home / ".local" / "state" / "ivmex" / "service.json",
        home / ".local" / "share" / "ivmex" / "service.json",
        home / ".config" / "ivmex" / "service.json",
    ]
    return out


def discover_gateways(service_files=None):
    """Servis dosyalarindan (url, user, password) adaylari dondur (tekrarsiz, sirali)."""
    cands, seen = [], set()
    for p in (service_files if service_files is not None else default_service_files()):
        try:
            d = json.loads(Path(p).read_text(encoding="utf-8"))
        except Exception:
            continue
        if not isinstance(d, dict):
            continue
        url = str(d.get("url") or "").strip().rstrip("/")
        pw = d.get("password") or d.get("token") or ""
        if not pw:
            continue
        if not url:
            url = "http://127.0.0.1:4096"
        user = str(d.get("username") or "").strip() or USER
        key = (url, user, pw)
        if key in seen:
            continue
        seen.add(key)
        cands.append((url, user, pw))
    return cands


class KovanLLM:
    def __init__(self, base=None, poll_interval=0.5, poll_timeout=600, service_files=None):
        self.base = (base or BASE).rstrip("/")
        self.user = USER
        self.pw = PW
        self.poll_interval = poll_interval
        self.poll_timeout = poll_timeout
        self.service_files = service_files  # None -> default_service_files()
        self._discover_done = False
        self._lock = threading.Lock()
        # Harici OpenAI-uyumlu mod: env CALISMA ANINDA okunur (modul sabitleri gateway icin).
        self.api_key = (os.environ.get("KOVAN_LLM_API_KEY", "") or "").strip()
        self.harici = bool(self.api_key)
        self.api_url = ((os.environ.get("KOVAN_LLM_API_URL", "") or "").strip().rstrip("/")
                        or HARICI_API_URL_VARSAYILAN)
        self.model = ((os.environ.get("KOVAN_LLM_MODEL", "") or "").strip()
                      or HARICI_MODEL_VARSAYILAN)
        self.timeout = _harici_float("KOVAN_LLM_TIMEOUT", HARICI_TIMEOUT_VARSAYILAN)
        if self.timeout <= 0:
            self.timeout = HARICI_TIMEOUT_VARSAYILAN
        self.temperature = _harici_float("KOVAN_LLM_TEMPERATURE", HARICI_TEMPERATURE_VARSAYILAN)

    # ------------------------------------------------- harici OpenAI-uyumlu mod
    def _harici_url(self):
        u = self.api_url
        return u if u.endswith("/chat/completions") else u + "/chat/completions"

    @staticmethod
    def _harici_icerik(text, files=None):
        """files yoksa duz metin; varsa [metin, image_url...] (OpenAI chat content bicimi)."""
        if not files:
            return text
        icerik = [{"type": "text", "text": text}]
        for f in files:
            if isinstance(f, dict):
                url = f.get("uri") or f.get("url") or ""
                if not url and isinstance(f.get("image_url"), dict):
                    url = f["image_url"].get("url") or ""
            else:
                url = str(f)
            icerik.append({"type": "image_url", "image_url": {"url": url}})
        return icerik

    def _ask_harici(self, text, files=None):
        """POST {api_url}/chat/completions; istisna firlatmaz, hata alaninda doner."""
        t0 = time.time()
        govde = {"model": self.model,
                 "messages": [{"role": "user", "content": self._harici_icerik(text, files)}],
                 "temperature": self.temperature}
        hata, metin = None, ""
        try:
            req = urllib.request.Request(
                self._harici_url(),
                data=json.dumps(govde).encode("utf-8"),
                headers={"Authorization": "Bearer " + self.api_key,
                         "Content-Type": "application/json"},
                method="POST")
            with urllib.request.urlopen(req, timeout=self.timeout) as r:
                ham = r.read().decode("utf-8", "ignore")
        except urllib.error.HTTPError as e:
            kisa = ""
            try:
                kisa = " ".join(e.read().decode("utf-8", "ignore").split())[:HARICI_HATA_GOVDE_KAR]
            except Exception:
                kisa = ""
            hata = f"http-{e.code}: {kisa}".rstrip()
        except (TimeoutError, socket.timeout):
            hata = "zaman asimi"
        except urllib.error.URLError as e:
            if isinstance(e.reason, (TimeoutError, socket.timeout)):
                hata = "zaman asimi"
            else:
                hata = f"baglanti hatasi: {e.reason}"
        except (OSError, ValueError) as e:
            # OSError: baglanti/red; ValueError: gecersiz URL (orn. semasiz adres)
            hata = f"baglanti hatasi: {e}"
        if hata is None:
            try:
                veri = json.loads(ham)
            except Exception as e:
                hata = f"gecersiz yanit: json ({type(e).__name__}: {e})"
            else:
                try:
                    icerik = veri["choices"][0]["message"]["content"]
                except Exception:
                    icerik = None
                    hata = "gecersiz yanit: choices[0].message.content yok"
                if hata is None:
                    ham_metin = _icerik_metni(icerik)
                    if ham_metin is None:
                        hata = "gecersiz yanit: icerik bicimi taninmadi"
                    else:
                        metin = ham_metin.strip()
        return {"text": metin, "seconds": round(time.time() - t0, 2), "error": hata}

    # ---------------------------------------------------------------- istekler
    def _raw(self, path, body=None, timeout=60):
        h = _basic(self.user, self.pw)
        data = None
        if body is not None:
            h["Content-Type"] = "application/json"
            data = json.dumps(body).encode()
        req = urllib.request.Request(self.base + path, data=data, headers=h,
                                     method="POST" if body is not None else "GET")
        r = urllib.request.urlopen(req, timeout=timeout)
        return json.loads(r.read().decode("utf-8", "ignore"))

    def _try_discover(self, failed):
        """Aktif gateway'a ulasilamiyorsa ivme servis dosyalarindan calisan adresi bul.

        failed: basarisiz istegin denendigi (base, user, pw) ayari. Baska bir is
        parcacigi bu arada ayari zaten degistirdiyse True doner (tekrar dene).
        """
        with self._lock:
            if (self.base, self.user, self.pw) != failed:
                return True
            if self._discover_done:
                return False
            self._discover_done = True
            for url, user, pw in discover_gateways(self.service_files):
                if (url, user, pw) == failed:
                    continue
                try:
                    probe = urllib.request.Request(url + "/api/session", headers=_basic(user, pw))
                    with urllib.request.urlopen(probe, timeout=5) as f:
                        f.read(64)
                except Exception:
                    continue
                self.base, self.user, self.pw = url, user, pw
                print(f"[kovan_llm] gateway kesfedildi: {url}", file=sys.stderr, flush=True)
                return True
            return False

    def _req(self, path, body=None, timeout=60):
        cfg = (self.base, self.user, self.pw)
        try:
            return self._raw(path, body, timeout)
        except urllib.error.HTTPError as e:
            # 401/403: sifre/adres eski olabilir (yeniden baslatma, farkli servis) -> kesif
            if e.code in (401, 403) and self._try_discover(cfg):
                return self._raw(path, body, timeout)
            raise
        except (urllib.error.URLError, OSError):
            # baglanti yok: servis baska portta olabilir -> kesif
            if self._try_discover(cfg):
                return self._raw(path, body, timeout)
            raise

    # ------------------------------------------------------------------ akis
    def new_session(self, directory=None):
        body = {"directory": directory} if directory else {}
        st_data = self._req("/api/session", body)
        d = st_data.get("data", st_data)
        return d["id"]

    def ask(self, text, session_id=None, directory=None, files=None):
        """Tek tur: prompt -> bekleyen yanit -> assistant metni.

        files: istege bagli ek listesi (orn. gorsel: [{"uri": "data:image/png;base64,..."}]).
        Harness API'si `POST /api/session/:id/prompt` govdesinde `files` alanini kabul eder
        (dogrulama: PromptInput.FileAttachment -> "uri" zorunlu; data: URL calisir).
        Harici mod (self.harici): gateway/oturum yerine OpenAI-uyumlu uca tek istek atilir;
        files ogeleri image_url olarak gonderilir (data: URL metni ya da {"uri": ...}).
        """
        if self.harici:
            return self._ask_harici(text, files=files)
        sid = session_id or self.new_session(directory)
        t0 = time.time()
        govde = {"text": text, "delivery": "queue"}
        if files:
            govde["files"] = files
        self._req(f"/api/session/{sid}/prompt", govde)
        deadline = time.time() + self.poll_timeout
        while time.time() < deadline:
            time.sleep(self.poll_interval)
            try:
                msgs = self._req(f"/api/session/{sid}/message")
            except Exception:
                continue
            lst = msgs.get("data", msgs) if isinstance(msgs, dict) else msgs
            idle_after = [m for m in lst if m.get("type") == "idle"
                          and m.get("time", {}).get("created", 0) > t0 * 1000 - 500]
            if idle_after:
                idle = idle_after[0]
                if idle.get("outcome") == "succeeded":
                    assistants = [m for m in lst if m.get("type") == "assistant"
                                  and m.get("time", {}).get("created", 0) > t0 * 1000 - 500]
                    if assistants:
                        last = assistants[-1]
                        texts = [c.get("text", "") for c in last.get("content", [])
                                 if c.get("type") == "text"]
                        return {"text": "\n".join(texts).strip(),
                                "session": sid,
                                "tokens": last.get("tokens", {}),
                                "seconds": round(time.time() - t0, 2)}
                elif idle.get("outcome") in ("failed", "cancelled", "aborted"):
                    return {"text": "", "session": sid, "error": idle.get("outcome"),
                            "seconds": round(time.time() - t0, 2)}
        return {"text": "", "session": sid, "error": "timeout",
                "seconds": round(time.time() - t0, 2)}

    def ask_many(self, texts, workers=4, directory=None):
        """Paralel istekler: her istek kendi oturumunda (harness paralel kosar)."""
        import concurrent.futures as cf
        out = [None] * len(texts)
        with cf.ThreadPoolExecutor(max_workers=workers) as ex:
            futs = {ex.submit(self.ask, t, None, directory): i for i, t in enumerate(texts)}
            for f in cf.as_completed(futs):
                i = futs[f]
                try:
                    out[i] = f.result()
                except Exception as e:
                    out[i] = {"text": "", "error": f"{type(e).__name__}: {e}"}
        return out


if __name__ == "__main__":
    llm = KovanLLM()
    q = sys.argv[1] if len(sys.argv) > 1 else "Tek kelime cevap ver: OK"
    r = llm.ask(q)
    r["base"] = llm.api_url if llm.harici else llm.base
    print(json.dumps(r, ensure_ascii=False)[:800])

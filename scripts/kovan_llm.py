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

HARICI MOD (tasinabilir paket / kullanici kendi anahtari; OpenAI ya da Anthropic uyumlu):
  KOVAN_LLM_API_KEY doluysa gateway (ve kesif) KULLANILMAZ; istek dogrudan
  KOVAN_LLM_API_URL ucuna gider. Protokol KOVAN_LLM_PROTOKOL ile secilir:
    "openai" (varsayilan): {KOVAN_LLM_API_URL}/chat/completions adresine
        Authorization: Bearer <key> ile; govde: model/messages/temperature.
    "anthropic": Anthropic Messages ucu; basliklar x-api-key + anthropic-version
        (2023-06-01) + Content-Type. URL: ".../messages" aynen; ".../v1" -> ".../v1/messages";
        aksi halde ".../v1/messages". Govde: model/max_tokens/messages; files varsa
        icerik bloklari (text + base64 image + url image). Yanitta thinking bloklari
        yoksayilir, type=="text" bloklarinin metinleri "\n" ile birlestirilir; OpenAI
        bicimi (choices[0].message.content) gelirse yedek olarak kabul edilir.
  Env'ler calisma aninda (KovanLLM.__init__) okunur; modul import anindaki
  BASE/USER/PW/AUTH sabitleri yalniz ivmeX gateway yolu icindir:
    KOVAN_LLM_PROTOKOL     "openai" (varsayilan) | "anthropic"
    KOVAN_LLM_API_KEY      anahtar (bos/yalniz bosluk -> gateway yolu, eski davranis)
    KOVAN_LLM_API_URL      taban adres (varsayilan https://api.openai.com/v1)
    KOVAN_LLM_MODEL        model adi (varsayilan gpt-4o-mini)
    KOVAN_LLM_TIMEOUT      saniye (varsayilan 120)
    KOVAN_LLM_TEMPERATURE  sicaklik (varsayilan 0.2; OpenAI protokolu)
    KOVAN_LLM_MAX_TOKENS   Anthropic max_tokens (varsayilan 4096; gecersiz/<=0 -> 4096).
                           Dusunen modellerde (ornek deepseek-v4.1-flash) thinking butcesi bu siniri
                           tuketirse yanitta yalniz thinking blogu gelir ("metin blogu yok" hatasi):
                           uzun promptlarda 16384 gibi buyuk deger ya da KOVAN_LLM_THINKING=disabled.
    KOVAN_LLM_THINKING     "disabled" (anthropic govdesine {"thinking": {"type": "disabled"}} eklenir;
                           dusunme adimini kapatir, yanit belirgin hizlanir) | bos/"default" (parametre
                           gonderilmez; sunucu varsayilani)
  Donus: {"text": metin, "seconds": yuvarlak_sn, "error": None} veya hata durumunda
  istisna firlatmadan {"text": "", "seconds": ..., "error": "<etiket>"}:
    "http-<kod>: <kisa govde>" | "zaman asimi" | "baglanti hatasi: ..." |
    "gecersiz yanit: ..." (Anthropic'te yalniz thinking gelirse:
    "gecersiz yanit: metin blogu yok (max_tokens kucuk olabilir)")

Kullanim:
    from kovan_llm import KovanLLM
    llm = KovanLLM()
    print(llm.ask("Tek kelime: OK"))
"""
import base64, json, os, random, socket, sys, threading, time, urllib.error, urllib.request
from pathlib import Path

# Servis "çok fazla eş zamanlı istek" derse istek düşmez, sırası gelene dek beklenir (en çok ~4 dk).
# Vazgeçmek görsel açıklamalarını kalıcı olarak boş bırakıyordu.
YOGUN_KODLAR = (429, 503, 529)
YOGUN_DENEME = 8
YOGUN_ILK, YOGUN_EN_UZUN = 2.0, 60.0        # sn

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


# --- harici mod varsayilanlari (OpenAI / Anthropic; env'ler calisma aninda okunur) ---
HARICI_API_URL_VARSAYILAN = "https://api.openai.com/v1"
HARICI_MODEL_VARSAYILAN = "gpt-4o-mini"
HARICI_TIMEOUT_VARSAYILAN = 120.0
HARICI_TEMPERATURE_VARSAYILAN = 0.2
HARICI_HATA_GOVDE_KAR = 300
HARICI_PROTOKOL_VARSAYILAN = "openai"
HARICI_PROTOKOLLER = ("openai", "anthropic")
HARICI_MAX_TOKENS_VARSAYILAN = 4096
ANTHROPIC_SURUM = "2023-06-01"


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


def _harici_int(ad, varsayilan, en_az=None):
    """Env'den tamsayi oku; bos/gecersiz/aralik disi -> varsayilan (ust sinir yok)."""
    ham = (os.environ.get(ad, "") or "").strip()
    if not ham:
        return varsayilan
    try:
        x = int(ham)
    except (TypeError, ValueError):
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
        # Harici mod (OpenAI / Anthropic): env CALISMA ANINDA okunur (modul sabitleri gateway icin).
        self.api_key = (os.environ.get("KOVAN_LLM_API_KEY", "") or "").strip()
        self.harici = bool(self.api_key)
        self.protokol = ((os.environ.get("KOVAN_LLM_PROTOKOL", "") or "").strip().lower()
                         or HARICI_PROTOKOL_VARSAYILAN)
        if self.protokol not in HARICI_PROTOKOLLER:
            self.protokol = HARICI_PROTOKOL_VARSAYILAN
        self.api_url = ((os.environ.get("KOVAN_LLM_API_URL", "") or "").strip().rstrip("/")
                        or HARICI_API_URL_VARSAYILAN)
        self.model = ((os.environ.get("KOVAN_LLM_MODEL", "") or "").strip()
                      or HARICI_MODEL_VARSAYILAN)
        self.timeout = _harici_float("KOVAN_LLM_TIMEOUT", HARICI_TIMEOUT_VARSAYILAN)
        if self.timeout <= 0:
            self.timeout = HARICI_TIMEOUT_VARSAYILAN
        self.temperature = _harici_float("KOVAN_LLM_TEMPERATURE", HARICI_TEMPERATURE_VARSAYILAN)
        self.max_tokens = _harici_int("KOVAN_LLM_MAX_TOKENS", HARICI_MAX_TOKENS_VARSAYILAN, en_az=1)
        # "disabled": Anthropic govdesine thinking.type=disabled eklenir (dusunme adimi kapanir).
        self.thinking = (os.environ.get("KOVAN_LLM_THINKING", "") or "").strip().lower()

    # ------------------------------------------------------- harici mod (OpenAI / Anthropic)
    def _harici_url(self):
        u = self.api_url
        return u if u.endswith("/chat/completions") else u + "/chat/completions"

    def _anthropic_url(self):
        """Anthropic Messages URL'i: .../messages aynen; .../v1 -> +/messages; aksi -> +/v1/messages."""
        u = self.api_url
        if u.endswith("/messages"):
            return u
        if u.endswith("/v1"):
            return u + "/messages"
        return u + "/v1/messages"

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

    @staticmethod
    def _anthropic_icerik(text, files=None):
        """files yoksa duz metin; varsa Anthropic icerik bloklari [text, image...].

        data:image/...;base64,... -> {"type":"image","source":{"type":"base64",...}};
        http(s) URL -> {"type":"image","source":{"type":"url",...}}. Taninmayan oge atlanir.
        """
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
            url = str(url or "").strip()
            dusuk = url.lower()
            if dusuk.startswith("data:"):
                i = dusuk.find(";base64,")
                if i > 5:
                    medya = url[5:i]
                    if medya.lower().startswith("image/"):
                        icerik.append({"type": "image", "source": {
                            "type": "base64", "media_type": medya, "data": url[i + 8:]}})
                continue
            if dusuk.startswith("http://") or dusuk.startswith("https://"):
                icerik.append({"type": "image", "source": {"type": "url", "url": url}})
        return icerik

    def _harici_istek(self, text, files=None):
        """Protokole gore (url, govde, basliklar) uretir (ag cagrisi yapmaz)."""
        if self.protokol == "anthropic":
            govde = {"model": self.model,
                     "max_tokens": self.max_tokens,
                     "messages": [{"role": "user", "content": self._anthropic_icerik(text, files)}]}
            if getattr(self, "thinking", "") in ("disabled", "kapali", "off"):
                # Dusunme adimini kapat: dusunen modellerde thinking butcesi max_tokens'i tuketip
                # metin blogu uretmemesini (ve yavasligi) onler. Sunucu parametreyi desteklemezse yok sayar.
                govde["thinking"] = {"type": "disabled"}
            return (self._anthropic_url(), govde,
                    {"x-api-key": self.api_key,
                     "anthropic-version": ANTHROPIC_SURUM,
                     "Content-Type": "application/json"})
        return (self._harici_url(),
                {"model": self.model,
                 "messages": [{"role": "user", "content": self._harici_icerik(text, files)}],
                 "temperature": self.temperature},
                {"Authorization": "Bearer " + self.api_key,
                 "Content-Type": "application/json"})

    @staticmethod
    def _openai_yanit_coz(veri):
        """OpenAI chat/completions yaniti -> (metin, hata, stop_reason).

        stop_reason = choices[0].finish_reason (varsa; orn. "length" = kesilmis yanit).
        """
        try:
            secim = veri["choices"][0]
            icerik = secim["message"]["content"]
        except Exception:
            return "", "gecersiz yanit: choices[0].message.content yok", None
        stop = secim.get("finish_reason") if isinstance(secim, dict) else None
        ham_metin = _icerik_metni(icerik)
        if ham_metin is None:
            return "", "gecersiz yanit: icerik bicimi taninmadi", stop
        return ham_metin.strip(), None, stop

    @staticmethod
    def _anthropic_yanit_coz(veri):
        """Anthropic Messages yaniti -> (metin, hata, stop_reason).

        content listesindeki type=="text" bloklari "\\n" ile birlestirilir; thinking
        bloklari yoksayilir. Text blogu yoksa ve thinking varsa hata doner
        (max_tokens kucuk olabilir). OpenAI bicimi gelirse yedek olarak kabul edilir.
        stop_reason = veri["stop_reason"] (varsa; orn. "max_tokens" = kesilmis yanit).
        """
        icerik = veri.get("content") if isinstance(veri, dict) else None
        stop = veri.get("stop_reason") if isinstance(veri, dict) else None
        if isinstance(icerik, list):
            parcalar, thinking_var = [], False
            for blok in icerik:
                if not isinstance(blok, dict):
                    continue
                tip = blok.get("type")
                if tip == "text":
                    if isinstance(blok.get("text"), str):
                        parcalar.append(blok["text"])
                elif tip in ("thinking", "redacted_thinking"):
                    thinking_var = True
            if parcalar:
                return "\n".join(parcalar).strip(), None, stop
            if thinking_var:
                return "", "gecersiz yanit: metin blogu yok (max_tokens kucuk olabilir)", stop
        # OpenAI bicimi yedek: choices[0].message.content
        try:
            secim = veri["choices"][0]
            oi = secim["message"]["content"]
            if stop is None and isinstance(secim, dict):
                stop = secim.get("finish_reason")
        except Exception:
            if isinstance(icerik, list):
                return "", "gecersiz yanit: metin blogu yok", stop
            return "", "gecersiz yanit: icerik bicimi taninmadi", stop
        metin = _icerik_metni(oi)
        if metin is None:
            return "", "gecersiz yanit: icerik bicimi taninmadi", stop
        return metin.strip(), None, stop

    def _ask_harici(self, text, files=None):
        """Harici uc istegi (protokole gore OpenAI chat/completions ya da Anthropic messages).

        Istisna firlatmaz; hata alaninda doner.
        """
        t0 = time.time()
        url, govde, basliklar = self._harici_istek(text, files)
        for deneme in range(YOGUN_DENEME + 1):
            sonuc, bekle = self._harici_gonder(url, govde, basliklar, t0)
            if bekle is None or deneme == YOGUN_DENEME:
                return sonuc
            # Aynı anda gelenler yine aynı anda denemesin diye süre rastgele dağıtılır
            time.sleep(max(bekle, min(YOGUN_EN_UZUN, YOGUN_ILK * 2 ** deneme) * random.uniform(0.5, 1)))

    def _harici_gonder(self, url, govde, basliklar, t0):
        """Tek istek: (sonuc, bekle). bekle: servis dolu, istek en az bu kadar saniye sonra yeniden denenmeli."""
        hata, metin, bekle = None, "", None
        stop_reason = None
        try:
            req = urllib.request.Request(
                url,
                data=json.dumps(govde).encode("utf-8"),
                headers=basliklar,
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
            if e.code in YOGUN_KODLAR:
                try:
                    bekle = min(YOGUN_EN_UZUN, max(0.0, float((e.headers or {}).get("Retry-After") or 0)))
                except ValueError:
                    bekle = 0.0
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
                if self.protokol == "anthropic":
                    metin, hata, stop_reason = self._anthropic_yanit_coz(veri)
                else:
                    metin, hata, stop_reason = self._openai_yanit_coz(veri)
        sonuc = {"text": metin, "seconds": round(time.time() - t0, 2), "error": hata}
        if stop_reason is not None:
            # D37/G3.6: yanit kesilme nedeni (OpenAI finish_reason / Anthropic stop_reason).
            # "length" / "max_tokens" -> yanit kirpilmis olabilir (batch_extract yeniden dener).
            sonuc["stop_reason"] = stop_reason
        return sonuc, bekle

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
        Harici mod (self.harici): gateway/oturum yerine KOVAN_LLM_PROTOKOL'e gore OpenAI
        chat/completions ya da Anthropic messages ucuna tek istek atilir; files ogeleri
        OpenAI'da image_url, Anthropic'te base64/url image blogu olarak gonderilir
        (data: URL metni ya da {"uri": ...}).
        """
        if self.harici:
            return self._ask_harici(text, files=files)
        sid = session_id or self.new_session(directory)
        t0 = time.time()
        govde = {"text": text, "delivery": "queue"}
        if files:
            govde["files"] = files
        self._req(f"/api/session/{sid}/prompt", govde)
        # Süren oturumda pay bırakılmaz: yarım saniye önce biten ÖNCEKİ cevap yenisi sanılıyordu
        esik = t0 * 1000 - (0 if session_id else 500)
        deadline = time.time() + self.poll_timeout
        while time.time() < deadline:
            time.sleep(self.poll_interval)
            try:
                msgs = self._req(f"/api/session/{sid}/message")
            except Exception:
                continue
            lst = msgs.get("data", msgs) if isinstance(msgs, dict) else msgs
            idle_after = [m for m in lst if m.get("type") == "idle"
                          and m.get("time", {}).get("created", 0) > esik]
            if idle_after:
                idle = idle_after[0]
                if idle.get("outcome") == "succeeded":
                    assistants = [m for m in lst if m.get("type") == "assistant"
                                  and m.get("time", {}).get("created", 0) > esik]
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

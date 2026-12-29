"""KOVAN — uçtan uca cevap hattı (KOVAN-native).

soru -> bge-m3 vektor arama (top 24) -> bge-reranker (700/350 kar pencere, top_k config'ten)
     -> LLM'e alintili pasajlar (baglam butcesi config'ten; varsayilan ~4000/8000 token)
     -> cevap + kaynak listesi

CPU hizli mod (KOVAN_CPU_HIZLI; kovan_paths.cpu_hizli()): CPU'da otomatik acik, GPU'da kapali.
Acikken retrieve 12 aday ister (KOVAN_CPU_CAND 4-24 ile ezilebilir), rerank_puanla pencere
bolmeden tek pencere kullanir, torch CPU iplik sayisi CPU_HIZLI_IPLIK'e sabitlenir.

Ayarlar (<petek>/config.yaml; dosya yoksa/gecersizse varsayilan + uyari — ayarlar()):
  engine                     : graphrag (varsayilan; KOVAN ikinci arama turu) | lightrag
  reranker.top_k_after       : cevaba girecek en iyi chunk sayisi (varsayilan 5)
  query.context_budget_tokens: hedef baglam butcesi (varsayilan 4000)
  query.hard_cap_tokens      : sert tavan (varsayilan 8000; hedef >= olmali)
  query.cache                : cevap onbellegi (varsayilan kapali; acikken
                               outputs/cache/cevap_onbellek.json)

kimlikler.json (<petek>/kimlikler.json; D27/D28):
  {"eserler": {"<slug>": {..., "kullanim": "mevcut"|"acik"|"kisisel"|"belirsiz"}}}
  Varsayilan kapsam "tum": kullanim/lisans etiketi bilgi amaclidir; hicbir eser cevap hattindan
  cikarilmaz (adaylar, prompt ve kaynak listesi tum eserleri kapsar). Eski davranis istege bagli:
  KOVAN_CEVAP_KAPSAM=acik-only -> "kisisel" ve "belirsiz" eserler adaylardan, prompt'tan ve
  kaynak listesinden cikarilir.

Hatalar: KovanLLM error alani dondururse veya bos/yalniz bosluk metin verirse
LLMHatasi firlatilir (sessiz bos cevap yok).

Kullanim:
  py ask_kovan.py "soru"            (tek soru; tam cevap)
  py ask_kovan.py --kisa "soru"     (ilk 900 karakter + not)
  py ask_kovan.py --eval            (altin soru setini kos -> cevap_raporu.md)
"""
import argparse, hashlib, json, os, re, sys, time, unicodedata
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import kovan_paths as kp

ROOT = kp.space_root()
IDXD = ROOT / "index" / "vector"
OUTD = ROOT / "outputs" / "testler"
CARDSD = ROOT / "index" / "fact_cards"
# Model yollari kovan_paths'ten (snapshot hash'i sabitlenmez); yoksa import kirilmaz,
# model yuklenirken acik hata verilir.
MODEL_EMB = kp.resolve_model_dir(kp.MODEL_EMB_REPO, default=None)
MODEL_RR = None  # ilklemede bulunur (kp.reranker_model_dir)
_CARDS = None     # (embeddings, meta) tembel yuklenir
_CARD_SIM_CHUNK = 8192  # cards.npy (float16 mmap) benzerlik hesabi: blok blok float32'ye cevrilir

# Prompt baglam butcesi (6. tur, P0-1): tam metin meta artik 500 kar degil; LLM'e giden baglam
# chunk basina ~1800 kar ile sinirlanir ve toplam tahmini token (kar/4) hedef/sert tavanla korunur.
# Varsayilanlar; config.yaml query.context_budget_tokens / query.hard_cap_tokens ile degisir.
CHUNK_MAX_KAR = 1800      # chunk basina prompt'a girecek en fazla karakter
CHUNK_BAS_KAR = 1200      # uzun chunk'ta korunan bas
CHUNK_SON_KAR = 500       # uzun chunk'ta korunan son
BAGLAM_HEDEF_TOKEN = 4000 # hedef baglam butcesi (tahmini token = kar/4; kartlar dahil)
BAGLAM_SERT_TOKEN = 8000  # sert tavan: asla asilmaz
KAR_PER_TOKEN = 4

# Reranker pencere duzeltmesi (Dalga C): tam metin meta sonrasi CrossEncoder(max_length=512) uzun
# chunk'ta skorlari cokertiyordu (xtra17: 0.8461 -> 0.0213). Her aday W=700 kar / adim=350 kar
# pencerelere bolunur, tum (soru, pencere) ciftleri tek predict'te skorlanir; aday skoru = max.
RERANK_PENCERE_KAR = 700
RERANK_ADIM_KAR = 350

# --- CPU hizli mod (KOVAN_CPU_HIZLI; kovan_paths.cpu_hizli()) -------------------------
# GPU'suz PC'de anlamsal arama saniyelerce suruyor (reranker CPU'da pahali). CPU hizli modda:
#   - retrieve varsayilan aday sayisi 24 yerine 12 (KOVAN_CPU_CAND ile 4-24 arasi ezilebilir)
#   - rerank_puanla pencereye bolmez: metin basina TEK pencere ([metin]) -> cand=12 tek predict
#   - torch CPU iplik sayisi CPU_HIZLI_IPLIK'e sabitlenir (ilk model yuklemesinde bir kez)
# GPU modunda (cpu_hizli() kapali) hicbir davranis degismez.
CAND_VARSAYILAN = 24
CAND_CPU_HIZLI = 12
CPU_CAND_ENV = "KOVAN_CPU_CAND"
CPU_CAND_ALT = 4
CPU_CAND_UST = 24
# aero-control CPU iplik deneyi (tek pencere cand=12; 8/12/16/20/28 -> genel medyan
# 6.45/6.04/4.17/3.68/3.91 sn): 20 en iyi; mantiksal cekirdek sayisini asmaz (asagida).
CPU_HIZLI_IPLIK = 20

# --- H15: config.yaml ayarlari -------------------------------------------------
TOP_K_VARSAYILAN = 5
MOTOR_ALIAS = {
    "graphrag": "graphrag", "kovan": "graphrag", "native": "graphrag",
    "ikinci-tur": "graphrag", "ikinci_tur": "graphrag", "lightrag": "lightrag",
}
AYAR_VARSAYILAN = {
    "motor": "graphrag",
    "top_k": TOP_K_VARSAYILAN,
    "baglam_hedef_token": BAGLAM_HEDEF_TOKEN,
    "baglam_sert_token": BAGLAM_SERT_TOKEN,
    "onbellek": False,
}

# --- H5: kisa cikti ------------------------------------------------------------
KISA_KAR = 900
KISA_NOT = "\n… (kısaltıldı; tam cevap için --kisa kullanmayın)"

# --- kimlikler.json: cevap hatti kapsami (D27/D28/D33; S-1) -----------------------
# Varsayilan kapsam "tum": kullanim/lisans etiketi bilgi amaclidir; cevap hattinda filtre YOK.
# KOVAN_CEVAP_KAPSAM=acik-only -> eski davranis (kisisel/belirsiz eserler cevap disi).
KULLANIM_DISI = frozenset()                       # varsayilan: cevap disi kullanim yok (bos)
KULLANIM_DISI_ACIK = ("kisisel", "belirsiz")      # KOVAN_CEVAP_KAPSAM=acik-only eski davranis
KAPSAM_ENV = "KOVAN_CEVAP_KAPSAM"
KAPSAM_ACIK_ONLY = "acik-only"


def cevap_kapsami():
    """Cevap hatti kapsami: 'tum' (varsayilan) | 'acik-only' (KOVAN_CEVAP_KAPSAM=acik-only eski)."""
    ham = str(os.environ.get(KAPSAM_ENV) or "").strip().lower().replace("_", "-")
    return KAPSAM_ACIK_ONLY if ham in ("acik-only", "acikonly", "acik") else "tum"


class LLMHatasi(Exception):
    """LLM hata alani dondurdu veya bos/yalniz bosluk metin verdi (H2).

    Sessizce bos cevaba donusmesin diye answer() bunu firlatir; ask_hibrit
    motor="HATA-LLM" olarak dondurur.
    """

    def __init__(self, mesaj, seconds=None):
        super().__init__(str(mesaj))
        self.error = str(mesaj)
        self.seconds = seconds


def _config_yolu(root=None):
    return (Path(root) if root is not None else ROOT) / "config.yaml"


def _sinirli_tam_sayi(v, alt, ust):
    if isinstance(v, bool) or not isinstance(v, int):
        return None
    if v < alt or v > ust:
        return None
    return v


def ayarlar(root=None):
    """Petek config.yaml -> cevap hatti ayarlari (H15).

    Donen dict: {"motor", "top_k", "baglam_hedef_token", "baglam_sert_token",
                 "onbellek", "uyarilar"}.
    - Dosya yoksa: varsayilanlar, uyari yok (geriye uyumlu).
    - Gecersiz deger: ilgili anahtar varsayilana duser, "uyarilar" listesine aciklama eklenir.
    """
    a = dict(AYAR_VARSAYILAN)
    a["uyarilar"] = []
    p = _config_yolu(root)
    if not p.is_file():
        return a
    try:
        import yaml
        veri = yaml.safe_load(p.read_text(encoding="utf-8", errors="replace"))
    except Exception as e:
        a["uyarilar"].append(f"config.yaml okunamadi ({type(e).__name__}: {e}); varsayilanlar kullanildi")
        return a
    if veri is None:
        return a
    if not isinstance(veri, dict):
        a["uyarilar"].append("config.yaml gecerli bir esleme degil; varsayilanlar kullanildi")
        return a

    # engine -> motor
    if "engine" in veri and veri.get("engine") is not None:
        ham = str(veri.get("engine")).strip().lower()
        if ham in MOTOR_ALIAS:
            a["motor"] = MOTOR_ALIAS[ham]
        else:
            a["uyarilar"].append(
                f"config.yaml engine={veri.get('engine')!r} gecersiz (graphrag|lightrag); "
                "varsayilan 'graphrag' kullanildi")

    # reranker.top_k_after -> top_k
    rr = veri.get("reranker")
    if isinstance(rr, dict):
        if "top_k_after" in rr:
            x = _sinirli_tam_sayi(rr.get("top_k_after"), 1, 20)
            if x is None:
                a["uyarilar"].append(
                    f"config.yaml reranker.top_k_after={rr.get('top_k_after')!r} gecersiz (1-20 tam sayi); "
                    f"varsayilan {TOP_K_VARSAYILAN} kullanildi")
            else:
                a["top_k"] = x
    elif rr is not None:
        a["uyarilar"].append("config.yaml reranker bir esleme degil; varsayilan top_k kullanildi")

    # query.* -> baglam butcesi + onbellek
    qd = veri.get("query")
    if isinstance(qd, dict):
        if "context_budget_tokens" in qd:
            x = _sinirli_tam_sayi(qd.get("context_budget_tokens"), 100, 200000)
            if x is None:
                a["uyarilar"].append(
                    f"config.yaml query.context_budget_tokens={qd.get('context_budget_tokens')!r} gecersiz "
                    f"(100-200000 tam sayi); varsayilan {BAGLAM_HEDEF_TOKEN} kullanildi")
            else:
                a["baglam_hedef_token"] = x
        if "hard_cap_tokens" in qd:
            x = _sinirli_tam_sayi(qd.get("hard_cap_tokens"), 100, 400000)
            if x is None or x < a["baglam_hedef_token"]:
                a["uyarilar"].append(
                    f"config.yaml query.hard_cap_tokens={qd.get('hard_cap_tokens')!r} gecersiz "
                    f"(hedef >= {a['baglam_hedef_token']} olmali); varsayilan {BAGLAM_SERT_TOKEN} kullanildi")
            else:
                a["baglam_sert_token"] = x
        if "cache" in qd:
            v = qd.get("cache")
            if isinstance(v, bool):
                a["onbellek"] = v
            elif isinstance(v, str) and v.strip().lower() in ("true", "1", "yes", "on"):
                a["onbellek"] = True
            elif isinstance(v, str) and v.strip().lower() in ("false", "0", "no", "off"):
                a["onbellek"] = False
            else:
                a["uyarilar"].append(
                    f"config.yaml query.cache={v!r} gecersiz (true|false); varsayilan false kullanildi")
    elif qd is not None:
        a["uyarilar"].append("config.yaml query bir esleme degil; varsayilanlar kullanildi")

    if a["baglam_sert_token"] < a["baglam_hedef_token"]:
        a["baglam_sert_token"] = a["baglam_hedef_token"]
    return a


# --- kimlikler.json filtresi ------------------------------------------------------
def _kullanim_norm(s):
    s = str(s or "").strip().casefold()
    s = s.translate(str.maketrans({"ı": "i", "İ": "i", "ş": "s", "ç": "c", "ö": "o", "ü": "u", "ğ": "g"}))
    s = unicodedata.normalize("NFKD", s)
    return "".join(c for c in s if not unicodedata.combining(c)).strip()


def kimlikler_oku(root=None):
    """<root>/kimlikler.json -> eserler sozlugu; dosya yok/bozuksa None."""
    try:
        p = (Path(root) if root is not None else ROOT) / "kimlikler.json"
        if not p.is_file():
            return None
        veri = json.loads(p.read_text(encoding="utf-8", errors="replace"))
    except Exception:
        return None
    if not isinstance(veri, dict):
        return None
    es = veri.get("eserler")
    return es if isinstance(es, dict) else None


def kullanilamaz_eserler(root=None):
    """Cevap uretiminde kullanilamayacak eser slug'lari.

    Varsayilan kapsam "tum" (D27/D28/D33): kullanım/lisans etiketi bilgi amacli oldugundan filtre
    YOKTUR -> bos kume (kimlikler.json'daki kisisel/belirsiz eserler de cevap hattindadir).
    KOVAN_CEVAP_KAPSAM=acik-only -> eski davranis: kullanim: kisisel | belirsiz eserler cevap disi.
    kimlikler.json yoksa bos kume (geriye uyumlu).
    """
    dis = set(KULLANIM_DISI or ())
    if cevap_kapsami() == KAPSAM_ACIK_ONLY:
        dis |= set(KULLANIM_DISI_ACIK)
    if not dis:
        return set()
    es = kimlikler_oku(root)
    if not es:
        return set()
    out = set()
    for slug, kayit in es.items():
        if not isinstance(kayit, dict):
            continue
        if _kullanim_norm(kayit.get("kullanim")) in dis:
            out.add(str(slug).strip())
    return out


def eser_kullanilabilir(slug, dis=None):
    if dis is None:
        dis = kullanilamaz_eserler()
    return str(slug or "").strip() not in dis


def hit_filtrele(hits, dis=None, root=None):
    """hits: [(meta, skor)] -> kullanilamaz eserlere ait adaylari cikarir."""
    hits = list(hits or [])
    if dis is None:
        dis = kullanilamaz_eserler(root)
    if not dis:
        return hits
    return [(mt, sc) for mt, sc in hits if str((mt or {}).get("book") or "").strip() not in dis]


def kart_kullanilabilir(kart, dis):
    if not dis:
        return True
    kitaplar = str((kart or {}).get("books") or "")
    for b in re.split(r"[,\s]+", kitaplar):
        if b.strip() in dis:
            return False
    return True


def kart_filtrele(cards, dis=None, root=None):
    """cards: [(kart, skor)] -> kitaplarindan biri kullanilamaz ise karti cikarir."""
    cards = list(cards or [])
    if dis is None:
        dis = kullanilamaz_eserler(root)
    if not dis:
        return cards
    return [(cd, sc) for cd, sc in cards if kart_kullanilabilir(cd, dis)]


def kart_birlestir(ana, ek):
    """Iki kart listesini ada gore tekillestirip skora gore (buyuk once) siralar."""
    out, adlar = [], set()
    for cd, sc in list(ana or []) + list(ek or []):
        ad = str((cd or {}).get("name") or "").strip().lower()
        if ad and ad in adlar:
            continue
        if ad:
            adlar.add(ad)
        out.append((cd, sc))

    def _sc(x):
        try:
            return float(x[1])
        except Exception:
            return 0.0
    out.sort(key=lambda x: -_sc(x))
    return out


# --- atif denetimi (H9) -----------------------------------------------------------
ATIF_RE = re.compile(r"\[([^\[\]\n]{1,80})\]")
# Etiket: K/G'den once harf/rakam/alt cizgi GELMEZ -> "[K1, Örnek 7-2]" icindeki "k 7"
# YANLISLIKLA K7 sayilmaz (D8 gerileme xtra14 yanlis pozitifi, 2026-12-26). Gecerli: [K1], [K1, K4], [G2].
ATIF_ETIKET_RE = re.compile(r"(?<!\w)([KG])\s*(\d+)")


def atif_denetle(txt, k_sayi, g_sayi=None):
    """Metindeki [K#]/[G#] atiflarini verilen kaynak sayilariyla karsilastirir.

    k_sayi: prompt'a giren K blogu sayisi; g_sayi: G blogu sayisi (None -> G denetimi yapilmaz).
    Donen: gecersiz atif etiketleri, sirayla ve tekrarsiz (orn. ["[K9]"]).
    """
    try:
        k_sinir = max(0, int(k_sayi))
    except Exception:
        k_sinir = 0
    g_sinir = None
    if g_sayi is not None:
        try:
            g_sinir = max(0, int(g_sayi))
        except Exception:
            g_sinir = 0
    gecersiz, seen = [], set()
    for ic in ATIF_RE.findall(str(txt or "")):
        for harf, num in ATIF_ETIKET_RE.findall(ic.upper()):
            n = int(num)
            if harf == "K":
                gecerli = 1 <= n <= k_sinir
            else:
                gecerli = True if g_sinir is None else (1 <= n <= g_sinir)
            if not gecerli:
                et = f"[{harf}{n}]"
                if et not in seen:
                    seen.add(et)
                    gecersiz.append(et)
    return gecersiz


def atif_listesi(txt):
    """Metindeki [K#]/[G#] atif etiketleri (sirali, tekrarsiz; gecerlilik denetimi yapmaz)."""
    out, seen = [], set()
    for ic in ATIF_RE.findall(str(txt or "")):
        for harf, num in ATIF_ETIKET_RE.findall(ic.upper()):
            et = f"[{harf}{int(num)}]"
            if et not in seen:
                seen.add(et)
                out.append(et)
    return out


def atif_var_mi(txt):
    """Metinde herhangi bir [K#]/[G#] atfi var mi? (gecerlilik denetimi yapmaz)"""
    return bool(atif_listesi(txt))


def gecerli_atif_var_mi(txt, k_sayi=None, g_sayi=None):
    """Metinde verilen kaynak araliginda en az bir gecerli [K#]/[G#] atfi var mi?

    k_sayi None -> K siniri yok (n>=1 olan her [K#] gecerli); g_sayi None -> G siniri yok.
    Verilen sinirlar icinde (1 <= n <= sinir) en az bir atif varsa True.
    """
    def _sinir(x):
        if x is None:
            return None
        try:
            return max(0, int(x))
        except Exception:
            return 0
    ks, gs = _sinir(k_sayi), _sinir(g_sayi)
    for et in atif_listesi(txt):
        harf, n = et[1], int(et[2:-1])
        if n < 1:
            continue
        if harf == "K" and (ks is None or n <= ks):
            return True
        if harf == "G" and (gs is None or n <= gs):
            return True
    return False


UYARI_ATIF_YOK = "UYARI: cevapta kaynak atfı yok ([K#]/[G#] bulunamadı)"


def etiket_kur(txt, k_sayi, g_sayi, ret=False, tur=1):
    """(etiket, gecersiz, atifsiz, uyari) — native/ret etiketi + atif denetimi (ortak mantik).

    - ret: [MOTOR: KOVAN-ret — kaynak yetersiz]; ret cevabinda atif uyarisi CIKMAZ.
    - gecersiz atif: [MOTOR: KOVAN-native — UYARI: geçersiz atıf [K9]] + uyari metni.
    - ret degil, gecersiz atif yok ve hic [K#]/[G#] atfi yok: atifsiz=True,
      [MOTOR: KOVAN-native — UYARI: kaynak atfı yok] + uyari=UYARI_ATIF_YOK (gecerli sayilmaz;
      gecersiz_atif listesine yazilmaz).
    """
    gecersiz = atif_denetle(txt, k_sayi, g_sayi)
    atifsiz = bool(not ret and not gecersiz and not atif_var_mi(txt))
    uyari = None
    if ret:
        etiket = "[MOTOR: KOVAN-ret — kaynak yetersiz]"
    elif gecersiz:
        etiket = f"[MOTOR: KOVAN-native — UYARI: geçersiz atıf {', '.join(gecersiz)}]"
        aralik = f"K1-K{k_sayi}" + (f", G1-G{g_sayi}" if g_sayi else "")
        uyari = f"UYARI: geçersiz atıf: {', '.join(gecersiz)} (verilen kaynak: {aralik})"
    elif atifsiz:
        etiket = ("[MOTOR: KOVAN-native — UYARI: kaynak atfı yok]" if tur == 1
                  else "[MOTOR: KOVAN-native · 2. tur — UYARI: kaynak atfı yok]")
        uyari = UYARI_ATIF_YOK
    else:
        etiket = "[MOTOR: KOVAN-native]" if tur == 1 else "[MOTOR: KOVAN-native · 2. tur]"
    return etiket, gecersiz, atifsiz, uyari


def kisa_metin(txt, sinir=KISA_KAR):
    """--kisa: ilk `sinir` karakter + kesildigi notu (H5). Kisa metin aynen doner."""
    txt = txt or ""
    if len(txt) <= int(sinir):
        return txt
    return txt[:int(sinir)] + KISA_NOT


def pencere_bol(text, W=RERANK_PENCERE_KAR, stride=RERANK_ADIM_KAR):
    """Metni W karakterlik, stride adimli kayan pencerelere boler (reranker icin).

    - len(text) <= W ise [text] (bos metin -> [""]).
    - Degilse start = 0, stride, 2*stride, ...; her pencere text[start:start+W]; son pencere
      metnin sonunu icerir (start + W >= len(text) olunca durur; sonsuz dongu yok).
    - Orn. 1200 kar, W=500, stride=250 -> 4 pencere: 0-500, 250-750, 500-1000, 750-1200.
    """
    W, stride = int(W), int(stride)
    if W <= 0 or stride <= 0:
        raise ValueError(f"W ve stride pozitif olmali: W={W}, stride={stride}")
    text = text or ""
    n = len(text)
    if n <= W:
        return [text]
    out = []
    start = 0
    while start < n:
        out.append(text[start:start + W])
        if start + W >= n:
            return out
        start += stride
    # buraya yalnizca stride >= W ise (atlamali) gelinir: son pencere metnin sonunu kapsasin
    if out:
        son = text[max(0, n - W):n]
        if son != out[-1]:
            out.append(son)
    return out


def rerank_puanla(rr, q, metinler):
    """Reranker'i pencere bazli calistirir (saf yardimci; rr.predict disinda yan etki yok).

    Normal mod: her metin pencere_bol ile W=700/adim=350 pencerelere bolunur; tum (q, pencere)
    ciftleri TEK rr.predict(pairs, show_progress_bar=False) cagrisinda skorlanir. Donen skor her
    metin icin pencerelerinin MAKSIMUMUDUR (uzun chunk'in kuyrugundaki kanit 512 token sinirina
    takilmaz).
    CPU hizli mod (kovan_paths.cpu_hizli()): pencere bolme yok; her metin tek parca ([metin])
    olarak skorlanir (pairs == len(metinler), skor = tam metnin skoru).
    Donen: float listesi, uzunluk = len(metinler).
    """
    metinler = list(metinler)
    if not metinler:
        return []
    tek_pencere = kp.cpu_hizli()
    pairs, araliklar = [], []
    for metin in metinler:
        parcalar = [metin or ""] if tek_pencere else pencere_bol(metin)
        bas = len(pairs)
        pairs.extend((q, p) for p in parcalar)
        araliklar.append((bas, len(pairs)))
    ham = rr.predict(pairs, show_progress_bar=False)
    ham = np.asarray(ham, dtype=np.float32).reshape(-1)
    out = []
    for bas, son in araliklar:
        out.append(float(ham[bas:son].max()) if son > bas else 0.0)
    return out


_CPU_IPLIK_UYGULANDI = False


def cpu_hizli_iplik_sayisi():
    """CPU hizli modda torch'a verilecek iplik sayisi: CPU_HIZLI_IPLIK, cekirdek sayisini asmaz."""
    try:
        n = int(os.cpu_count() or CPU_HIZLI_IPLIK)
    except Exception:
        n = CPU_HIZLI_IPLIK
    return max(1, min(int(CPU_HIZLI_IPLIK), n))


def cpu_hizli_iplik_ayarla():
    """CPU hizli modda torch CPU iplik sayisini ayarlar (ilk model yuklemesinde bir kez).

    CPU hizli mod kapaliysa (GPU yolu) hicbir sey yapmaz; torch ancak gerektiginde yuklenir.
    """
    global _CPU_IPLIK_UYGULANDI
    if not kp.cpu_hizli():
        return False
    if _CPU_IPLIK_UYGULANDI:
        return True
    _CPU_IPLIK_UYGULANDI = True
    try:
        import torch
        torch.set_num_threads(cpu_hizli_iplik_sayisi())
    except Exception:
        pass
    return True


def rerank_model():
    global MODEL_RR
    if MODEL_RR is None:
        cpu_hizli_iplik_ayarla()
        from sentence_transformers import CrossEncoder
        rr_dir = str(kp.reranker_model_dir())
        MODEL_RR = CrossEncoder(rr_dir, device=kp.device(), max_length=512)
    return MODEL_RR


_MODEL_EMB_OBJ = None


def emb_model():
    global _MODEL_EMB_OBJ
    if _MODEL_EMB_OBJ is None:
        cpu_hizli_iplik_ayarla()
        from sentence_transformers import SentenceTransformer
        emb_dir = str(MODEL_EMB or kp.embedding_model_dir())
        _MODEL_EMB_OBJ = SentenceTransformer(emb_dir, device=kp.device())
        _MODEL_EMB_OBJ.max_seq_length = 512
    return _MODEL_EMB_OBJ


def _cpu_cand_env():
    """KOVAN_CPU_CAND (4-24 tam sayi); tanimsiz/gecersiz/aralik disi ise None."""
    ham = (os.environ.get(CPU_CAND_ENV, "") or "").strip()
    if not ham:
        return None
    try:
        x = int(ham)
    except ValueError:
        return None
    if x < CPU_CAND_ALT or x > CPU_CAND_UST:
        return None
    return x


def aday_sayisi(cand=None):
    """retrieve'in reranker'a verecegi aday sayisi.

    cand acikca verilmisse ona uyulur. Verilmemisse: CPU hizli modda CAND_CPU_HIZLI (12),
    KOVAN_CPU_CAND (4-24) gecerliyse onu ezer; normal modda CAND_VARSAYILAN (24).
    """
    if cand is not None:
        return int(cand)
    if kp.cpu_hizli():
        return _cpu_cand_env() or CAND_CPU_HIZLI
    return CAND_VARSAYILAN


_INDEKS = {"anahtar": None, "E": None, "meta": None}


def _indeks_anahtari():
    out = []
    for ad in ("_all.npy", "_all.meta.jsonl"):
        st = (IDXD / ad).stat()
        out.append((str(IDXD / ad), st.st_mtime_ns, st.st_size))
    return tuple(out)


def indeks_yukle():
    """(E, meta) vektor indeksi; surec boyunca bellekte tutulur, dosyalar degisince yeniden okunur."""
    anahtar = _indeks_anahtari()
    if _INDEKS["anahtar"] == anahtar:
        return _INDEKS["E"], _INDEKS["meta"]
    _INDEKS.update(anahtar=None, E=None, meta=None)   # eskisini once birak (iki kopya tutma)
    E = np.load(IDXD / "_all.npy")
    with open(IDXD / "_all.meta.jsonl", encoding="utf-8") as f:
        meta = [json.loads(l) for l in f if l.strip()]
    if len(meta) != int(E.shape[0]):
        raise ValueError(f"_all.meta.jsonl satir sayisi ({len(meta)}) != _all.npy satir sayisi ({E.shape[0]})")
    if _indeks_anahtari() == anahtar:                 # okurken degistiyse onbellege alma
        _INDEKS.update(anahtar=anahtar, E=E, meta=meta)
    return E, meta


def retrieve(q, top_k=None, cand=None):
    """Vektor arama + reranker; top_k None ise config.yaml reranker.top_k_after (yoksa 5).

    cand None ise aday_sayisi() (normal 24; CPU hizli modda 12 / KOVAN_CPU_CAND).
    """
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    if top_k is None:
        top_k = ayarlar()["top_k"]
    cand = aday_sayisi(cand)
    E, meta = indeks_yukle()
    m = emb_model()
    qv = m.encode([q], normalize_embeddings=True).astype(np.float32)[0]
    sims = E @ qv
    dis = kullanilamaz_eserler()
    sira = np.argsort(-sims)
    if dis:
        top = [int(i) for i in sira if str(meta[int(i)].get("book") or "").strip() not in dis][:cand]
    else:
        top = sira[:cand]
    rr = rerank_model()
    texts = [meta[i]["text"] for i in top]
    scores = rerank_puanla(rr, q, texts)
    order = np.argsort(-np.asarray(scores))[:top_k]
    return [(meta[top[i]], float(scores[i])) for i in order]


def _cards_data():
    """Kaldıraç 3: fact-card indeksi (cards.npy + cards.jsonl) — yoksa None.

    cards.npy float16 (veya eski float32) olabilir; mmap ile okunur, satır sırası cards.jsonl ile aynıdır.
    """
    global _CARDS
    if _CARDS is None:
        npy = CARDSD / "cards.npy"
        js = CARDSD / "cards.jsonl"
        if not (npy.exists() and js.exists()):
            _CARDS = (None, None)
        else:
            E = np.load(npy, mmap_mode="r")
            with open(js, encoding="utf-8") as f:
                meta = [json.loads(l) for l in f]
            _CARDS = (E, meta)
    return _CARDS


def _card_sims(E, qv, chunk=_CARD_SIM_CHUNK):
    """E (n×d, mmap; float16/float32) @ qv (float32) → float32 benzerlik vektoru.

    Blok blok float32'ye çevrilir: float16 mmap tümüyle belleğe yüklenmez, matmul float32'de yapılır.
    """
    n = int(E.shape[0])
    out = np.empty(n, dtype=np.float32)
    step = max(1, int(chunk))
    for s in range(0, n, step):
        blk = np.asarray(E[s:s + step], dtype=np.float32)
        out[s:s + blk.shape[0]] = blk @ qv
    return out


def retrieve_cards(q, top_k=3, cand=12, esik=0.05):
    """Soruya en yakin graf varlik kartlari: embed -> on-secim -> rerank -> esik.

    Varsayilan kapsam tum: kart elenmez. KOVAN_CEVAP_KAPSAM=acik-only iken kimlikler.json'da
    kisisel/belirsiz isaretli kitaplara dayanan kartlar elenir.
    """
    E, meta = _cards_data()
    if E is None:
        return []
    m = emb_model()
    qv = m.encode([q], normalize_embeddings=True).astype(np.float32)[0]
    sims = _card_sims(E, qv)
    dis = kullanilamaz_eserler()
    sira = np.argsort(-sims)
    if dis:
        top = [int(i) for i in sira if kart_kullanilabilir(meta[int(i)], dis)][:cand]
    else:
        top = sira[:cand]
    rr = rerank_model()
    texts = [meta[i]["text"] for i in top]
    scores = rerank_puanla(rr, q, texts)
    order = np.argsort(-np.asarray(scores))[:top_k]
    return [(meta[top[i]], float(scores[i])) for i in order if float(scores[i]) >= esik]


def _persona():
    p = ROOT / "persona.md"
    return p.read_text(encoding="utf-8").strip() if p.exists() else ""


GOREV_METNI = ("GOREV: Asagidaki kaynak parcalarina DAYANARAK soruyu cevapla. "
               "Cevabinda kullandigin parcalari [K1], [K2] gibi isaret et. "
               "Graf bilgi kartlari ([G1], [G2]...) yapisal ozet sunar; onlardan yararlanirsan [G#] ile isaret et. "
               "Kaynaklarda olmayan bilgiyi uydurma; yoksa 'kaynaklarda yok' de. "
               "Kaynak gostergesi olarak daima [K1]/[K2]... (ve gerekirse [G1]...) bicimini kullan.")


def _chunk_kirp(metin, max_kar=CHUNK_MAX_KAR, bas=CHUNK_BAS_KAR, son=CHUNK_SON_KAR):
    """Chunk metnini prompt icin kirpar: kisa chunk TAM; uzun chunk bas 1200 + "\\n…\\n" + son 500."""
    metin = metin or ""
    if len(metin) <= max_kar:
        return metin
    return metin[:bas] + "\n…\n" + metin[-son:]


def _tahmini_token(kar):
    """Kaba token tahmini: karakter / 4 (yukari yuvarlanir)."""
    return (int(kar) + KAR_PER_TOKEN - 1) // KAR_PER_TOKEN


def _baglam_kur(hits, cards=None, hedef_token=None, sert_token=None):
    """LLM prompt baglamini (K ve G bloklarini) butceye gore kurar (saf; model/LLM cagirmaz).

    - Chunk basina en cok ~1800 kar: kisa chunk tam, uzun chunk bas 1200 + "\\n…\\n" + son 500.
    - Tahmini token = toplam baglam karakteri / 4 (blok etiketleri ve kartlar dahil).
    - hedef_token/sert_token None ise config.yaml'dan (yoksa 4000/8000) okunur.
    - Hedef ~4000 token: asilirsa en dusuk skorlu chunk/kart (siralamanin sonu) disarida birakilir;
      en iyi chunk (K1) korunur, kartlar da dusuk skorluysa dusurulebilir. Sert tavan 8000 token.
    - Kalan bloklar sirasi korunur ve [K1]..[Kn] / [G1]..[Gm] olarak ardil numaralanir.
    Donen: {"bloklar", "gbloklar", "tahmini_token", "kar", "hit_sayisi", "kart_sayisi",
            "hit_toplam", "kart_toplam", "hit_idx", "kart_idx"}
    """
    if hedef_token is None or sert_token is None:
        ay = ayarlar()
        if hedef_token is None:
            hedef_token = ay["baglam_hedef_token"]
        if sert_token is None:
            sert_token = ay["baglam_sert_token"]
    hits = list(hits or [])
    cards = list(cards or [])
    h_parca = []
    for mt, _sc in hits:
        src = f"{mt['book']} s.{mt['p0']}-{mt['p1']}" if mt.get("p0") else f"{mt['book']}"
        h_parca.append((src, _chunk_kirp(mt.get("text", ""))))
    g_parca = []
    for cd, _cs in cards:
        g_parca.append((f"({cd['name']} — {cd['type']}; kaynak: {cd.get('books', '')})", cd.get("text", "")))

    def _skor(x):
        try:
            return float(x[1])
        except Exception:
            return 0.0
    h_skor = [_skor(x) for x in hits]
    c_skor = [_skor(x) for x in cards]
    h_aktif = [True] * len(h_parca)
    g_aktif = [True] * len(g_parca)

    def _bloklari_kur():
        bloklar = []
        n = 0
        for i, a in enumerate(h_aktif):
            if a:
                n += 1
                src, txt = h_parca[i]
                bloklar.append(f"[K{n}] ({src}) {txt}")
        gbloklar = []
        m = 0
        for j, a in enumerate(g_aktif):
            if a:
                m += 1
                etiket, txt = g_parca[j]
                gbloklar.append(f"[G{m}] {etiket} {txt}")
        return bloklar, gbloklar

    def _kar_hesap():
        bloklar, gbloklar = _bloklari_kur()
        tumu = bloklar + gbloklar
        return sum(len(x) for x in tumu) + 2 * max(0, len(tumu) - 1)

    def _dusur():
        adaylar = []
        for i, a in enumerate(h_aktif):
            if a and i > 0:  # en iyi chunk (K1) korunur
                adaylar.append((h_skor[i], 1, -i))
        for j, a in enumerate(g_aktif):
            if a:
                adaylar.append((c_skor[j], 0, -j))  # esitlikte kart once, sonra sonda olan duser
        if not adaylar:
            return False
        _skor_d, tur, neg = min(adaylar)
        idx = -neg
        if tur == 0:
            g_aktif[idx] = False
        else:
            h_aktif[idx] = False
        return True

    while _tahmini_token(_kar_hesap()) > hedef_token:
        if not _dusur():
            break
    while _tahmini_token(_kar_hesap()) > sert_token:
        if not _dusur():
            # yalniz K1 kaldi: metnini sert tavanin altina kirp (normalde olmaz; guvenlik)
            for i, a in enumerate(h_aktif):
                if a:
                    src, txt = h_parca[i]
                    izin = max(0, sert_token * KAR_PER_TOKEN - len(f"[K1] ({src}) "))
                    if len(txt) > izin:
                        h_parca[i] = (src, txt[:izin])
            break
    bloklar, gbloklar = _bloklari_kur()
    tumu = bloklar + gbloklar
    kar = sum(len(x) for x in tumu) + 2 * max(0, len(tumu) - 1)
    hit_idx = [i for i, a in enumerate(h_aktif) if a]
    kart_idx = [j for j, a in enumerate(g_aktif) if a]
    return {"bloklar": bloklar, "gbloklar": gbloklar, "tahmini_token": _tahmini_token(kar),
            "kar": int(kar), "hit_sayisi": len(bloklar), "kart_sayisi": len(gbloklar),
            "hit_toplam": len(hits), "kart_toplam": len(cards),
            "hit_idx": hit_idx, "kart_idx": kart_idx}


def _prompt_ve_baglam(q, hits, cards=None, persona="", hedef_token=None, sert_token=None):
    """(prompt, baglam): LLM prompt'unu ve kullanilan blok bilgisini birlikte dondurur."""
    baglam = _baglam_kur(hits, cards, hedef_token, sert_token)
    parts = []
    if persona:
        parts.append(persona + "\n\n---")
    parts.append(GOREV_METNI)
    parts.append("\n\n".join(baglam["bloklar"]))
    if baglam["gbloklar"]:
        parts.append("GRAF BILGI KARTLARI:\n" + "\n".join(baglam["gbloklar"]))
    parts.append(f"SORU: {q}")
    return "\n\n".join(parts), baglam


def _prompt_kur(q, hits, cards=None, persona=""):
    """LLM prompt'unu kurar (saf; LLM cagirmaz). Cikti bicimi eski answer() ile aynidir."""
    return _prompt_ve_baglam(q, hits, cards, persona)[0]


# --- cevap onbellegi (config.yaml query.cache) -----------------------------------
ONBELLEK_DOSYA = Path("outputs") / "cache" / "cevap_onbellek.json"
ONBELLEK_SINIR = 1000


def _onbellek_yolu(root=None):
    return (Path(root) if root is not None else ROOT) / ONBELLEK_DOSYA


def _onbellek_oku(root=None):
    try:
        p = _onbellek_yolu(root)
        if not p.is_file():
            return {}
        d = json.loads(p.read_text(encoding="utf-8", errors="replace"))
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def _onbellek_yaz(anahtar, metin, seconds, root=None):
    try:
        p = _onbellek_yolu(root)
        d = _onbellek_oku(root)
        d[anahtar] = {"text": metin, "seconds": seconds,
                      "zaman": time.strftime("%Y-%m-%dT%H:%M:%S")}
        if len(d) > ONBELLEK_SINIR:
            for k in list(d.keys())[:len(d) - ONBELLEK_SINIR]:
                d.pop(k, None)
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_name(p.name + f".tmp{os.getpid()}")
        tmp.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, p)
    except Exception:
        pass


def answer(q, hits, cards=None, meta=None, ek_kartlar=None):
    """KOVAN-native cevap: (metin, llm_saniye).

    - Varsayilan kapsam tum: filtre yok; KOVAN_CEVAP_KAPSAM=acik-only iken kisisel/belirsiz eserler
      (kimlikler.json) hits/kartlardan cikarilir.
    - LLM hata alani dondurur veya bos/yalniz bosluk metin verirse LLMHatasi firlatilir (H2).
    - meta (istege bagli dict): kullanilan blok sayilari/indeksleri buraya yazilir
      (hit_sayisi, kart_sayisi, hit_idx, kart_idx, tahmini_token, onbellek).
    - ek_kartlar: ikinci turda graf komsusu kartlari gibi ek kart listesi (birlestirilir).
    """
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from kovan_llm import KovanLLM
    ay = ayarlar()
    dis = kullanilamaz_eserler()
    hits = hit_filtrele(hits, dis)
    if cards is None:
        try:
            cards = retrieve_cards(q)
        except Exception:
            cards = []
    cards = kart_filtrele(cards, dis)
    if ek_kartlar:
        cards = kart_birlestir(cards, kart_filtrele(ek_kartlar, dis))
    prompt, baglam = _prompt_ve_baglam(q, hits, cards, _persona())
    if meta is not None:
        meta.update({"hit_sayisi": baglam["hit_sayisi"], "kart_sayisi": baglam["kart_sayisi"],
                     "hit_idx": baglam["hit_idx"], "kart_idx": baglam["kart_idx"],
                     "tahmini_token": baglam["tahmini_token"]})
    anahtar = None
    if ay["onbellek"]:
        anahtar = hashlib.sha256(prompt.encode("utf-8")).hexdigest()
        kayit = _onbellek_oku().get(anahtar)
        if isinstance(kayit, dict) and isinstance(kayit.get("text"), str) and kayit["text"].strip():
            if meta is not None:
                meta["onbellek"] = True
            return kayit["text"], kayit.get("seconds")
    r = KovanLLM().ask(prompt)
    if not isinstance(r, dict):
        raise LLMHatasi("gecersiz LLM yaniti")
    ham = r.get("text")
    metin = ham.strip() if isinstance(ham, str) else ""
    if r.get("error") or not metin:
        raise LLMHatasi(r.get("error") or "bos cevap", seconds=r.get("seconds"))
    if anahtar is not None:
        _onbellek_yaz(anahtar, metin, r.get("seconds"))
    return metin, r.get("seconds")


def run_one(q, kisa=False):
    """Tek soru: tam cevap basar (--kisa: ilk 900 + not). Donen: cikis kodu."""
    t0 = time.time()
    hits = retrieve(q)
    cards = retrieve_cards(q)
    meta = {}
    try:
        txt, secs = answer(q, hits, cards, meta=meta)
    except Exception as e:
        # LLMHatasi (H2) ve beklenmeyen LLM/ag hatalari: traceback yerine acik hata
        mesaj = str(e) or type(e).__name__
        sn = getattr(e, "seconds", None)
        print(f"\n[MOTOR: HATA — LLM: {mesaj}]\n== {q}\nLLM hatası: {mesaj}")
        print(f"(arama+cevap {time.time()-t0:.0f} sn, llm {sn} sn)")
        return 1
    dis = kullanilamaz_eserler()
    hits = hit_filtrele(hits, dis)
    cards = kart_filtrele(cards, dis)
    k_sayi = meta.get("hit_sayisi", len(hits))
    g_sayi = meta.get("kart_sayisi", len(cards))
    try:
        import hybrid_ask as ha
        ret = ha.ret_mi(txt, k_sayi, g_sayi)
    except Exception:
        ret = False
    etiket, gecersiz, atifsiz, uyari = etiket_kur(txt, k_sayi, g_sayi, ret=ret, tur=1)
    govde = kisa_metin(txt) if kisa else txt
    print(f"\n{etiket}\n== {q}\n{govde}")
    if uyari:
        print(uyari)
    print("[Kaynaklar]")
    hit_idx = meta.get("hit_idx")
    kullanilan = [hits[i] for i in hit_idx if 0 <= i < len(hits)] if isinstance(hit_idx, list) else hits
    for i, (mt, sc) in enumerate(kullanilan, 1):
        src = f"{mt['book']} s.{mt['p0']}-{mt['p1']}" if mt.get("p0") else mt["book"]
        print(f"  K{i} {src} rr={sc:.2f}")
    kart_idx = meta.get("kart_idx")
    kk = [cards[j] for j in kart_idx if 0 <= j < len(cards)] if isinstance(kart_idx, list) else cards
    for j, (cd, cs) in enumerate(kk, 1):
        print(f"  G{j} {cd['name']} ({cd['type']}) rr={cs:.2f}")
    print(f"(arama+cevap {time.time()-t0:.0f} sn, llm {secs} sn)")
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(prog="ask_kovan.py", description="KOVAN cevap hatti (KOVAN-native)")
    ap.add_argument("soru", nargs="?", help="soru metni")
    ap.add_argument("--eval", action="store_true", help="altin soru setini kos -> cevap_raporu.md")
    ap.add_argument("--kisa", action="store_true", help="cevabin ilk 900 karakterini bas (tam cevap icin kullanmayin)")
    args = ap.parse_args(argv)
    if not args.eval:
        soru = (args.soru or "").strip()
        if not soru:
            ap.print_usage(sys.stderr)
            print('hata: soru gerekli (veya --eval). Ornek: python ask_kovan.py "phugoid nedir?"',
                  file=sys.stderr)
            return 2
        return run_one(soru, kisa=args.kisa)

    import yaml
    OUTD.mkdir(parents=True, exist_ok=True)
    with open(ROOT / "eval" / "questions.yaml", encoding="utf-8") as f:
        qs = yaml.safe_load(f) or []
    lines = ["# Altin Soru Cevap Raporu (KOVAN-native)", ""]
    for q in qs:
        print("###", q["id"], flush=True)
        hits = retrieve(q["soru"])
        cards = retrieve_cards(q["soru"])
        meta = {}
        try:
            txt, secs = answer(q["soru"], hits, cards, meta=meta)
        except Exception as e:
            mesaj = str(e) or type(e).__name__
            lines += [f"## [{q['id']}] {q['soru']}", "",
                      f"[MOTOR: HATA — LLM: {mesaj}] LLM hatası: {mesaj}", ""]
            continue
        dis = kullanilamaz_eserler()
        hits = hit_filtrele(hits, dis)
        cards = kart_filtrele(cards, dis)
        k_sayi = meta.get("hit_sayisi", len(hits))
        g_sayi = meta.get("kart_sayisi", len(cards))
        try:
            import hybrid_ask as ha
            ret = ha.ret_mi(txt, k_sayi, g_sayi)
        except Exception:
            ret = False
        etiket, gecersiz, atifsiz, uyari = etiket_kur(txt, k_sayi, g_sayi, ret=ret, tur=1)
        lines += [f"## [{q['id']}] {q['soru']}", "", etiket, "", txt, "", "Kaynaklar:"]
        if uyari:
            lines += [f"Uyari: {uyari}", ""]
        hit_idx = meta.get("hit_idx")
        kullanilan = [hits[i] for i in hit_idx if 0 <= i < len(hits)] if isinstance(hit_idx, list) else hits
        for i, (mt, sc) in enumerate(kullanilan, 1):
            src = f"{mt['book']} s.{mt['p0']}-{mt['p1']}" if mt["p0"] else mt["book"]
            lines.append(f"- K{i} {src} rr={sc:.2f}")
        kart_idx = meta.get("kart_idx")
        kk = [cards[j] for j in kart_idx if 0 <= j < len(cards)] if isinstance(kart_idx, list) else cards
        for j, (cd, cs) in enumerate(kk, 1):
            lines.append(f"- G{j} {cd['name']} ({cd['type']}) rr={cs:.2f}")
        lines.append("")
    rp = OUTD / "cevap_raporu.md"
    rp.write_text("\n".join(lines), encoding="utf-8")
    print("rapor:", rp)
    return 0


if __name__ == "__main__":
    sys.exit(main())

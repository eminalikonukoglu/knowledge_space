"""KOVAN — Hibrit yönlendirici + cevap hattı (Dalga 1: H2, H3, H5, H9, H10, H13, H15, H17).

Akis (varsayilan motor = graphrag; config.yaml engine / KOVAN_MOTOR / --motor):
  1) ask_kovan.retrieve() (bge-m3 vektor + bge-reranker) -> en iyi rerank (rr) skoru
  2) rr >= esik : KOVAN-native cevap                   [MOTOR: KOVAN-native]
       - LLM hata/bos metin -> LLMHatasi -> HATA-LLM   [MOTOR: HATA — LLM: ...]
       - cevap ret imzasi tasiyorsa (atif + baglam duyarli: karsitlik baglami ve atifli
         aciklamanin icindeki ifade ret sayilmaz)     [MOTOR: KOVAN-ret — kaynak yetersiz]
       - [K#]/[G#] aralik disi atif -> gecersiz_atif + UYARI (gecerli sayilmaz)
       - hic [K#]/[G#] atfi yoksa -> atifsiz UYARI (uyari alani + etiket; gecerli sayilmaz)
  3) rr <  esik : IKINCI ARAMA TURU (LightRAG degil):
       (a) Turkce sorgu -> LLM ile Ingilizce arama terimleri (hata/zaman asiminda atla)
       (b) FTS5 kelime aramasi (lexical_indeks; index/lexical.sqlite) terimler + orijinal sorgu
           - db yok/eskiyse kurulur; kurulamaz/aranamazsa lexical atlanir ve sonuca "lexical_uyari"
             yazilir ("lexical arama atlandı: ..."; `uyari` alanina da birlesir, run_one basar)
       (c) graf komsusu fact-card'lar (index/fact_cards/cards.jsonl + outputs/logs/graph_edges_clean.jsonl)
       (d) tum adaylar reranker ile yeniden siralanir (q + Ingilizce terimler, max)
       (e) yeterliyse KOVAN-native (2. tur); hala esik altindaysa durust RET [MOTOR: KOVAN-ret]
  4) LightRAG YALNIZ istege bagli: --motor lightrag / KOVAN_MOTOR=lightrag / config engine: lightrag
       - LR cevabi ret imzasi tasiyorsa -> [MOTOR: RED — kaynak yetersiz]
       - degilse -> [MOTOR: LightRAG-fallback (en iyi rr=X)]
     LightRAG sayfa kaniti vermez: kaynak listesi bos + acik not (elenen KOVAN adaylari basilmaz).

Esik (etkin_esik() — calisma aninda cozulur, oncelik sirasi):
  1) KOVAN_RR_ESIK ortam degiskeni (sonlu float; test/elle override)
  2) <ROOT>/outputs/logs/esik_kalibrasyon.json -> "onerilen_esik"
  3) varsayilan RR_ESIK = 0.15

Kullanim:
  py hybrid_ask.py "soru"                 (tek soru; tam cevap)
  py hybrid_ask.py --kisa "soru"          (ilk 900 karakter + not)
  py hybrid_ask.py --motor lightrag "soru" (LightRAG yedegi)
  py hybrid_ask.py --eval [--questions <yaml>] [--out <md>]
"""
import argparse, asyncio, hashlib, json, os, re, sys, time, unicodedata
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import kovan_paths as kp

ROOT = kp.space_root()
OUTD = ROOT / "outputs" / "testler"
RR_ESIK = 0.15  # varsayilan esik (env ve kalibrasyon dosyasi yoksa)
RR_ESIK_ENV = "KOVAN_RR_ESIK"
RR_ESIK_DOSYA = Path("outputs") / "logs" / "esik_kalibrasyon.json"
RR_ESIK_ARALIK = (0.02, 0.50)  # kalibrasyon dosyasindan kabul edilen onerilen_esik araligi

# --- motor secimi (H3 / H15) ------------------------------------------------------
MOTOR_VARSAYILAN = "graphrag"
MOTOR_ORTAM = "KOVAN_MOTOR"
MOTOR_GRAPH_VARIANLARI = ("graphrag", "kovan", "native", "ikinci-tur", "ikinci_tur")

# --- kisa cikti (H5) --------------------------------------------------------------
KISA_KAR = 900
KISA_NOT = "\n… (kısaltıldı; tam cevap için --kisa kullanmayın)"

# --- ikinci arama turu (H3) -------------------------------------------------------
LEXICAL_K = 8        # FTS5'ten alinacak en iyi aday sayisi
GRAF_KART_K = 4      # dogrudan eslesen kart sayisi
GRAF_KOMSU_K = 4     # graf komsusu kart sayisi
CEVIRI_ISTEMI = (
    "Asagidaki Turkce soruyu, Ingilizce teknik metinlerde arama yapmak icin "
    "3-8 kisa Ingilizce anahtar terime cevir. Yalnizca virgulle ayrilmis terimleri yaz; "
    "aciklama, numara veya tirnak ekleme.\nSORU: {q}\nTERIMLER:"
)
# D9 (2026-12-28): sorgu basina kalici ceviri onbellegi (LLM cevirisi tekrar orneklenmesin ->
# 2. tur terimleri ve rr oynakligi azalir; LLM cagrisi tasarrufu). Cevap onbelleginden (cevap_onbellek.json)
# ayri dosyadir: soguk cevap onbellegi temizliginde bu dosya SILINMEZ (ceviri sozlugu kalir).
CEVIRI_ONBELLEK_DOSYA = Path("outputs") / "cache" / "ceviri_onbellek.json"
CEVIRI_ONBELLEK_SINIR = 500
# Turkce + Ingilizce yaygin soru/ilgi sozcukleri (FTS5 ve graf eslesmesinde gurultu olmasin)
STOPWORDS = frozenset("""
ve veya ile icin gibi ama fakat ancak cok daha en bir bu su o da de ki mi mu mı
nedir nasil neden niye nicin hangi hangisi kim kime kimi ne neler kac tane kadar
hakkinda ilgili olarak olan olur olmaz var yok misin musun mudur midir
the a an and or of for to in on at by from with without into about as is are was were be been
being this that these those it its their there here what which who whom whose how why when
where does do did can could should would will shall may might must not no nor if then than
also more most less least such very only just some any all each every other another same
explain describe define discuss show give list tell me please
""".split())


def _esik_sayi(v):
    """Sonlu float degerlendir (virgul de kabul); gecersizse None."""
    try:
        x = float(str(v).strip().replace(",", "."))
    except (TypeError, ValueError):
        return None
    if x != x or x in (float("inf"), float("-inf")):
        return None
    return x


def kalibrasyon_esigi(root=None):
    """<root>/outputs/logs/esik_kalibrasyon.json -> onerilen_esik (gecerliyse) yoksa None."""
    try:
        kok = Path(root) if root is not None else ROOT
        p = kok / RR_ESIK_DOSYA
        if not p.is_file():
            return None
        veri = json.loads(p.read_text(encoding="utf-8"))
        if not isinstance(veri, dict):
            return None
        x = _esik_sayi(veri.get("onerilen_esik"))
        if x is None or not (RR_ESIK_ARALIK[0] <= x <= RR_ESIK_ARALIK[1]):
            return None
        return x
    except Exception:
        return None


def esik_coz(root=None, varsayilan=None):
    """(etkin_esik, kaynak): KOVAN_RR_ESIK env > kalibrasyon dosyasi > RR_ESIK (0.15)."""
    taban = RR_ESIK if varsayilan is None else float(varsayilan)
    env = os.environ.get(RR_ESIK_ENV)
    if env is not None and str(env).strip() != "":
        x = _esik_sayi(env)
        if x is not None:
            return x, "env"
    x = kalibrasyon_esigi(root)
    if x is not None:
        return x, "kalibrasyon"
    return taban, "varsayilan"


def etkin_esik(root=None):
    """ask_hibrit'in kullandigi etkin rr esigi (float)."""
    return esik_coz(root)[0]


def _ayarlar(root=None):
    """ask_kovan.ayarlar sarmalayici (config.yaml: motor/top_k/butce/onbellek)."""
    try:
        import ask_kovan as ak
        return ak.ayarlar(root)
    except Exception:
        return {"motor": MOTOR_VARSAYILAN, "top_k": 5, "baglam_hedef_token": 4000,
                "baglam_sert_token": 8000, "onbellek": False, "uyarilar": []}


def _motor_norm(deger):
    """Ham motor degerini normalize eder: graphrag | lightrag | None (gecersiz)."""
    m = str(deger or "").strip().lower()
    if m in MOTOR_GRAPH_VARIANLARI:
        return "graphrag"
    if m == "lightrag":
        return "lightrag"
    return None


def motor_sec(motor=None, root=None):
    """(motor, kaynak, uyari): acik arg > KOVAN_MOTOR env > config.yaml engine > graphrag.

    LightRAG yalniz acikca istenirse (--motor lightrag / KOVAN_MOTOR=lightrag / engine: lightrag).
    Gecersiz deger -> varsayilan graphrag + uyari metni.
    """
    for deger, kaynak in ((motor, "arg"), (os.environ.get(MOTOR_ORTAM), "env")):
        if deger is None or str(deger).strip() == "":
            continue
        n = _motor_norm(deger)
        if n is None:
            return (MOTOR_VARSAYILAN, "varsayilan",
                    f"UYARI: gecersiz motor {deger!r} ({kaynak}); varsayilan '{MOTOR_VARSAYILAN}' kullanilacak")
        return n, kaynak, None
    ayar = _ayarlar(root)
    cfg_motor = ayar.get("motor") or MOTOR_VARSAYILAN
    if cfg_motor not in ("graphrag", "lightrag"):
        cfg_motor = MOTOR_VARSAYILAN
    return cfg_motor, "config", None


# --- ret (RED) imzalari ------------------------------------------------------------
# Cevap reddettiginde bunu genelde BASINDA soyler; imzalar yalnizca ilk LR_RED_PENCERE
# karakterde aranir. Boylece kaynakli bir cevabin ortasinda/sonunda gecen "bu yontem
# onerilmiyor" ya da "... parcalarda yer almamaktadir [K4]" gibi ifadeler yanlislikla RED sayilmaz.
# Ana yol (KOVAN-native) ve LightRAG ret denetimi ayni imzalari kullanir (H9).
LR_RED_PENCERE = 500

# Turkce I/İ -> i (casefold sonrasi İ = "i" + U+0307; NFKD diakritikleri sadelestirir)
_TR_HARF = str.maketrans({"ı": "i", "İ": "i"})


def _lr_norm(s):
    """Karsilastirma icin normalize: kucuk harf, ASCII (I/İ/ı -> i), tek bosluk."""
    s = s if isinstance(s, str) else str(s or "")
    s = s.casefold().translate(_TR_HARF).replace("\u0307", "")
    s = s.replace("\u2019", "'").replace("\u2018", "'").replace("`", "'")
    s = unicodedata.normalize("NFKD", s)
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", s).strip()


# "bilgi/veri ..." oznesi (Turkce ekler: bilgisi, bilgiye, veriler, ...)
_BILGI_AD = r"(?:bilgi\w*|veri(?:si|leri|ler|ye|yi|de|den|nin)?|kayit\w*|aciklama\w*|detay\w*|ayrinti\w*)"
# "baglam/kaynak/metin ..." oznesi (kaynaklarda, baglamda, ...)
_BAGLAM_AD = r"(?:baglam\w*|kaynak\w*|metin\w*|dokuman\w*|belge\w*|icerik\w*)"

# Kaliplar _lr_norm() ciktisi uzerinde calisir (ASCII kucuk harf).
LR_RED_KALIPLAR = (
    # --- Turkce: "bilgi bulunmamaktadir / bilgisi bulunmuyor / bilgi yok / bilgi icermiyor" ---
    r"\b" + _BILGI_AD + r"\s+(?:bulunmamakta\w*|bulunmamis\w*|bulunmuyor\w*|bulunamama\w*|bulunamadi\w*"
    r"|yok(?:tur|tu|mus|mudur)?\b|mevcut degil\w*|icermemekte\w*|icermiyor\w*|icermez\b"
    r"|saglanmamis\w*|saglanmamakta\w*|saglamiyor\w*|verilmemis\w*|verilmemekte\w*|vermiyor\w*"
    r"|sunulmamis\w*|sunmamakta\w*|sunmuyor\w*|rastlanmamakta\w*|rastlanmiyor\w*|rastlanmadi\w*"
    r"|yer almamakta\w*|yer almiyor\w*|yer almamis\w*)",
    # "yeterli bilgiye sahip degilim" / "yeterli bilgim yok"
    r"\byeterli\s+bilgi\w*\s+(?:sahip\s+degil\w*|yok\w*|bulunmamakta\w*|bulunmuyor\w*)",
    # "sorunun cevabi baglamda bulunmamaktadir / cevap bulunamadi"
    r"\bcevap\w*\s+(?:bulunmamakta\w*|bulunmuyor\w*|bulunamiyor\w*|bulunamadi\w*|yok(?:tur)?\b|mevcut degil\w*)",
    # "saglanan baglam/kaynaklar ... icermemektedir / yer almamaktadir / bahsedilmemektedir"
    # Ara metin cümle sonu noktasından geçemez AMA ondalık nokta ("12.5", "3.14") cümle sonu sayılmaz
    # (D6 o006 düzeltmesi 2026-12-25: "kaynak parçalarında 12.5 numaralı problemin ... karşılığı yok").
    r"\b" + _BAGLAM_AD + r"\b(?:[^.]|\.(?=\d)){0,80}?\b(?:icermemekte\w*|icermiyor\w*|bulunmamakta\w*|bulunmuyor\w*"
    r"|yer almamakta\w*|yer almiyor\w*|yer verilmemekte\w*|yer verilmiyor\w*"
    r"|bahsedilmemekte\w*|bahsedilmiyor\w*|deginilmemekte\w*|deginilmiyor\w*"
    r"|soz edilmemekte\w*|soz edilmiyor\w*)",
    # H9: "kaynaklarda yok / kaynaklarda yoktur / baglamda mevcut degil" (sistem istemindeki kalip)
    r"\b" + _BAGLAM_AD + r"\b(?:[^.]|\.(?=\d)){0,80}?\b(?:yok(?:tur|tu|mus|mudur)?\b|mevcut degil\w*)",
    # "kaynaklarda bilgi yok" zaten yukarida; "bu bilgi kaynaklarda yok" da ayni kaliba girer
    # "saglanan bilgiler bu soruyu yanitlamak icin yeterli degildir"
    r"\b(?:bilgi\w*|veri\w*|kaynak\w*|baglam\w*|icerik\w*)\b(?:[^.]|\.(?=\d)){0,60}?\b(?:yeterli|yeterince)\s+degil\w*",
    # "yanitlayamiyorum / cevaplayamiyorum / yanit veremem / cevap veremiyorum ..."
    r"\b(?:yanitlayamiyorum|yanitlayamam|yanitlayamadim|yanitlayamayacagim|yanitlayamayiz|yanitlayamiyoruz"
    r"|cevaplayamiyorum|cevaplayamam|cevaplayamadim|cevaplayamayacagim|cevaplayamayiz|cevaplayamiyoruz)\b",
    r"\b(?:yanit|cevap)\s+(?:veremem|veremiyorum|veremeyecegim|veremeyiz|veremiyoruz|veremezdim"
    r"|verilememekte\w*|verilemiyor\w*)\b",
    r"\b(?:veremem|veremiyorum)\b",
    r"\b(?:yanitlanam\w*|cevaplanam\w*)\b",
    r"\b(?:ulasilamamakta\w*|ulasilamiyor\w*|ulasilamadi\w*|erisilememekte\w*|erisilemiyor\w*)\b",
    # --- Ingilizce: "do not have enough information", "does not contain any information" ---
    r"\b(?:do not|don't|does not|doesn't|did not|didn't)\s+have\s+"
    r"(?:(?:enough|sufficient|any|necessary|adequate|the|the necessary|relevant)\s+)?(?:information|data|details?)\b",
    r"\b(?:do not|don't|does not|doesn't|did not|didn't)\s+(?:contain|provide|include|offer|give|yield|present|supply)\s+"
    r"(?:any\s+|enough\s+|sufficient\s+|the\s+|relevant\s+|specific\s+|such\s+|this\s+|that\s+)?(?:information|data|details?)\b",
    r"\b(?:context|information|documents?|text|passages?|sources?|materials?)\s+(?:does|do)\s+not\s+"
    r"(?:mention|contain|include|provide|discuss|address|cover|state)\b",
    r"\bno\s+(?:relevant|sufficient|enough|specific|useful|such|additional|further|direct)?\s*(?:information|data|details?|mention)\b",
    r"\b(?:not\s+enough|not\s+sufficient|insufficient|inadequate)\s+(?:information|data|details?)\b",
    r"\b(?:context|information|data|documents?|text)\b[^.]{0,40}?\b(?:is|are|was|were)\s+"
    r"(?:insufficient|inadequate|not\s+sufficient|not\s+enough)\b",
    # "cannot answer", "can't answer", "unable to answer", "not able to provide an answer"
    r"\b(?:cannot|can't|can not|could not|couldn't|unable to|not able to)\s+(?:answer|be answered"
    r"|provide\s+(?:an?\s+|any\s+|a\s+direct\s+|a\s+definitive\s+|a\s+clear\s+|a\s+specific\s+)?answer"
    r"|give\s+(?:an?\s+|any\s+|a\s+direct\s+|a\s+definitive\s+)?answer"
    r"|find\s+(?:any\s+)?(?:information|an?\s+answer|the\s+answer))\b",
    r"\bi\s+(?:am\s+)?(?:unable|not\s+able)\s+to\s+(?:answer|determine|verify|confirm|find|locate|identify|know)\b",
    r"\bi\s+(?:cannot|can't|can not|could not|couldn't|do not|don't)\s+"
    r"(?:answer|determine|verify|confirm|find|locate|identify|provide|give|offer|know|say|tell)\b",
    r"\bsorry,?\s+(?:but\s+)?i\s+(?:cannot|can't|can not|do not|don't|am unable|am not able)\b",
    r"\bi(?:'m|\s+am)\s+(?:sorry|afraid),?\s+(?:but\s+)?(?:i\s+)?(?:cannot|can't|can not|do not|don't|am unable|am not able)\b",
    # "not mentioned in the provided context" / "the information is not available"
    r"\bnot\s+(?:mentioned|discussed|addressed|covered|described|stated|specified|included|found|available)\s+in\s+"
    r"(?:the\s+|any\s+)?(?:provided|given|supplied|above|context|information|documents?|text|passages?|sources?|excerpts?|materials?|data)\b",
    r"\b(?:information|answer|details?|data)\s+(?:is|was|are|were)\s+not\s+"
    r"(?:available|provided|given|found|present|included|mentioned|contained)\b",
    # "kaynaklarda yok" kalibinin Ingilizce karsiliklari
    r"\bnot\s+(?:available|found|present)\s+in\s+(?:the\s+)?(?:provided\s+|given\s+)?(?:sources?|documents?|books?)\b",
    r"\b(?:sources?|documents?)\s+(?:do|does)\s+not\s+(?:contain|include|have|mention)\b",
    # --- D8 (2026-12-26): kapsam disi ret girisi — persona: "Korpusun kapsami disindaki sorulara:
    # 'Bu, bilgi uzayimin kapsami disinda' de". o009 (Dalga 7) bu giris + sonra aciklama + [K1] atfi
    # oldugu icin native sayilmisti. "disindaki" (sifat) ESLESMEZ: yalniz "disinda/disindadir".
    r"\bbilgi uzay\w*\b(?:[^.]|\.(?=\d)){0,40}?\bdisinda(?:dir)?\b",
    r"\bkorpus\w*\b(?:[^.]|\.(?=\d)){0,40}?\bdisinda(?:dir)?\b",
)
LR_RED_RE = re.compile("|".join(f"(?:{p})" for p in LR_RED_KALIPLAR))

# --- ret karari: atif + baglam duyarli (denetim duzeltmesi 2026-12-24) ---------------
# Sorun: "Kaynaklarda yok demek dogru olmaz; phugoid ... [K1]" gibi DOGRU bir cevap,
# basindaki "kaynaklarda yok" kaliplari yuzunden KOVAN-ret sayiliyordu. Cozum:
#  - (1) Ret ifadesinin hemen ardindan gelen karsitlik/olumsuzlama ("demek dogru olmaz",
#        "ifadesi yanlis olur", "denemez", "soylenemez", "degil", "oyle degil", ...) o ifadeyi
#        ret SAYMAZ (ayni cumle icinde, en fazla LR_RET_KARSITLIK_PENCERE kar sonra).
#  - (2) Cevapta gecerli [K#]/[G#] atfi varsa ret ifadesi yalnizca cevabin BAS HUKMU ise
#        (ilk LR_RET_BAS_KAR normalize kar icinde) ret sayilir; aciklamanin icindeki ifade ret
#        sayilmaz. Bas huküm ise ret KALIR: durust ret cevaplari da kaynaklara atif yaparak
#        neyin bulunmadigini aciklayabilir (orn. "**Kaynaklarda yok.** ... [K1] ...").
#  - (3) Atifsiz cevapta ret ifadesi bas huküm degilse ve cevap uzunsa (LR_RET_UZUN_KAR'dan
#        uzun) uzun aciklamanin parcasi sayilir, ret SAYILMAZ.
#  - (4) Gercek ret: kisa/atifsiz ve ret ifadesi cevabin ana hukmu ("Kaynaklarda yok." gibi).
LR_RET_BAS_KAR = 240
LR_RET_KARSITLIK_PENCERE = 80
LR_RET_UZUN_KAR = 600

# Ret ifadesinden sonra (ayni cumlede) gelen karsitlik/olumsuzlama. _lr_norm ciktisi uzerinde
# calisir (ASCII kucuk harf). Bastaki baglayicilar (demek/ifadesi/... en fazla 3) atlanir.
_RET_KARSITLIK_RE = re.compile(
    r"^(?:(?:demek|diyemek|soylemek|ifade|etmek|ifadesi|sozu|sozleri|cumlesi|tespiti|iddiasi|"
    r"oldugu|diye|seklinde|olarak|bir|bu|boyle|oyle|soz|konusu|durum|tespit|cumle|iddia|gibi|"
    r"dusuncesi|kanaati)\b[\s,]*){0,3}"
    r"(?:"
    r"(?:dogru|yerinde|isabetli|gecerli|gercek|mumkun|kabul)\s+"
    r"(?:degil\w*|olmaz\w*|olmuyor\w*|olmayacak\w*)"
    r"|(?:yanlis|hatali|gecersiz|eksik|yaniltici|kuskulu|supheli|tutarsiz|aksine|tersine)\b"
    r"|(?:diyemeyiz|diyemem|diyemezsin\w*|denemez|denilemez|soylenemez|soylenemeyecegi|"
    r"denilemeyecegi|dusunulemez|sanilamaz)\b"
    r"|(?:gibi\s+)?(?:gorunse|gorunmekle)\s+(?:de|birlikte)\b"
    r"|(?:gibi\s+)?sanilsa\s+da\b"
    r"|degil\w*\b"
    r"|(?:not|never)\s+(?:be\s+)?(?:correct|true|accurate|right|valid|the\s+case)\b"
    r"|(?:is|would\s+be)\s+(?:wrong|incorrect|inaccurate|false|misleading)\b"
    r"|(?:cannot|can't|can\s+not)\s+be\s+(?:said|stated|claimed)\b"
    # D8 (2026-12-26): "bilgi uzayinin disinda; ANCAK eldeki parcalar soruyu dogrudan KARSILIYOR"
    # (Dalga 5 s043 cevaplanabilir cevabi) — "ancak/ama/fakat ... karşılıyor/cevaplıyor/açıklıyor" karşıtlığı.
    r"|(?:ancak|ama|fakat|bununla\s+birlikte|yine\s+de)\b[^.;]{0,90}?\b(?:karsil|cevapl|yanitl|acikl)\w*"
    r")"
)


def _ret_karsitlik_mi(norm_metin, eslesme_sonu):
    """Eslesmenin hemen ardindan (ayni cumlede, <= LR_RET_KARSITLIK_PENCERE+40 kar) karsitlik var mi?"""
    kuyruk = norm_metin[eslesme_sonu:eslesme_sonu + LR_RET_KARSITLIK_PENCERE + 40]
    kes = re.search(r"[.:!?\n]", kuyruk)
    if kes:
        kuyruk = kuyruk[:kes.start()]
    kuyruk = kuyruk.strip(" \t,;:\"'()[]*_`#-–—")
    if not kuyruk:
        return False
    return bool(_RET_KARSITLIK_RE.match(kuyruk))


def _ret_atiflar(txt):
    """Metindeki [K#]/[G#] atiflari (sirali, tekrarsiz; gecerlilik denetimi yapmaz)."""
    try:
        import ask_kovan as ak
        return ak.atif_listesi(txt)
    except Exception:
        out, seen = [], set()
        for ic in re.findall(r"\[([^\[\]\n]{1,80})\]", str(txt or "")):
            for harf, num in re.findall(r"(?<!\w)([KG])\s*(\d+)", ic.upper()):  # "[K1, Örnek 7-2]" → K7 değil
                et = f"[{harf}{int(num)}]"
                if et not in seen:
                    seen.add(et)
                    out.append(et)
        return out


def _ret_gecerli_atif_var_mi(txt, k_sayi=None, g_sayi=None):
    """Metinde verilen K/G sinirlari icinde en az bir gecerli [K#]/[G#] atfi var mi?

    None -> o harf icin sinir yok (n>=1 olan her atif gecerli).
    """
    def _sinir(x):
        if x is None:
            return None
        try:
            return max(0, int(x))
        except Exception:
            return 0
    ks, gs = _sinir(k_sayi), _sinir(g_sayi)
    for et in _ret_atiflar(txt):
        harf, n = et[1], int(et[2:-1])
        if n < 1:
            continue
        if harf == "K" and (ks is None or n <= ks):
            return True
        if harf == "G" and (gs is None or n <= gs):
            return True
    return False


# Atifli cevaptan SONRA gelen ve yalnizca bir ayrintinin bulunmadigini soyleyen cumle
# ("Phugoid ... [K1]. Sayisal deger kaynaklarda yok.") cevabin tamamini ret yapmaz.
_RET_KISMI_RE = re.compile(
    r"\b(?:sayisal|kesin|tam|nicel|ek|ayrintili)\s+(?:bir\s+)?(?:deger|sayi|bilgi|veri|oran|formul)\w*"
    r"|\b(?:ayrinti|turetim|turkce\s+(?:terim|karsilig))\w*")


def _ret_kismi_eksik_mi(norm, m, k_sayi, g_sayi):
    """Ret ifadesinden onceki cumlelerde gecerli atif var ve ret cumlesi yalniz bir ayrintiyla mi ilgili?"""
    sinir = list(re.finditer(r"[.!?](?=\s)|\n", norm[:m.start()]))
    if not sinir:
        return False
    onceki, cumle = norm[:sinir[-1].end()], norm[sinir[-1].end():m.end()]
    return bool(_RET_KISMI_RE.search(cumle)) and _ret_gecerli_atif_var_mi(onceki, k_sayi, g_sayi)


def ret_mi(txt, k_sayi=None, g_sayi=None):
    """Cevap kaynak yetersizligi retti mi? (EN + TR kaliplar, cevabin basi; atif + baglam duyarli)

    - Imzalar cevabin ilk LR_RED_PENCERE karakterinde aranir.
    - Karsitlik/olumsuzlama baglami ("Kaynaklarda yok demek dogru olmaz; ... [K1]",
      "Kaynaklarda yok denemez: [K1] ...", "Kaynaklarda yok ifadesi yanlis olur; ...") ret SAYILMAZ.
    - Gecerli [K#]/[G#] atfi olan cevapta ret ifadesi bas huküm degilse (ilk LR_RET_BAS_KAR kar
      disinda) ret SAYILMAZ; bas huküm ise ret kalir (durust ret de kaynaklara atif yapabilir).
    - Atifsiz cevapta bas huküm olmayan ret ifadesi, cevap uzunsa (LR_RET_UZUN_KAR) ret SAYILMAZ.
    - k_sayi / g_sayi: prompt'a giren K/G blogu sayilari (None -> o harf icin sinir yok; ikisi de
      verilmezse n>=1 olan her [K#]/[G#] gecerli atif sayilir). Geriye uyumlu: ret_mi(txt).
    """
    ham = txt if isinstance(txt, str) else str(txt or "")
    if not ham.strip():
        return False
    norm = _lr_norm(ham)
    bas = norm[:LR_RED_PENCERE]
    gercek = [m for m in LR_RED_RE.finditer(bas) if not _ret_karsitlik_mi(bas, m.end())]
    if not gercek:
        return False
    gercek = [m for m in gercek if not _ret_kismi_eksik_mi(bas, m, k_sayi, g_sayi)]
    if not gercek:
        return False                     # atifli cevap + eksik ayrinti notu
    if any(m.start() < LR_RET_BAS_KAR for m in gercek):
        return True                      # ret ifadesi cevabin bas hukmu
    if _ret_gecerli_atif_var_mi(ham, k_sayi, g_sayi):
        return False                     # atifli aciklamanin parcasi
    if len(norm) > LR_RET_UZUN_KAR:
        return False                     # uzun aciklamanin parcasi
    return True


# Geriye uyumluluk: eski ad (LightRAG ret denetimi) ayni fonksiyon.
lr_red_mi = ret_mi


def _src(mt):
    return f"{mt['book']} s.{mt['p0']}-{mt['p1']}" if mt.get("p0") else mt["book"]


def kisa_metin(txt, sinir=KISA_KAR):
    """--kisa: ilk `sinir` karakter + kesildigi notu (H5). Kisa metin aynen doner."""
    txt = txt or ""
    if len(txt) <= int(sinir):
        return txt
    return txt[:int(sinir)] + KISA_NOT


def retrieve_kovan(q):
    """ask_kovan.retrieve sarici: (hits, ret_sn)."""
    import ask_kovan as ak
    t0 = time.time()
    hits = ak.retrieve(q)
    return hits, time.time() - t0


def kovan_cevap(q, hits, meta=None, ek_kartlar=None):
    """ask_kovan.answer sarici: (text, llm_sn). meta/ek_kartlar cevap_hatti icin."""
    import ask_kovan as ak
    return ak.answer(q, hits, meta=meta, ek_kartlar=ek_kartlar)


def lightrag_cevap(q):
    """lightrag_ingest.build_rag uzerinden hybrid sorgu: (text, sorgu_sn)."""
    from lightrag import QueryParam
    import lightrag_ingest as li

    async def _run():
        rag = await li.build_rag()
        try:
            t0 = time.time()
            r = await rag.aquery(q, QueryParam(mode="hybrid"))
            return str(r), time.time() - t0
        finally:
            await rag.finalize_storages()

    return asyncio.run(_run())


# ==================================================================================
# IKINCI ARAMA TURU (H3)
# ==================================================================================
def _tokens(s):
    """lexical_indeks tokenizer'i (space_explore.tokens + fold); modul yoksa basit regex."""
    try:
        import lexical_indeks as lx
        return lx._tokens(s or "")
    except Exception:
        return re.findall(r"[^\W_]+", (s or "").casefold())


def terim_ayikla(metin):
    """LLM cevirisinden arama terimlerini ayiklar (satir/virgul/noktali virgul; tokenlar)."""
    s = str(metin or "").strip()
    if not s:
        return []
    s = re.sub(r"```[a-zA-Z]*", " ", s).replace("```", " ")
    out, seen = [], set()
    for p in re.split(r"[,;\n\r]+", s):
        p = p.strip().strip("-*•\"'`").strip()
        if not p:
            continue
        for tok in _tokens(p):
            tok = str(tok).strip().lower()
            if len(tok) < 2 or tok in STOPWORDS or tok.isdigit():
                continue
            if tok in seen:
                continue
            seen.add(tok)
            out.append(tok)
            if len(out) >= 12:
                return out
    return out


def _ceviri_onbellek_yolu(root=None):
    return (Path(root) if root is not None else ROOT) / CEVIRI_ONBELLEK_DOSYA


def _ceviri_onbellek_oku(root=None):
    try:
        p = _ceviri_onbellek_yolu(root)
        if not p.is_file():
            return {}
        d = json.loads(p.read_text(encoding="utf-8", errors="replace"))
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def _ceviri_onbellek_yaz(anahtar, terimler, root=None):
    try:
        p = _ceviri_onbellek_yolu(root)
        d = _ceviri_onbellek_oku(root)
        d[anahtar] = {"terimler": list(terimler), "zaman": time.strftime("%Y-%m-%dT%H:%M:%S")}
        if len(d) > CEVIRI_ONBELLEK_SINIR:
            for k in list(d.keys())[:len(d) - CEVIRI_ONBELLEK_SINIR]:
                d.pop(k, None)
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_name(p.name + f".tmp{os.getpid()}")
        tmp.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, p)
    except Exception:
        pass


def ceviri_terimleri(q, root=None, onbellek=None):
    """Turkce sorguyu KovanLLM ile Ingilizce arama terimlerine cevirir; hata/bos/zaman asimi -> None.

    D9 (2026-12-28): ayni soru icin LLM cevirisi `outputs/cache/ceviri_onbellek.json` dosyasindan
    tekrar kullanilir (varsayilan: config.yaml query.cache acikken; `onbellek=False` kapatir).
    Boylece 2. tur terimleri (ve rr) tekrarli kosularda degismez; ilk cevirisi alinamayan (hata)
    sorgular onbelleklenmez, sonraki cagrida yeniden denenir.
    """
    ham_q = str(q or "").strip()
    acik_mi = bool(_ayarlar(root).get("onbellek")) if onbellek is None else bool(onbellek)
    anahtar = hashlib.sha256(ham_q.encode("utf-8")).hexdigest() if (acik_mi and ham_q) else None
    if anahtar is not None:
        kayit = _ceviri_onbellek_oku(root).get(anahtar)
        if isinstance(kayit, dict) and isinstance(kayit.get("terimler"), list):
            terimler = [str(t) for t in kayit["terimler"] if str(t).strip()]
            if terimler:
                return terimler
    try:
        from kovan_llm import KovanLLM
        r = KovanLLM().ask(CEVIRI_ISTEMI.format(q=q))
        if not isinstance(r, dict) or r.get("error"):
            return None
        metin = r.get("text")
        if not isinstance(metin, str) or not metin.strip():
            return None
        terimler = terim_ayikla(metin) or None
        if terimler and anahtar is not None:
            _ceviri_onbellek_yaz(anahtar, terimler, root=root)
        return terimler
    except Exception:
        return None


def arama_terimleri(q, cevrilmis=None):
    """FTS5 icin terim listesi: cevrilmis Ingilizce terimler + orijinal sorgu tokenlari."""
    out, seen = [], set()
    for kaynak, limit, en_az in (((cevrilmis or []), 12, 2), (_tokens(q), 8, 3)):
        n = 0
        for tok in kaynak:
            tok = str(tok).strip().lower()
            if len(tok) < en_az or tok in STOPWORDS or tok.isdigit():
                continue
            if tok in seen:
                continue
            seen.add(tok)
            out.append(tok)
            n += 1
            if n >= limit:
                break
    return out[:16]


def lexical_adaylar(terimler, k=LEXICAL_K, root=None, uyari=None):
    """FTS5 kelime aramasi (lexical_indeks.ara): [(meta, bm25_skor)].

    Db yok/eskiyse once `lexical_indeks.kur(kok, sessiz=True)` denenir; yine kullanilamiyorsa
    (kur hata verdi / db yok / `ara` istisna) lexical arama atlanir. `uyari` listesi verilmisse
    `"lexical arama atlandı: <neden>"` eklenir ve [] doner; `uyari` None ise eski davranis (sessiz []).
    """
    kok = Path(root) if root is not None else ROOT
    terimler = [str(t) for t in dict.fromkeys(terimler or []) if str(t).strip()]
    if not terimler:
        return []

    def _uyar(neden):
        if uyari is not None:
            uyari.append(f"lexical arama atlandı: {neden}")

    try:
        import lexical_indeks as lx
        db = lx.db_yolu(kok)
        if not lx.fts5_destekli():
            _uyar("sqlite FTS5 yok")
            return []
        if not db.is_file() or lx.gerekli_mi(kok):
            try:
                lx.kur(kok, sessiz=True)
            except Exception as e:
                _uyar(f"lexical indeks kurulamadı ({type(e).__name__}: {e})")
                return []
            if not db.is_file():
                _uyar("lexical db yok (kaynak meta dosyası bulunamadı)")
                return []
        r = lx.ara(kok, terimler, k=max(1, int(k)))
    except Exception as e:
        _uyar(f"lexical arama hatası ({type(e).__name__}: {e})")
        return []
    out = []
    for skor, _idx, m in (r.get("top") or []):
        if not isinstance(m, dict):
            continue
        mt = {"book": m.get("book") or "", "p0": m.get("p0") or 0,
              "p1": m.get("p1") or 0, "text": m.get("text") or ""}
        if m.get("kind"):
            mt["kind"] = m["kind"]
        if m.get("loc"):
            mt["loc"] = m["loc"]
        out.append((mt, float(skor)))
    return out


_KART_IND = {}   # {cards.jsonl yolu: (mtime_ns, {normalize(ad): byte_offset})}


def _kart_indeksi(kok):
    """cards.jsonl -> (yol, {ad_norm: bayt_ofseti}) (mtime degisince yenilenir)."""
    p = Path(kok) / "index" / "fact_cards" / "cards.jsonl"
    if not p.is_file():
        return None, {}
    try:
        mtime = p.stat().st_mtime_ns
    except OSError:
        return None, {}
    key = str(p)
    ent = _KART_IND.get(key)
    if ent and ent[0] == mtime:
        return p, ent[1]
    idx = {}
    try:
        with open(p, "rb") as f:
            while True:
                off = f.tell()
                ln = f.readline()
                if not ln:
                    break
                if not ln.strip():
                    continue
                try:
                    c = json.loads(ln.decode("utf-8", "replace"))
                except Exception:
                    continue
                nm = str((c or {}).get("name") or "").strip()
                if not nm:
                    continue
                k = _lr_norm(nm)
                if k and k not in idx:
                    idx[k] = off
    except OSError:
        return None, {}
    _KART_IND[key] = (mtime, idx)
    return p, idx


def _kart_oku(p, off):
    try:
        with open(p, "rb") as f:
            f.seek(int(off))
            ln = f.readline()
        c = json.loads(ln.decode("utf-8", "replace"))
        return c if isinstance(c, dict) else None
    except Exception:
        return None


def _kullanilamaz(kok):
    try:
        import ask_kovan as ak
        return ak.kullanilamaz_eserler(kok)
    except Exception:
        return set()


def _kart_uygun(c, dis):
    if not dis:
        return True
    for b in re.split(r"[,\s]+", str((c or {}).get("books") or "")):
        if b.strip() in dis:
            return False
    return True


def graf_komsu_kartlari(q, cevrilmis=None, root=None, dogrudan_k=GRAF_KART_K, komsu_k=GRAF_KOMSU_K):
    """Soru terimleriyle isabetli fact-card'lar + grafdaki komsu kartlari: [(kart, puan)].

    Terimler: cevrilmis Ingilizce terimler + orijinal sorgu tokenlari (>=3 harf, stopword haric).
    - Dogrudan kart: adi terimlerle ortusen kartlar (tam ad eslesmesi one).
    - Komsu kart: graph_edges_clean.jsonl'da secili kartin komsusu olan varliklarin kartlari.
    Kartlarin kaynak kitaplari ("books") korunur; varsayilan kapsam tum (D28) oldugu icin kart
    elenmez. KOVAN_CEVAP_KAPSAM=acik-only iken kimlikler.json'da kisisel/belirsiz isaretli
    kitaba dayanan kartlar elenir (ask_kovan.kullanilamaz_eserler).
    """
    kok = Path(root) if root is not None else ROOT
    p, idx = _kart_indeksi(kok)
    if p is None or not idx:
        return []
    terimler = set()
    for t in list(cevrilmis or []) + _tokens(q):
        tt = _lr_norm(t)
        if len(tt) >= 3 and tt not in STOPWORDS and not tt.isdigit():
            terimler.add(tt)
    if not terimler:
        return []
    skorlu = []
    for ad, off in idx.items():
        ad_tok = set(re.findall(r"[a-z0-9]+", ad))
        ortak = ad_tok & terimler
        if not ortak:
            continue
        tam = 1 if ad in terimler else 0
        kap = len(ortak) / max(1, len(ad_tok))
        skorlu.append(((tam, len(ortak), kap), ad, off))
    if not skorlu:
        return []
    skorlu.sort(key=lambda x: (-x[0][0], -x[0][1], -x[0][2], x[1]))
    dis = _kullanilamaz(kok)
    secili, adlar, out = [], set(), []
    for _s, ad, off in skorlu[:max(1, int(dogrudan_k)) * 3]:
        c = _kart_oku(p, off)
        if not c or not _kart_uygun(c, dis):
            continue
        secili.append(c)
        adlar.add(_lr_norm(c.get("name") or ""))
        out.append((c, 0.55))
        if len(secili) >= max(1, int(dogrudan_k)):
            break
    if not secili:
        return []
    # graf komsulari
    komsu_sayim = {}
    edges_p = kok / "outputs" / "logs" / "graph_edges_clean.jsonl"
    if komsu_k > 0 and edges_p.is_file():
        try:
            with open(edges_p, encoding="utf-8", errors="replace") as f:
                for ln in f:
                    if not ln.strip():
                        continue
                    try:
                        r = json.loads(ln)
                    except Exception:
                        continue
                    a = _lr_norm(r.get("from") or "")
                    b = _lr_norm(r.get("to") or "")
                    if a in adlar and b and b not in adlar:
                        komsu_sayim[b] = komsu_sayim.get(b, 0) + 1
                    elif b in adlar and a and a not in adlar:
                        komsu_sayim[a] = komsu_sayim.get(a, 0) + 1
        except OSError:
            komsu_sayim = {}
    eklenen = 0
    for b, _n in sorted(komsu_sayim.items(), key=lambda kv: (-kv[1], kv[0])):
        if eklenen >= max(0, int(komsu_k)):
            break
        off = idx.get(b)
        if off is None:
            continue
        c = _kart_oku(p, off)
        if not c or not _kart_uygun(c, dis):
            continue
        ad = _lr_norm(c.get("name") or "")
        if ad in adlar:
            continue
        adlar.add(ad)
        out.append((c, 0.45))
        eklenen += 1
    return out


def ikinci_tur(q, hits, root=None):
    """2. arama turu: sorgu cevirisi -> FTS5 lexical + graf komsusu kartlar -> rerank.

    Donen dict:
      hits          : [(meta, rr_skor)] en iyi `top_k` (config) aday, skora gore azalan
      kaynaklar     : her secili hit icin kaynak etiketi ("vektor", "lexical", "vektor+lexical")
      cards         : [(kart, puan)] graf komsusu kartlar (prompt'a G blogu olarak eklenir)
      terimler      : FTS5'te kullanilan terimler
      ceviri        : LLM cevirisinden gelen terimler (basarisizsa None)
      lexical_sayisi: lexical'ten gelen aday sayisi
      lexical_uyari : lexical arama atlandiysa uyari metni ("lexical arama atlandı: ..."), yoksa None
      kart_sayisi   : graf kart sayisi
      rerank_ok     : reranker calisti mi
    """
    kok = Path(root) if root is not None else ROOT
    ceviri = ceviri_terimleri(q, root=kok)
    terimler = arama_terimleri(q, ceviri)
    dis = _kullanilamaz(kok)
    uyarilar = []
    lex = lexical_adaylar(terimler, k=LEXICAL_K, root=kok, uyari=uyarilar) if terimler else []
    lexical_uyari = "; ".join(dict.fromkeys(uyarilar)) if uyarilar else None
    if dis:
        lex = [(mt, sc) for mt, sc in lex if str(mt.get("book") or "").strip() not in dis]
    kartlar = graf_komsu_kartlari(q, ceviri, root=kok)

    def _anahtar(mt):
        return (str(mt.get("book") or ""), int(mt.get("p0") or 0), int(mt.get("p1") or 0),
                str(mt.get("text") or "")[:80])
    havuz = {}
    for mt, sc in (hits or []):
        if not isinstance(mt, dict):
            continue
        if dis and str(mt.get("book") or "").strip() in dis:
            continue
        k = _anahtar(mt)
        if k in havuz:
            havuz[k]["kaynak"].add("vektor")
            continue
        try:
            skor = float(sc)
        except Exception:
            skor = 0.0
        havuz[k] = {"meta": mt, "skor": skor, "kaynak": {"vektor"}}
    for mt, _ls in lex:
        k = _anahtar(mt)
        if k in havuz:
            havuz[k]["kaynak"].add("lexical")
            continue
        havuz[k] = {"meta": mt, "skor": 0.0, "kaynak": {"lexical"}}

    rerank_ok = False
    if havuz:
        try:
            import ask_kovan as ak
            rr = ak.rerank_model()
            anahtarlar = list(havuz.keys())
            metinler = [str(havuz[k]["meta"].get("text") or "") for k in anahtarlar]
            skorlar = ak.rerank_puanla(rr, q, metinler)
            if ceviri:
                alt = " ".join(ceviri)
                alt_skorlar = ak.rerank_puanla(rr, alt, metinler)
                skorlar = [max(float(a), float(b)) for a, b in zip(skorlar, alt_skorlar)]
            for k, sc in zip(anahtarlar, skorlar):
                havuz[k]["skor"] = float(sc)
            rerank_ok = True
        except Exception:
            rerank_ok = False
    ayar = _ayarlar(kok)
    try:
        top_k = max(1, int(ayar.get("top_k") or 5))
    except Exception:
        top_k = 5
    sirali = sorted(havuz.items(), key=lambda kv: (-kv[1]["skor"], kv[0][0], kv[0][1], kv[0][2]))
    secili = sirali[:top_k]
    cikti_hits = [(e["meta"], float(e["skor"])) for _k, e in secili]
    kaynaklar = ["+".join(sorted(e["kaynak"])) for _k, e in secili]
    return {"hits": cikti_hits, "kaynaklar": kaynaklar, "cards": kartlar,
            "terimler": terimler, "ceviri": ceviri, "lexical_sayisi": len(lex),
            "lexical_uyari": lexical_uyari,
            "kart_sayisi": len(kartlar), "rerank_ok": rerank_ok}


# ==================================================================================
# YONLENDIRICI
# ==================================================================================
def _hata_sonucu(motor, etiket, hata, text, best_rr, ret_s, t0, fallback, tur, yol,
                 sources_note, gen_s=None):
    return {"motor": motor, "etiket": etiket, "best_rr": float(best_rr),
            "ret_s": round(ret_s, 1), "gen_s": gen_s, "wall_s": round(time.time() - t0, 1),
            "text": text, "sources": [], "sources_note": sources_note,
            "fallback": bool(fallback), "ret": motor in ("RED", "KOVAN-ret"),
            "gecersiz_atif": [], "gecerli": False, "uyari": None, "lexical_uyari": None, "hata": hata,
            "tur": tur, "yol": yol, "kaynak_turu": []}


def _native_uret(q, hits, best_rr, ret_s, t0, fallback, tur=1, ek_kartlar=None, kaynak_turu=None):
    """KOVAN-native cevap + H2 (HATA-LLM) + H9 (ret / atif denetimi) + H10 (kaynaklar)."""
    meta = {}
    try:
        if ek_kartlar:
            txt, gen_s = kovan_cevap(q, hits, meta=meta, ek_kartlar=ek_kartlar)
        else:
            txt, gen_s = kovan_cevap(q, hits, meta=meta)
    except Exception as e:
        # LLMHatasi (error alani / bos metin) veya beklenmeyen LLM hatasi -> sessiz bos cevap yok.
        msg = str(e) or type(e).__name__
        if not msg or msg == "None":
            msg = type(e).__name__
        r = _hata_sonucu("HATA-LLM", f"[MOTOR: HATA — LLM: {msg}]", msg,
                         f"LLM hatası: {msg}", best_rr, ret_s, t0, fallback, tur, "hata",
                         "Cevap uretilemedi (LLM hatasi); kaynak listesi yok.")
        r["tur"] = tur
        return r
    txt = txt if isinstance(txt, str) else ""
    try:
        gen_s = round(float(gen_s), 1) if gen_s is not None else None
    except Exception:
        gen_s = None
    idx = meta.get("hit_idx")
    if isinstance(idx, list):
        kullanilan = [hits[i] for i in idx if isinstance(i, int) and 0 <= i < len(hits)]
    else:
        kullanilan = list(hits)
    kaynak_listesi = [f"{_src(mt)} (rr={sc:.2f})" for mt, sc in kullanilan]
    k_sayi = meta.get("hit_sayisi", len(kullanilan))
    g_sayi = meta.get("kart_sayisi")  # None ise (mock) G denetimi yapilmaz
    # ret karari atif + baglam duyarli: gecerli atif sinirlari k_sayi/g_sayi ile verilir
    ret = ret_mi(txt, k_sayi, g_sayi)
    atifsiz = False
    uyari = None
    try:
        import ask_kovan as ak
        etiket, gecersiz, atifsiz, uyari = ak.etiket_kur(txt, k_sayi, g_sayi, ret=ret, tur=tur)
    except Exception:
        # ask_kovan yok/bozuk (yalniz beklenmedik ortam): eski davranis, atif denetimi yok
        gecersiz = []
        etiket = ("[MOTOR: KOVAN-ret — kaynak yetersiz]" if ret else
                  ("[MOTOR: KOVAN-native]" if tur == 1 else "[MOTOR: KOVAN-native · 2. tur]"))
    motor = "KOVAN-ret" if ret else "KOVAN-native"
    sources_note = None
    if not kaynak_listesi:
        sources_note = "Kaynak yok (aday bulunamadi)."
    return {"motor": motor, "etiket": etiket, "best_rr": float(best_rr),
            "ret_s": round(ret_s, 1), "gen_s": gen_s, "wall_s": round(time.time() - t0, 1),
            "text": txt, "sources": kaynak_listesi, "sources_note": sources_note,
            "fallback": bool(fallback), "ret": bool(ret), "gecersiz_atif": list(gecersiz),
            "gecerli": bool(not ret and not gecersiz and not atifsiz), "uyari": uyari,
            "lexical_uyari": None, "hata": None,
            "tur": tur, "yol": ("ret" if ret else ("ikinci-tur" if tur == 2 else "native")),
            "kaynak_turu": list(kaynak_turu or [])}


def _lightrag_dali(q, best_rr, ret_s, t0, root):
    """Eski yol: yalniz motor=lightrag iken. Kaynak listesi LightRAG'e ait DEGIL (H10)."""
    lr_txt, lr_s = None, None
    last_err = None
    for _deneme in (1, 2):
        try:
            lr_txt, lr_s = lightrag_cevap(q)
            if not isinstance(lr_txt, str) or not lr_txt.strip():
                raise RuntimeError("bos cevap")
            last_err = None
            break
        except Exception as e:
            last_err = e
            time.sleep(2)
    if last_err is not None:
        e = last_err
        msg = f"{type(e).__name__}: {e}"
        return _hata_sonucu("HATA-LightRAG", f"[MOTOR: HATA — LightRAG {type(e).__name__}]",
                            msg, f"LightRAG hatasi: {e}", best_rr, ret_s, t0, True, 0, "lightrag",
                            "Bu motor sayfa kanıtı vermiyor (LightRAG); KOVAN'ın elenen adayları kaynak olarak gösterilmez.")
    if ret_mi(lr_txt):
        etiket = "[MOTOR: RED — kaynak yetersiz]"
        motor = "RED"
        ret = True
    else:
        etiket = f"[MOTOR: LightRAG-fallback (en iyi rr={best_rr:.2f})]"
        motor = "LightRAG-fallback"
        ret = False
    try:
        lr_sn = round(float(lr_s), 1) if lr_s is not None else None
    except Exception:
        lr_sn = None
    return {"motor": motor, "etiket": etiket, "best_rr": float(best_rr),
            "ret_s": round(ret_s, 1), "gen_s": lr_sn, "wall_s": round(time.time() - t0, 1),
            "text": lr_txt, "sources": [],
            "sources_note": "Bu motor sayfa kanıtı vermiyor (LightRAG); KOVAN'ın elenen adayları kaynak olarak gösterilmez.",
            "fallback": True, "ret": bool(ret), "gecersiz_atif": [], "gecerli": bool(not ret),
            "uyari": None, "lexical_uyari": None, "hata": None, "tur": 0, "yol": "lightrag",
            "kaynak_turu": []}


def _uyari_birlestir(*parcalar):
    """Uyari metinlerini '; ' ile tek metinde birlestir (bos/None atilir; hepsi bossa None)."""
    temiz = []
    for p in parcalar:
        s = str(p).strip() if p else ""
        if s and s not in temiz:
            temiz.append(s)
    return "; ".join(temiz) if temiz else None


def ask_hibrit(q, motor=None, root=None):
    """Yonlendirici: en iyi rr >= esik ise native; degilse ikinci arama turu (varsayilan)
    veya acikca istenmisse LightRAG.

    motor: None -> KOVAN_MOTOR env > config.yaml engine > graphrag; "lightrag" -> eski yol.
    root: None -> ROOT (testlerde gecici petek icin).

    Donus: {"motor", "etiket", "best_rr", "ret_s", "gen_s", "wall_s", "text", "sources",
            "sources_note", "fallback", "ret", "gecersiz_atif", "gecerli", "uyari",
            "lexical_uyari", "hata", "tur", "yol", "kaynak_turu", ...}
    - lexical_uyari: ikinci turda lexical arama atlandiysa "lexical arama atlandı: <neden>", yoksa None.
    - Birlestirme kurali: ikinci turda lexical_uyari varsa `uyari` alanina (gecersiz atif uyarisinin
      ardina, '; ' ile) birlesir; boylece eval raporundaki Uyari sutununda gorunur. Temiz akista
      ikisi de None kalir; `uyari` gecersiz atif, atifsiz cevap ("UYARI: cevapta kaynak atfı yok
      ([K#]/[G#] bulunamadı)") veya lexical uyarisini tasir; ret (KOVAN-ret) ve HATA-LLM cevaplarinda
      atif uyarisi cikmaz.
    """
    t0 = time.time()
    kok = Path(root) if root is not None else ROOT
    mod, _mod_kaynak, mod_uyari = motor_sec(motor, kok)
    cfg_uyari = "; ".join(_ayarlar(kok).get("uyarilar") or []) or None
    mod_uyari = "; ".join(x for x in (mod_uyari, cfg_uyari) if x) or None
    hits, ret_s = retrieve_kovan(q)
    # kapsam (D27/D28): varsayilan tum -> filtre yok. KOVAN_CEVAP_KAPSAM=acik-only iken
    # ask_kovan.kullanilamaz_eserler kisisel/belirsiz eserleri dondurur ve adaylar filtrelenir.
    try:
        import ask_kovan as ak
        dis = ak.kullanilamaz_eserler(kok)
        if dis:
            hits = ak.hit_filtrele(hits, dis)
    except Exception:
        pass
    hits = list(hits or [])
    best_rr = float(hits[0][1]) if hits else 0.0
    esik = etkin_esik(kok)

    if best_rr >= esik:
        r = _native_uret(q, hits, best_rr, ret_s, t0, fallback=False, tur=1)
        if mod_uyari:
            r["motor_uyari"] = mod_uyari
        return r

    if mod == "lightrag":
        r = _lightrag_dali(q, best_rr, ret_s, t0, kok)
        if mod_uyari:
            r["motor_uyari"] = mod_uyari
        return r

    # --- varsayilan: ikinci arama turu (LightRAG cagrilmaz) ---
    ik = ikinci_tur(q, hits, root=kok)
    ik_hits = ik["hits"]
    lex_uyari = ik.get("lexical_uyari")
    ik_ozet = {"ceviri": ik["ceviri"], "terimler": ik["terimler"],
               "lexical_sayisi": ik["lexical_sayisi"], "kart_sayisi": ik["kart_sayisi"],
               "rerank_ok": ik["rerank_ok"], "lexical_uyari": lex_uyari}
    best2 = float(ik_hits[0][1]) if ik_hits else 0.0
    if best2 >= esik:
        r = _native_uret(q, ik_hits, best2, ret_s, t0, fallback=True, tur=2,
                         ek_kartlar=ik["cards"], kaynak_turu=ik["kaynaklar"])
        r["ilk_rr"] = best_rr
        r["ikinci_tur"] = dict(ik_ozet)
    else:
        txt = (f"Kaynaklarda yok. Bu soruya ilişkin yeterli kanıt bulunamadı "
               f"(ikinci arama turu sonrası en iyi skor {best2:.2f} < eşik {esik:g}).")
        r = {"motor": "KOVAN-ret", "etiket": "[MOTOR: KOVAN-ret — kaynak yetersiz]",
             "best_rr": best2, "ilk_rr": best_rr, "ret_s": round(ret_s, 1), "gen_s": None,
             "wall_s": round(time.time() - t0, 1), "text": txt, "sources": [],
             "sources_note": "Kaynak yetersiz: ikinci tur sonrası adaylar eşiğin altında; elenen adaylar kaynak olarak gösterilmez.",
             "fallback": True, "ret": True, "gecersiz_atif": [], "gecerli": False,
             "uyari": None, "hata": None, "tur": 2, "yol": "ret", "kaynak_turu": [],
             "ikinci_tur": dict(ik_ozet)}
    # lexical atlama uyarisi: ayri alanda kalir + `uyari` alanina birlesir (Uyari sutunu)
    r["lexical_uyari"] = lex_uyari
    r["uyari"] = _uyari_birlestir(r.get("uyari"), lex_uyari)
    if mod_uyari:
        r["motor_uyari"] = mod_uyari
    return r


def run_one(q, kisa=False, motor=None):
    """Tek soru: tam cevap basar (--kisa: ilk 900 + not). Donen: sonuc sozlugu."""
    r = ask_hibrit(q, motor=motor)
    govde = kisa_metin(r["text"]) if kisa else r["text"]
    print(f"\n{r['etiket']}\n\n{govde}")
    if r.get("motor_uyari"):
        print(r["motor_uyari"])
    uy = r.get("uyari")
    lex_uy = r.get("lexical_uyari")
    if uy:
        if lex_uy and lex_uy in uy:
            # ask_hibrit lexical uyarisini uyari alanina da birlestirir; ayni metni iki kez basma
            print(uy.replace(lex_uy, f"Lexical uyarı: {lex_uy}", 1))
        else:
            print(uy)
            if lex_uy:
                print(f"Lexical uyarı: {lex_uy}")
    elif lex_uy:
        print(f"Lexical uyarı: {lex_uy}")
    print("[Kaynaklar]")
    if r["sources"]:
        for s in r["sources"]:
            print("  -", s)
    else:
        print("  -", r.get("sources_note") or "(kaynak yok)")
    print(f"(arama {r['ret_s']} sn, uretim {r['gen_s']} sn, toplam {r['wall_s']} sn)")
    return r


def _eval_motor_ozet(rows):
    from collections import Counter
    say = Counter(r["motor"] for r in rows)
    return ", ".join(f"{k}: {v}" for k, v in sorted(say.items()))


def main(argv=None):
    ap = argparse.ArgumentParser(prog="hybrid_ask.py",
                                 description="KOVAN cevap hatti: KOVAN-native + ikinci arama turu (LightRAG istege bagli)")
    ap.add_argument("soru", nargs="?", help="soru metni")
    ap.add_argument("--eval", action="store_true", help="altin soru setini kos (varsayilan: outputs/testler/hibrit_eval.md)")
    ap.add_argument("--motor", default=None, choices=["graphrag", "kovan", "native", "lightrag"],
                    help="arama motoru (varsayilan: KOVAN_MOTOR / config.yaml engine / graphrag)")
    ap.add_argument("--kisa", action="store_true", help="cevabin ilk 900 karakterini bas (tam cevap icin kullanmayin)")
    ap.add_argument("--questions", default=None, help="eval soru dosyasi (yaml; varsayilan eval/questions.yaml)")
    ap.add_argument("--out", default=None, help="eval rapor dosyasi (md; varsayilan outputs/testler/hibrit_eval.md)")
    args = ap.parse_args(argv)

    if not args.eval:
        soru = (args.soru or "").strip()
        if not soru:
            ap.print_usage(sys.stderr)
            print('hata: soru gerekli (veya --eval). Ornek: python hybrid_ask.py "phugoid nedir?"',
                  file=sys.stderr)
            return 2
        run_one(soru, kisa=args.kisa, motor=args.motor)
        return 0

    import yaml
    from datetime import date
    kok = ROOT
    qyolu = Path(args.questions) if args.questions else (kok / "eval" / "questions.yaml")
    with open(qyolu, encoding="utf-8") as f:
        qs = yaml.safe_load(f) or []
    nq = len(qs)
    esik = etkin_esik(kok)
    outp = Path(args.out) if args.out else (kok / "outputs" / "testler" / "hibrit_eval.md")
    outp.parent.mkdir(parents=True, exist_ok=True)
    rows, detay = [], []
    for qrow in qs:
        q = qrow["soru"]
        print(f"### {qrow['id']} :: {q[:60]}", flush=True)
        r = ask_hibrit(q, motor=args.motor)
        rows.append({"id": qrow["id"], "soru": q, **r})
        print(f"  -> {r['motor']} (rr={r['best_rr']:.2f}, ret={r['ret']}) "
              f"ret={r['ret_s']} sn uretim={r['gen_s']} sn toplam={r['wall_s']} sn", flush=True)
        detay += [f"### [{qrow['id']}] {q}", "",
                  f"**Motor:** {r['etiket']}",
                  f"**Motor kodu:** {r['motor']}",
                  f"**Ret:** {'evet' if r['ret'] else 'hayır'}",
                  f"**Sure:** arama {r['ret_s']} sn · üretim {r['gen_s']} sn · toplam {r['wall_s']} sn",
                  f"**Fallback:** {'EVET (rr < %g)' % esik if r['fallback'] else 'hayır'}"]
        if r.get("motor_uyari"):
            detay.append(f"**Motor uyarısı:** {r['motor_uyari']}")
        if r.get("hata"):
            detay.append(f"**Hata:** {r['hata']}")
        if r.get("gecersiz_atif"):
            detay.append(f"**Geçersiz atıf:** {', '.join(r['gecersiz_atif'])}")
        if r.get("uyari"):
            detay.append(f"**Uyarı:** {r['uyari']}")
        if r.get("sources_note"):
            detay.append(f"**Kaynak notu:** {r['sources_note']}")
        detay += ["", r["etiket"], "", r["text"], "", "Kaynaklar:"]
        if r["sources"]:
            detay += [f"- {s}" for s in r["sources"]]
        else:
            detay.append(f"- ({r.get('sources_note') or 'kaynak yok'})")
        detay.append("")

    motor_etiket = args.motor or "config/varsayılan"
    lines = ["# Hibrit Yönlendirici Eval — KOVAN (ikinci arama turu; LightRAG isteğe bağlı)", "",
             f"Tarih: {date.today().isoformat()} · Eşik: best_rr < {esik:g} → ikinci tur · {nq} soru · motor: {motor_etiket}", "",
             "| Soru | Motor | En iyi rr | Arama sn | Üretim sn | Toplam sn | Ret | Uyarı |",
             "|---|---|---|---|---|---|---|---|"]
    for r in rows:
        notlar = []
        if r.get("hata"):
            notlar.append(f"HATA: {r['hata']}")
        if r.get("gecersiz_atif"):
            notlar.append("geçersiz atıf: " + ", ".join(r["gecersiz_atif"]))
        if r.get("uyari") and not r.get("gecersiz_atif"):
            notlar.append(r["uyari"])
        if r.get("motor_uyari"):
            notlar.append(r["motor_uyari"][:120])
        uy = " ".join(notlar).replace("|", "/") or "-"
        lines.append(f"| [{r['id']}] {r['soru'][:50]} | {r['motor']} | "
                     f"{r['best_rr']:.2f} | {r['ret_s']} | {r['gen_s']} | {r['wall_s']} | "
                     f"{'EVET' if r['ret'] else 'hayır'} | {uy} |")
    fb = sum(1 for r in rows if r["fallback"])
    red = sum(1 for r in rows if r["ret"])
    hata = sum(1 for r in rows if str(r["motor"]).startswith("HATA"))
    gec = sum(1 for r in rows if r.get("gecersiz_atif"))
    lines += ["", f"**Fallback tetiklenen soru:** {fb}/{nq} · **RET:** {red} · **HATA:** {hata} · **Geçersiz atıf:** {gec}", "",
              f"**Motor dağılımı:** {_eval_motor_ozet(rows)}", "",
              "---", "", "## Soru başına tam cevaplar", ""] + detay
    outp.write_text("\n".join(lines), encoding="utf-8")
    print("rapor:", outp, flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())

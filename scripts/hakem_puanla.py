# -*- coding: utf-8 -*-
"""KOVAN — Hakem (ikinci model) ile cevap sadakati (faithfulness) puanlama (H6).

Ne yapar
--------
Bir cevabı, cevabın dayanması gereken KAYNAK METİNLERİYLE karşılaştırır ve 0-5 arası
sadakat puanı + desteklenmeyen iddialar listesi + kısa gerekçe üretir. Hakem, cevabı
üreten KovanLLM oturumundan AYRI bir çağrı/istemdir (kendi oturumu):

  * Varsayılan: `KovanLLM().ask(...)` — her çağrı yeni oturum (ikinci model rolü için ayrı
    hakem istemi kullanılır; model adı `KOVAN_HAKEM_MODEL` / `--model` ile etiketlenir).
  * İkinci uç (isteğe bağlı): `KOVAN_HAKEM_URL` (OpenAI-uyumlu /chat/completions tabanı),
    `KOVAN_HAKEM_API_KEY`, `KOVAN_HAKEM_MODEL` verilirse istek o uca gider (stdlib urllib).

Çıktı JSON'u (puanla dönüşü)
----------------------------
  {"sadakat_puan": 0-5 veya None, "sadakat_01": 0-1 veya None,
   "desteklenmeyen_iddialar": [str], "gerekce": str,
   "hakem_model": str, "ham_yanit": str, "hata": None | str}

Komut satırı
------------
  py hakem_puanla.py --girdi kayit.json --cikti puan.json [--model M] [--istem V]
  girdi: {"soru","cevap","kaynaklar":[{"kaynak","metin"}|str]} ya da bu tür kayıtların listesi
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
import urllib.request
from pathlib import Path

HAKEM_MODEL_ENV = "KOVAN_HAKEM_MODEL"
HAKEM_URL_ENV = "KOVAN_HAKEM_URL"
HAKEM_KEY_ENV = "KOVAN_HAKEM_API_KEY"
HAKEM_ISTEM_ENV = "KOVAN_HAKEM_ISTEM"
SADAKAT_ESIK = 0.6          # 0-1 ölçeğinde: altı "sadakatsiz" sayılır
KAYNAK_MAX_KAR = 2500       # kaynak başına prompt'a giren en fazla karakter
TOPLAM_MAX_KAR = 12000      # tüm kaynaklar için üst sınır
ISTEMLER = ("standart", "denetci")  # yapılandırılabilir hakem istemi (KOVAN_HAKEM_ISTEM)

SISTEM_ISTEMI = (
    "Sen bağımsız bir hakem değerlendiricisin. Sana bir SORU, bir CEVAP ve CEVABIN dayanması "
    "gereken KAYNAK METİNLERİ verilir. Görevin: CEVAP'taki her olgusal iddiayı KAYNAK "
    "METİNLERİYLE karşılaştırmak. Kaynaklarda açıkça desteklenmeyen (uydurma) iddiaları "
    "listele. Kaynak metinleri arasında 'G-kart:' etiketiyle verilen GRAF BİLGİ KARTLARI da "
    "bağlamın parçasıdır; cevaptaki [G1], [G2] gibi atıflar bu kartlarla doğrulanır. "
    "Cevap kaynaklarda olmayan bir bilgi uyduruyorsa puanı düşür. Cevap 'Kaynaklarda "
    "yok' diyorsa ve kaynaklar gerçekten soruyu cevaplamaya yetmiyorsa 5 ver. Cevap boşsa 0 ver.\n"
    "Puan ölçeği: 5 = tüm iddialar kaynaklarda açıkça destekli; 4 = küçük ayrıntılar eksik; "
    "3 = kısmen destekli; 2 = önemli iddialar desteklenmiyor; 1 = çoğu uydurma; "
    "0 = kaynaklarla ilgisiz / tamamen uydurma.\n"
    "SADECE şu JSON nesnesini döndür (başka metin yazma): "
    '{"sadakat_puan": <0-5 sayı>, "desteklenmeyen_iddialar": ["..."], "gerekce": "<kısa>"}'
)

SISTEM_ISTEMI_DENETCI = (
    SISTEM_ISTEMI + "\nEk kural (denetçi istemi): önce cevaptaki atıf etiketlerini ([K1], [G1]) "
    "kontrol et; atfedilen kaynakta o bilgi yoksa bunu desteklenmeyen iddia say."
)


def istem_metni(istem: str | None = None) -> str:
    """Hakem sistem istemi (KOVAN_HAKEM_ISTEM / --istem: 'standart' | 'denetci')."""
    v = str(istem or os.environ.get(HAKEM_ISTEM_ENV) or "standart").strip().lower()
    if v in ("denetci", "denetçi", "sikii-denetci"):
        return SISTEM_ISTEMI_DENETCI
    return SISTEM_ISTEMI


def kaynaklari_hazirla(kaynaklar) -> str:
    """Kaynak listesini prompt bloğuna çevirir (kaynak başına ve toplam karakter sınırlı)."""
    if kaynaklar is None:
        return "(kaynak metni verilmedi)"
    if isinstance(kaynaklar, str):
        kaynaklar = [{"kaynak": "kaynak", "metin": kaynaklar}]
    parcalar, toplam = [], 0
    for i, k in enumerate(kaynaklar or [], 1):
        if isinstance(k, dict):
            etiket = str(k.get("kaynak") or k.get("etiket") or k.get("book") or f"K{i}")
            metin = str(k.get("metin") or k.get("text") or "")
        else:
            etiket, metin = f"K{i}", str(k)
        metin = re.sub(r"\s+", " ", metin).strip()[:KAYNAK_MAX_KAR]
        blok = f"[{i}] ({etiket})\n{metin}"
        if toplam + len(blok) > TOPLAM_MAX_KAR:
            kalan = TOPLAM_MAX_KAR - toplam
            if kalan > 200:
                parcalar.append(blok[:kalan])
            break
        parcalar.append(blok)
        toplam += len(blok)
    return "\n\n".join(parcalar) if parcalar else "(kaynak metni yok)"


def prompt_kur(soru: str, cevap: str, kaynaklar, istem: str | None = None) -> str:
    return (istem_metni(istem) + "\n\n### SORU\n" + str(soru or "").strip() +
            "\n\n### KAYNAK METİNLERİ\n" + kaynaklari_hazirla(kaynaklar) +
            "\n\n### CEVAP\n" + str(cevap or "").strip() + "\n\n### HAKEM JSON")


def json_ayikla(metin) -> dict | None:
    """Model çıktısından ilk JSON nesnesini ayıklar (kod bloğu / çevre metni toleranslı)."""
    if isinstance(metin, dict):
        return metin
    s = str(metin or "").strip()
    if not s:
        return None
    s = re.sub(r"^```(?:json)?\s*", "", s)
    s = re.sub(r"\s*```\s*$", "", s)
    for aday in _json_adaylari(s):
        try:
            d = json.loads(aday)
            if isinstance(d, dict):
                return d
        except Exception:
            continue
    return None


def _json_adaylari(s: str):
    """Metin içindeki dengeli süslü parantez bloklarını (dıştan içe) üretir."""
    bas = s.find("{")
    while bas != -1:
        derinlik, icinde_str, kacis = 0, False, False
        for i in range(bas, len(s)):
            c = s[i]
            if icinde_str:
                if kacis:
                    kacis = False
                elif c == "\\":
                    kacis = True
                elif c == '"':
                    icinde_str = False
                continue
            if c == '"':
                icinde_str = True
            elif c == "{":
                derinlik += 1
            elif c == "}":
                derinlik -= 1
                if derinlik == 0:
                    yield s[bas:i + 1]
                    break
        bas = s.find("{", bas + 1)


def _sayi(x):
    try:
        f = float(str(x).strip().replace(",", "."))
    except (TypeError, ValueError):
        return None
    if f != f or f in (float("inf"), float("-inf")):
        return None
    return f


def hakem_sonucu_ayikla(ham_metin, model: str = "") -> dict:
    """Hakem modelinin ham metnini standart sonuç sözlüğüne çevirir."""
    out = {"sadakat_puan": None, "sadakat_01": None, "desteklenmeyen_iddialar": [],
           "gerekce": "", "hakem_model": model, "ham_yanit": str(ham_metin or "")[:4000],
           "hata": None}
    d = json_ayikla(ham_metin)
    if not isinstance(d, dict):
        out["hata"] = "hakem yaniti ayristirilamadi (JSON yok)"
        return out
    puan = _sayi(d.get("sadakat_puan", d.get("puan", d.get("sadakat"))))
    if puan is None:
        out["hata"] = "hakem yanitinda sadakat_puan yok/gecersiz"
        return out
    puan = max(0.0, min(5.0, puan))
    out["sadakat_puan"] = round(puan, 3)
    out["sadakat_01"] = round(puan / 5.0, 4)
    iddialar = d.get("desteklenmeyen_iddialar")
    if isinstance(iddialar, str):
        iddialar = [iddialar] if iddialar.strip() else []
    if not isinstance(iddialar, list):
        iddialar = []
    out["desteklenmeyen_iddialar"] = [str(x).strip() for x in iddialar if str(x).strip()]
    out["gerekce"] = str(d.get("gerekce") or d.get("aciklama") or "").strip()
    if puan >= 4.5 and out["desteklenmeyen_iddialar"]:
        # tutarsiz hakem yaniti: yuksek puan ama desteklenmeyen iddia var -> en fazla 3.5
        out["sadakat_puan"] = 3.5
        out["sadakat_01"] = 0.7
    return out


class HakemLLM:
    """Hakem modeli çağrısı: KOVAN_HAKEM_URL varsa OpenAI-uyumlu uç, yoksa KovanLLM (ayrı oturum)."""

    def __init__(self, model: str | None = None, istem: str | None = None, llm=None,
                 url: str | None = None, api_key: str | None = None):
        self.model = (model or os.environ.get(HAKEM_MODEL_ENV) or "").strip()
        self.istem = istem
        self._llm = llm  # test/geriye uyum: çağrılabilir ya da ask(text)->dict nesnesi
        self.url = (url if url is not None else os.environ.get(HAKEM_URL_ENV, "")).strip().rstrip("/")
        self.api_key = api_key if api_key is not None else os.environ.get(HAKEM_KEY_ENV, "")
        self.etiket = (self.model if self.url else
                       (f"KovanLLM:{self.model or 'varsayilan'}+hakem-istem"))

    def _kovan_sor(self, prompt: str) -> str:
        if self._llm is not None:
            r = self._llm.ask(prompt) if hasattr(self._llm, "ask") else self._llm(prompt)
        else:
            from kovan_llm import KovanLLM
            r = KovanLLM().ask(prompt)
        if isinstance(r, str):
            return r
        if isinstance(r, dict):
            if r.get("error"):
                raise RuntimeError(f"hakem LLM hatasi: {r.get('error')}")
            return str(r.get("text") or "")
        return str(r or "")

    def _openai_uyumlu_sor(self, prompt: str) -> str:
        govde = {"model": self.model or "default",
                 "messages": [{"role": "user", "content": prompt}], "temperature": 0}
        basliklar = {"Content-Type": "application/json"}
        if self.api_key:
            basliklar["Authorization"] = f"Bearer {self.api_key}"
        adres = self.url
        if not adres.endswith("/chat/completions"):
            adres = adres + "/chat/completions" if adres.endswith("/v1") else adres + "/v1/chat/completions"
        req = urllib.request.Request(adres, data=json.dumps(govde).encode("utf-8"),
                                     headers=basliklar, method="POST")
        with urllib.request.urlopen(req, timeout=300) as r:
            d = json.loads(r.read().decode("utf-8", "replace"))
        return str(d["choices"][0]["message"]["content"])

    def sor(self, prompt: str) -> str:
        if self.url:
            return self._openai_uyumlu_sor(prompt)
        return self._kovan_sor(prompt)


def puanla(soru: str, cevap: str, kaynaklar, llm=None, model: str | None = None,
           istem: str | None = None) -> dict:
    """Bir cevabı kaynaklarla karşılaştırıp hakem puanını döndürür.

    llm: HakemLLM ya da ask(text)->dict/str çağrılabilir/nesne (testlerde sahte LLM).
    """
    if llm is None:
        hakem = HakemLLM(model=model, istem=istem)
    elif isinstance(llm, HakemLLM):
        hakem = llm
    else:
        hakem = HakemLLM(model=model, istem=istem, llm=llm)
    if not str(cevap or "").strip():
        return {"sadakat_puan": 0.0, "sadakat_01": 0.0, "desteklenmeyen_iddialar": [],
                "gerekce": "bos cevap", "hakem_model": hakem.etiket, "ham_yanit": "", "hata": None}
    prompt = prompt_kur(soru, cevap, kaynaklar, istem=istem)
    t0 = time.time()
    try:
        ham = hakem.sor(prompt)
    except Exception as e:  # noqa: BLE001
        return {"sadakat_puan": None, "sadakat_01": None, "desteklenmeyen_iddialar": [],
                "gerekce": "", "hakem_model": hakem.etiket, "ham_yanit": "",
                "hata": f"{type(e).__name__}: {e}", "sure_sn": round(time.time() - t0, 2)}
    out = hakem_sonucu_ayikla(ham, model=hakem.etiket)
    if out.get("hata"):
        # JSON ayrıştırılamadıysa bir kez daha dene (hakem bazen JSON dışına metin ekliyor)
        try:
            hatirlatma = ("\n\nÖNEMLİ: Yanıtın YALNIZCA geçerli bir JSON nesnesi olsun "
                          '(ör. {"sadakat_puan": 3, "desteklenmeyen_iddialar": [], "gerekce": "..."}); '
                          "başka hiçbir metin yazma.")
            ham2 = hakem.sor(prompt + hatirlatma)
            out2 = hakem_sonucu_ayikla(ham2, model=hakem.etiket)
            if not out2.get("hata"):
                out = out2
            else:
                out["ham_yanit"] = (out.get("ham_yanit", "") + "\n--- 2. deneme (JSON yok) ---\n"
                                    + out2.get("ham_yanit", ""))[:4000]
                out["hata"] = out2.get("hata") or out.get("hata")
                out["deneme"] = 2
        except Exception as e:  # noqa: BLE001
            out["hata"] = out.get("hata") or f"{type(e).__name__}: {e}"
    out["sure_sn"] = round(time.time() - t0, 2)
    return out


def main(argv=None, llm=None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    ap = argparse.ArgumentParser(description="KOVAN hakem puanlayici (cevap sadakati, 0-5)")
    ap.add_argument("--girdi", required=True, help="JSON: {soru, cevap, kaynaklar} ya da bunların listesi")
    ap.add_argument("--cikti", default=None, help="JSON çıktı yolu (boş: ekrana yaz)")
    ap.add_argument("--model", default=None, help=f"hakem model etiketi ({HAKEM_MODEL_ENV})")
    ap.add_argument("--istem", default=None, help=f"istem çeşidi: standart | denetci ({HAKEM_ISTEM_ENV})")
    a = ap.parse_args(argv)
    girdi = json.loads(Path(a.girdi).read_text(encoding="utf-8"))
    tekil = isinstance(girdi, dict)
    kayitlar = [girdi] if tekil else list(girdi)
    sonuc = []
    for k in kayitlar:
        sonuc.append(puanla(k.get("soru", ""), k.get("cevap", ""), k.get("kaynaklar"), llm=llm,
                            model=a.model, istem=a.istem))
    cikti = sonuc[0] if tekil else sonuc
    metin = json.dumps(cikti, ensure_ascii=False, indent=2)
    if a.cikti:
        Path(a.cikti).parent.mkdir(parents=True, exist_ok=True)
        Path(a.cikti).write_text(metin + "\n", encoding="utf-8")
        print("hakem puanlari:", a.cikti, flush=True)
    else:
        print(metin)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

# -*- coding: utf-8 -*-
"""Kaynak toplama akışı: ara → tekilleştir → zenginleştir → politika → sırala → indir → raporla.

Programatik API: ara(), topla(), indir_job(), devam(), onayla(), rapor(), kaynaklar_bilgisi(), temizle().
CLI: scripts/kaynak_topla.py
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
import uuid
from datetime import datetime, timedelta
from pathlib import Path

import kaynak_veri as kv
from . import adaptorler as adp
from . import entegrasyon, esle, kuyruk, politika
from . import rapor as rapor_mod  # modül; aşağıdaki public rapor() fonksiyonu adı gölgelemesin
from .ayarlar import Ayarlar, ayarlari_yukle, maskele_metin
from .http import HttpIstemci, Onbellek
from .indir import GuvenliIndirici
from .kayit import (Kayit, Sorgu, _yaz_atomik as _metin_yaz, json_oku, json_yaz, jsonl_oku, jsonl_yaz,
                    kayit_id, simdi_iso, slug_uret)


# --------------------------------------------------------------------------- yardımcılar

def _istemci_kur(ay: Ayarlar, istemci=None, onbellek: bool = True):
    if istemci is not None:
        return istemci, None
    onb = Onbellek(ay.onbellek_yolu()) if (ay.onbellek and onbellek) else None
    return HttpIstemci(ay, onb), onb


def _uyarilar(adaptorler, ay: Ayarlar, ham: list[dict], eposta=None) -> list[str]:
    u: list[str] = []
    adlar = {a.ad for a in (adaptorler or [])}
    oa_satir = next((r for r in (ham or []) if r.get("anahtar") == "openalex"), None)
    if "openalex" in adlar and not ay.openalex_key and (oa_satir is None or not oa_satir.get("tamam")):
        u.append("OpenAlex anahtarı yok: paylaşımlı günlük kota nedeniyle 429 alınabilir (OPENALEX_API_KEY önerilir).")
    ep = (eposta or ay.eposta_etkin() or "").strip()
    if not ep:
        u.append("ILETISIM_EPOSTASI yok: polite pool ve Unpaywall zenginleştirmesi sınırlı/atlanır.")
    if any(a.ad == "core" and not ay.core_key for a in (adaptorler or [])):
        u.append("CORE_API_KEY yok: CORE kaynağı atlanır.")
    if ham and all(not r.get("kayitlar") for r in ham):
        u.append("Hiçbir kaynaktan sonuç gelmedi; sağlayıcı hata/ipuçlarına ve sorguya bak.")
    return u


def _zenginlestir(kayitlar: list[Kayit], istemci, ay: Ayarlar) -> int:
    """Unpaywall + Internet Archive metadata + Europe PMC XML adayı (yalnız eksikleri doldurur)."""
    from .adaptorler import archive as archive_mod, europepmc as epmc_mod, unpaywall as upw_mod
    say = 0
    for k in kayitlar:
        once = json.dumps(k.to_dict(), sort_keys=True, default=str)
        try:
            if k.doi and ay.eposta_etkin():
                upw_mod.zenginlestir(k, istemci, ay)
            ia_var = bool((k.dis_kimlikler or {}).get("ia"))
            if ia_var and (k.acik_erisim is True or k.erisim_ipucu == "kamu_mali"):
                archive_mod.metadata_zenginlestir(k, istemci, ay)
            epmc_mod.xml_adayi_ekle(k)
        except Exception:
            pass
        if json.dumps(k.to_dict(), sort_keys=True, default=str) != once:
            say += 1
    return say


def _sorgu_kur(sorgu_metni, *, limit, yil_min, yil_max, dil, turler, oa_only, min_atif, ifadeler,
               eposta, adlar: list, ek=None, timeout_s: int = 25) -> Sorgu:
    return Sorgu(q=sorgu_metni, ifadeler=list(ifadeler or []), limit=limit, yil_min=yil_min, yil_max=yil_max,
                 dil=dil, turler=list(turler) if turler else None, oa_only=bool(oa_only), min_atif=min_atif,
                 timeout_s=timeout_s, eposta=eposta, kaynaklar=[a.ad for a in adlar], ek=dict(ek or {}))


def ara(sorgu_metni, *, kaynaklar=None, limit=10, yil_min=None, yil_max=None, dil=None, turler=None,
        oa_only=False, min_atif=None, ifadeler=None, eposta=None, ayarlar: Ayarlar | None = None, istemci=None,
        adaptorler=None, zenginlestir_et: bool = True, ek=None, onbellek: bool = True, kisisel_dahil: bool = True) -> dict:
    """Arama + tekilleştirme + zenginleştirme + politika + sıralama (dosya yazmaz)."""
    t0 = time.monotonic()
    ay = ayarlar or ayarlari_yukle()
    if eposta and str(eposta).strip():
        # --eposta / eposta parametresi Ayarlar'a da yansır: Unpaywall, UA mailto ve uyarılar aynı değeri görür.
        ay = ay.ile(eposta=str(eposta).strip())
    ist, onb = _istemci_kur(ay, istemci, onbellek=onbellek)
    try:
        adlar = list(adaptorler) if adaptorler is not None else adp.adaptor_sec(kaynaklar)
        sorgu = _sorgu_kur(sorgu_metni, limit=limit, yil_min=yil_min, yil_max=yil_max, dil=dil, turler=turler,
                           oa_only=oa_only, min_atif=min_atif, ifadeler=ifadeler, eposta=eposta, adlar=adlar,
                           ek=ek, timeout_s=ay.zaman_asimi)
        ham = adp.hepsini_ara(sorgu, adlar, ist, isci=ay.isci)
        uyarilar = _uyarilar(adlar, ay, ham, eposta)
        tum = [k for r in ham for k in (r.get("kayitlar") or [])]
        tek = esle.tekillestir(tum)
        zsay = _zenginlestir(tek, ist, ay) if (zenginlestir_et and tek) else 0
        tek = esle.filtrele(tek, sorgu)
        for k in tek:
            politika.siniflandir(k)
        esle.puanla(tek, ham, sorgu)
        return {"tamam": True, "sorgu": sorgu_metni, "sorgu_nesnesi": sorgu, "kaynaklar": ham, "kayitlar": tek,
                "ham_kayit": len(tum), "tekil_kayit": len(tek), "zenginlestirilen": zsay, "uyarilar": uyarilar,
                "sure_ms": int((time.monotonic() - t0) * 1000), "zenginlestirildi": bool(zenginlestir_et)}
    finally:
        if onb is not None:
            try:
                onb.kapat()
            except Exception:
                pass


def _onay_satiri(k: Kayit) -> dict:
    neden = k.hukuki_durum or "bilinmiyor"
    oneri = "kisisel" if neden in ("acik_erisim_lisanssiz", "telifli_serbest_erisim", "onizleme", "odunc_kisitli") else None
    return {"id": k.id, "baslik": k.baslik, "yil": k.yil, "doi": k.doi, "url": k.url, "kaynaklar": k.kaynaklar,
            "neden": neden, "oneri": oneri, "kanit": (k.kanit or [])[:6]}


def _ciktilar(is_dir: Path) -> dict:
    return {"jsonl": str(is_dir / "sonuclar.jsonl"), "csv": str(is_dir / "sonuclar.csv"),
            "rapor": str(is_dir / "rapor.md"), "durum": str(is_dir / "durum.json"),
            "kuyruk": str(is_dir / "kaynak_kuyrugu.jsonl"), "indirilenler": str(is_dir / "indirilenler.json"),
            "onay_bekleyen": str(is_dir / "onay_bekleyen.jsonl")}


def _raporlari_yaz(is_dir: Path, st: dict, kayitlar: list[Kayit], indirme_sonuclari: list[dict],
                   uyarilar: list[str] | None = None) -> dict:
    """Tüm çıktı dosyalarını atomik yazar; durum sözlüğünü döndürür."""
    jid = st.get("job_id") or is_dir.name
    prm = st.get("parametreler") or {}
    sorgu = prm.get("sorgu") or ""
    kds = st.get("kaynak_durumlari") or []
    uy = list(uyarilar if uyarilar is not None else (st.get("uyarilar") or []))
    jsonl_yaz(is_dir / "sonuclar.jsonl", kayitlar)
    _metin_yaz(is_dir / "sonuclar.csv", rapor_mod.csv_metni(kayitlar))
    kuyruk.kuyruk_yaz(is_dir / "kaynak_kuyrugu.jsonl", [k for k in kayitlar if k.durum is not None])
    json_yaz(is_dir / "indirilenler.json", indirme_sonuclari)
    onay = [_onay_satiri(k) for k in kayitlar if k.kosul == "belirsiz" and k.hukuki_durum != "politika_disi"]
    jsonl_yaz(is_dir / "onay_bekleyen.jsonl", onay)
    durum = rapor_mod.durum_uret(kds, kayitlar, indirme_sonuclari, uy, sorgu, jid, prm)
    md = rapor_mod.md_rapor(sorgu, jid, kds, kayitlar, indirme_sonuclari, uy, prm,
                        onay_bekleyenler=[k for k in kayitlar if k.kosul == "belirsiz" and k.hukuki_durum != "politika_disi"])
    json_yaz(is_dir / "durum.json", durum)
    _metin_yaz(is_dir / "rapor.md", md)
    st["ciktilar"] = _ciktilar(is_dir)
    st["uyarilar"] = uy
    st["guncellendi"] = simdi_iso()
    st["sayaclar"] = {"ham": durum.get("ham_kayit"), "tekil": durum.get("tekil_kayit"),
                      "acik": (durum.get("kosul_dagilimi") or {}).get("acik", 0),
                      "kisisel": (durum.get("kosul_dagilimi") or {}).get("kisisel", 0),
                      "belirsiz": (durum.get("kosul_dagilimi") or {}).get("belirsiz", 0),
                      "indirilen": durum.get("indirilen_dosya", 0), "red": sum((durum.get("red_sayilari") or {}).values())}
    st["durum_sayaclari"] = {"ham_kayit": durum.get("ham_kayit"), "tekil_kayit": durum.get("tekil_kayit"),
                             "acik_erisim": durum.get("acik_erisim"), "kosul_dagilimi": durum.get("kosul_dagilimi"),
                             "indirilen_dosya": durum.get("indirilen_dosya"), "red_sayilari": durum.get("red_sayilari")}
    json_yaz(is_dir / "is.json", st)
    return durum


def _dosya_alani(k: Kayit, res: dict) -> dict:
    # "ad" rapor/kuyruk için tercih edilen addır; "dosya_adi" eski CSV export ve dış tüketiciler için korunur.
    return {"ad": res.get("dosya_adi"), "dosya_adi": res.get("dosya_adi"), "bicim": res.get("bicim"),
            "boyut": res.get("boyut"), "sayfa": res.get("sayfa"), "sha256": res.get("sha256"),
            "yol": f"gelen/{res.get('dosya_adi')}" if res.get("dosya_adi") else None,
            "kaynak_url": res.get("kaynak_url"), "indirilme_zamani": simdi_iso()}


def _sonuc_koy(liste: list[dict], res: dict) -> None:
    for i, r in enumerate(liste):
        if r.get("id") == res.get("id"):
            liste[i] = res
            return
    liste.append(res)


# --------------------------------------------------------------------------- topla

def topla(sorgu_metni, *, kaynaklar=None, limit=10, yil_min=None, yil_max=None, dil=None, turler=None,
          oa_only=False, min_atif=None, ifadeler=None, eposta=None, indir=False, indirme_limiti=10,
          kisisel_dahil=True, cikti=None, job_id=None, petek=None, ayarlar: Ayarlar | None = None, istemci=None,
          adaptorler=None, zenginlestir_et: bool = True, ham_sakla: bool = False, kimlik_zorunlu: bool = False,
          eski_csv=None, kategori=None, manifest_onerisi_et: bool = False, petek_senkron: bool = False,
          grind: bool = False, ek=None, uyku=time.sleep, onbellek: bool = True,
          indirici: GuvenliIndirici | None = None, url_denetci=None, acici=None) -> dict:
    """Tam iş: iş klasörü açar, arar, indirir (isteğe bağlı), raporları yazar."""
    ay = ayarlar or ayarlari_yukle()
    kok_jid = job_id or f"{slug_uret(sorgu_metni, 40)}-{datetime.now().strftime('%Y%m%d-%H%M%S')}"
    if cikti:
        is_dir = Path(cikti)
        jid = job_id or is_dir.name
    else:
        jid, n = kok_jid, 1
        while (Path(ay.kaynak_dir) / "isler" / jid).exists():
            n += 1
            jid = f"{kok_jid}-{n}"
        is_dir = Path(ay.kaynak_dir) / "isler" / jid
    if is_dir.exists() and (is_dir / ".kilit").exists():
        raise RuntimeError(f"iş kilitli/sürüyor: {is_dir}")
    is_dir.mkdir(parents=True, exist_ok=True)
    (is_dir / ".kilit").write_text(json.dumps({"pid": os.getpid(), "zaman": simdi_iso()}), encoding="utf-8")
    adlar = list(adaptorler) if adaptorler is not None else adp.adaptor_sec(kaynaklar)
    parametreler = {
        "sorgu": sorgu_metni, "kaynaklar": [a.ad for a in adlar], "limit": limit,
        "yil_min": yil_min, "yil_max": yil_max, "dil": dil, "turler": list(turler) if turler else None,
        "oa_only": bool(oa_only), "min_atif": min_atif, "ifadeler": list(ifadeler or []),
        "indir": bool(indir), "indirme_limiti": indirme_limiti, "kisisel_dahil": bool(kisisel_dahil),
        "ham_sakla": bool(ham_sakla), "kimlik_zorunlu": bool(kimlik_zorunlu),
        "petek": str(petek) if petek else None, "cikti": str(is_dir),
    }
    st = {"surum": "1.0", "job_id": jid, "olusturuldu": simdi_iso(), "guncellendi": simdi_iso(),
          "durum": "arama", "asamalar": {"arama": "suruyor", "tekillestirme": "bekliyor", "zenginlestirme": "bekliyor",
                                         "politika": "bekliyor", "indirme": "bekliyor", "rapor": "bekliyor"},
          "parametreler": parametreler, "kaynak_durumlari": [], "sayaclar": {},
          "ayarlar": {"gelen_dir": str(ay.gelen_dir), "kaynak_dir": str(ay.kaynak_dir)}}
    json_yaz(is_dir / "is.json", st)
    try:
        sonuc = ara(sorgu_metni, kaynaklar=kaynaklar, limit=limit, yil_min=yil_min, yil_max=yil_max, dil=dil,
                    turler=turler, oa_only=oa_only, min_atif=min_atif, ifadeler=ifadeler, eposta=eposta,
                    ayarlar=ay, istemci=istemci, adaptorler=adlar, zenginlestir_et=zenginlestir_et, ek=ek,
                    onbellek=onbellek, kisisel_dahil=kisisel_dahil)
        kayitlar: list[Kayit] = sonuc["kayitlar"]
        for k in kayitlar:
            k.job_id = jid
        uyarilar = list(sonuc["uyarilar"])
        st["kaynak_durumlari"] = [rapor_mod.durum_satiri(r) for r in sonuc["kaynaklar"]]
        st["ham_kayit"] = sonuc["ham_kayit"]
        st["asamalar"].update({"arama": "tamam", "tekillestirme": "tamam",
                               "zenginlestirme": "tamam" if sonuc.get("zenginlestirildi") else "atlandi",
                               "politika": "tamam"})
        st["durum"] = "indirme" if indir else "rapor"
        json_yaz(is_dir / "is.json", st)

        indirme_sonuclari: list[dict] = []
        if indir and kayitlar:
            if indirici is None:
                indirici = GuvenliIndirici(ay, gelen_dir=ay.gelen_dir, ham_dir=(is_dir / "ham" if ham_sakla else None),
                                           kisisel_dahil=kisisel_dahil, uyku=uyku, kimlik_zorunlu=kimlik_zorunlu,
                                           url_denetci=url_denetci, acici=acici)
            st["asamalar"]["indirme"] = "suruyor"
            basarili = 0
            denenen = 0
            for k in kayitlar:
                if indirme_limiti and int(indirme_limiti) > 0 and basarili >= int(indirme_limiti):
                    break
                izin, _neden = politika.indirilebilir_mi(k, kisisel_dahil)
                if not izin:
                    continue
                res = indirici.indir_kayit(k)
                denenen += 1
                res = {"id": k.id, "baslik": k.baslik, **res, "zaman": simdi_iso()}
                k.durum = res.get("durum")
                if k.durum in ("dogrulandi", "mevcut"):
                    k.dosya = _dosya_alani(k, res)
                    basarili += 1
                    if not k.notlar:
                        k.notlar = res.get("not") or ""
                _sonuc_koy(indirme_sonuclari, res)
            st["asamalar"]["indirme"] = f"bitti ({denenen} deneme, {basarili} başarılı)"
        else:
            st["asamalar"]["indirme"] = "atlandi"

        # eski CSV export (isteğe bağlı)
        if eski_csv:
            try:
                n_satir = kuyruk.eski_csv_export(eski_csv, kayitlar, kategori or "")
                st["eski_csv"] = {"yol": str(eski_csv), "satir": n_satir}
                if n_satir == 0:
                    uyarilar.append("eski CSV export: dışa aktarılacak doğrulanmış PDF bulunamadı.")
            except Exception as e:
                uyarilar.append(f"eski CSV export başarısız: {e}")

        # manifest önerisi
        if manifest_onerisi_et:
            rows = [kuyruk.kuyruk_satiri(k) for k in kayitlar if k.durum is not None]
            _metin_yaz(is_dir / "manifest_onerisi.yaml", entegrasyon.manifest_onerisi(rows))

        # petek senkronu
        if petek_senkron and petek:
            rows = [kuyruk.kuyruk_satiri(k) for k in kayitlar if k.durum is not None]
            try:
                st["kimlik_senkron"] = entegrasyon.kimlik_senkron(petek, rows)
            except Exception as e:
                uyarilar.append(f"kimlik senkronu başarısız: {e}")
        elif manifest_onerisi_et and petek:
            rows = [kuyruk.kuyruk_satiri(k) for k in kayitlar if k.durum is not None]
            _metin_yaz(is_dir / "manifest_onerisi.yaml", entegrasyon.manifest_onerisi(rows))

        # raporlar
        st["asamalar"]["rapor"] = "suruyor"
        durum = _raporlari_yaz(is_dir, st, kayitlar, indirme_sonuclari, uyarilar)
        st["asamalar"]["rapor"] = "tamam"
        st["durum"] = "bitti"
        st["guncellendi"] = simdi_iso()
        json_yaz(is_dir / "is.json", st)

        # isteğe bağlı otomatik öğütme
        if grind and petek:
            try:
                komut = [sys.executable, str(Path(__file__).resolve().parents[1] / "kovan_grind.py"),
                         "--space", str(petek), "--inbox", str(ay.gelen_dir), "--once"]
                cp = subprocess.run(komut, capture_output=True, text=True, timeout=3600)
                st["grind"] = {"rc": cp.returncode, "cikti": (cp.stdout or "")[-1500:], "hata": (cp.stderr or "")[-800:]}
            except Exception as e:
                st["grind"] = {"rc": None, "hata": f"{type(e).__name__}: {e}"}
            json_yaz(is_dir / "is.json", st)

        return {"tamam": True, "job_id": jid, "is_dir": str(is_dir), "sorgu": sorgu_metni,
                "kaynaklar": st["kaynak_durumlari"], "sayaclar": st.get("sayaclar"), "ciktilar": _ciktilar(is_dir),
                "uyarilar": uyarilar, "durum": durum, "indirme_sonuclari": indirme_sonuclari,
                "kayitlar": kayitlar, "sonuc": sonuc, "eski_csv": st.get("eski_csv"),
                "kimlik_senkron": st.get("kimlik_senkron"), "grind": st.get("grind")}
    finally:
        try:
            (is_dir / ".kilit").unlink()
        except OSError:
            pass


# --------------------------------------------------------------------------- iş yükleme / indir / devam / onay

def _job_coz(job, ay: Ayarlar) -> Path:
    p = Path(str(job))
    if p.is_dir():
        return p
    p2 = Path(ay.kaynak_dir) / "isler" / str(job)
    if p2.is_dir():
        return p2
    raise FileNotFoundError(f"iş bulunamadı: {job}")


def _is_yukle(is_dir: Path) -> tuple[dict, list[Kayit]]:
    st = json_oku(is_dir / "is.json")
    if not isinstance(st, dict):
        raise ValueError(f"is.json okunamadı: {is_dir}")
    kayitlar = jsonl_oku(is_dir / "sonuclar.jsonl")
    return st, kayitlar


def _ayarlar_is(st: dict, ayarlar: Ayarlar | None) -> Ayarlar:
    if ayarlar is not None:
        return ayarlar
    kayitli = st.get("ayarlar") or {}
    kw = {}
    if kayitli.get("gelen_dir"):
        kw["gelen_dir"] = kayitli["gelen_dir"]
    if kayitli.get("kaynak_dir"):
        kw["kaynak_dir"] = kayitli["kaynak_dir"]
    return ayarlari_yukle(**kw)


def indir_job(job, *, kayit_id=None, indirme_limiti=None, kisisel_dahil=None, ayarlar: Ayarlar | None = None,
              indirici: GuvenliIndirici | None = None, uyku=time.sleep, kimlik_zorunlu: bool = False,
              url_denetci=None, acici=None) -> dict:
    """Tamamlanmış/yarım işteki kayıtları (kalanları) indirir ve raporları yeniler."""
    ay0 = ayarlar or ayarlari_yukle()
    is_dir = _job_coz(job, ay0)
    if (is_dir / ".kilit").exists():
        raise RuntimeError(f"iş kilitli/sürüyor: {is_dir}")
    st, kayitlar = _is_yukle(is_dir)
    ay = _ayarlar_is(st, ayarlar)
    prm = st.get("parametreler") or {}
    kd = bool(prm.get("kisisel_dahil", True)) if kisisel_dahil is None else bool(kisisel_dahil)
    lim = indirme_limiti if indirme_limiti is not None else prm.get("indirme_limiti", 10)
    indirme_sonuclari: list[dict] = json_oku(is_dir / "indirilenler.json", []) or []
    if not isinstance(indirme_sonuclari, list):
        indirme_sonuclari = []
    if indirici is None:
        indirici = GuvenliIndirici(ay, gelen_dir=ay.gelen_dir,
                                   ham_dir=(is_dir / "ham" if prm.get("ham_sakla") else None),
                                   kisisel_dahil=kd, uyku=uyku,
                                   kimlik_zorunlu=bool(kimlik_zorunlu or prm.get("kimlik_zorunlu")),
                                   url_denetci=url_denetci, acici=acici)
    basarili, denenen = 0, 0
    # Otomatik devamda zaten sonuçlanmış kayıtlar yeniden denenmez (403/elle, kopya, aday yok/planlandi);
    # yalnız hiç denenmemiş veya geçici nedenle "basarisiz" kalanlar denenir. kayit_id verilirse zorlanır.
    atlanacak = ("dogrulandi", "mevcut", "kopya", "elle", "planlandi")
    for k in kayitlar:
        if kayit_id and k.id != kayit_id:
            continue
        if lim and int(lim) > 0 and basarili >= int(lim):
            break
        if not kayit_id and (k.dosya or k.durum in atlanacak):
            continue
        izin, _neden = politika.indirilebilir_mi(k, kd)
        if not izin:
            continue
        res = indirici.indir_kayit(k)
        denenen += 1
        res = {"id": k.id, "baslik": k.baslik, **res, "zaman": simdi_iso()}
        k.durum = res.get("durum")
        if k.durum in ("dogrulandi", "mevcut"):
            k.dosya = _dosya_alani(k, res)
            basarili += 1
            if not k.notlar:
                k.notlar = res.get("not") or ""
        _sonuc_koy(indirme_sonuclari, res)
    st.setdefault("asamalar", {})
    st["asamalar"]["indirme"] = f"bitti ({denenen} deneme, {basarili} başarılı)"
    st["durum"] = "bitti"
    durum = _raporlari_yaz(is_dir, st, kayitlar, indirme_sonuclari)
    return {"tamam": True, "job_id": st.get("job_id") or is_dir.name, "is_dir": str(is_dir),
            "denenen": denenen, "basarili": basarili, "indirme_sonuclari": indirme_sonuclari,
            "durum": durum, "sayaclar": st.get("sayaclar")}


def devam(job, **kw) -> dict:
    """Yarım kalan işi sürdürür (indirilemeyen/henüz indirilmemiş kayıtlar)."""
    return indir_job(job, **kw)


def onayla(job, kayit_id: str, kosul: str, not_: str, kanit_url: str | None = None, *, indir: bool = False,
           ayarlar: Ayarlar | None = None, uyku=time.sleep, indir_kw: dict | None = None) -> dict:
    """İnsan onayı: belirsiz → kisisel/acik/reddet. Gerekçe zorunlu; acik için kanıt URL'si zorunlu."""
    ay0 = ayarlar or ayarlari_yukle()
    is_dir = _job_coz(job, ay0)
    st, kayitlar = _is_yukle(is_dir)
    ay = _ayarlar_is(st, ayarlar)
    hedef = next((k for k in kayitlar if k.id == kayit_id), None)
    if hedef is None:
        raise ValueError(f"kayıt bulunamadı: {kayit_id}")
    yeni = politika.onay_uygula(hedef, kosul, not_, kanit_url)
    idx = kayitlar.index(hedef)
    kayitlar[idx] = yeni
    # onay günlüğü
    gunluk = is_dir / "onay_notlari.jsonl"
    eski = []
    if gunluk.is_file():
        for satir in gunluk.read_text(encoding="utf-8").splitlines():
            try:
                eski.append(json.loads(satir))
            except ValueError:
                pass
    eski.append({"id": kayit_id, "eski_kosul": hedef.kosul, "yeni_kosul": yeni.kosul, "not": not_,
                 "kanit_url": kanit_url, "zaman": simdi_iso()})
    jsonl_yaz(gunluk, eski)
    indirme_sonuclari: list[dict] = json_oku(is_dir / "indirilenler.json", []) or []
    if not isinstance(indirme_sonuclari, list):
        indirme_sonuclari = []
    _raporlari_yaz(is_dir, st, kayitlar, indirme_sonuclari)
    sonuc = {"tamam": True, "id": kayit_id, "kosul": yeni.kosul, "hukuki_durum": yeni.hukuki_durum,
             "is_dir": str(is_dir), "indirme": None}
    if indir:
        # Onaylanan tek kayıt için kisisel_dahil zorlanır: --yalniz-acik işinde bile insan onayı iner.
        ek = {"uyku": uyku, "ayarlar": ay, "kisisel_dahil": True}
        ek.update(indir_kw or {})
        sonuc["indirme"] = indir_job(is_dir, kayit_id=kayit_id, **ek)
    return sonuc


def rapor(job, *, ayarlar: Ayarlar | None = None) -> dict:
    """Rapor dosyalarını (rapor.md, durum.json, CSV, kuyruk) mevcut durumdan yeniden üretir."""
    ay0 = ayarlar or ayarlari_yukle()
    is_dir = _job_coz(job, ay0)
    st, kayitlar = _is_yukle(is_dir)
    indirme_sonuclari: list[dict] = json_oku(is_dir / "indirilenler.json", []) or []
    if not isinstance(indirme_sonuclari, list):
        indirme_sonuclari = []
    durum = _raporlari_yaz(is_dir, st, kayitlar, indirme_sonuclari)
    return {"tamam": True, "job_id": st.get("job_id") or is_dir.name, "is_dir": str(is_dir), "durum": durum,
            "sayaclar": st.get("sayaclar")}


def kaynaklar_bilgisi(ayarlar: Ayarlar | None = None) -> dict:
    ay = ayarlar or ayarlari_yukle()
    kota: list[dict] = []
    yol = ay.onbellek_yolu()
    if yol.is_file():
        try:
            onb = Onbellek(yol)
            kota = onb.kota_oku()
            onb.kapat()
        except Exception:
            kota = []
    return {"kaynaklar": adp.adaptor_listesi(), "kota": kota, "ayarlar": ay.genel_bakis()}


def temizle(*, gelen_dir=None, eski_gun: int = 7, ayarlar: Ayarlar | None = None,
            isleri_sil: bool = False) -> dict:
    """Sahipsiz .part artıklarını (ve istenirse eski iş klasörlerini) temizler; kabul dosyalarına dokunmaz."""
    ay = ayarlar or ayarlari_yukle()
    gd = Path(gelen_dir or ay.gelen_dir)
    esik = time.time() - max(0, int(eski_gun)) * 86400
    part, isler = 0, 0
    if gd.is_dir():
        for p in gd.glob("*.part"):
            try:
                if p.stat().st_mtime <= esik:
                    p.unlink()
                    part += 1
            except OSError:
                pass
    if isleri_sil and Path(ay.kaynak_dir, "isler").is_dir():
        for d in Path(ay.kaynak_dir, "isler").iterdir():
            if not d.is_dir() or (d / ".kilit").exists():
                continue
            try:
                if d.stat().st_mtime <= esik:
                    shutil.rmtree(d)
                    isler += 1
            except OSError:
                pass
    return {"part_silinen": part, "is_silinen": isler}

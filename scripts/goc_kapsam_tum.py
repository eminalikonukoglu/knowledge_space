#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""KOVAN — "Her Şeyi Çek" veri göçü yardımcısı (Dalga C, kapsam=tum).

Üç peteği (`aero-control`, `gizli-latent-iletisim`, `difuzyon-modelleri`) sırayla
tam kapsam (lisans etiketi bilgi amaçlı — D27/D28) için işler:

  1. grind        kovan_grind.py --space <p> --once --stages convert,vector,graph,norm,cards,pack --stage-timeout N
  2. pack         space_pack.py <p>
  3. korpus       korpus_paketi.py --space <p> --kapsam tum
  4. tasinabilir  tasinabilir_paket.py --kaynak <p> --hedef <hedef> --kapsam tum --runtime <cpu|cuda> --dogrula

Her adım süre + rc ile loglanır (varsayılan log: <runtime>/outputs/logs/goc_kapsam_tum.log
+ konsol). Bir adım hata verirse (rc != 0) betik DURUR, kalan adımlar/petekler ATLANDI
olarak raporlanır ve çıkış kodu 1 olur.

Kullanım:
  python scripts/goc_kapsam_tum.py --dry-run                   # yalnız komutları yazdır (hiçbir şey çalıştırmaz)
  python scripts/goc_kapsam_tum.py                             # 3 petek, tüm adımlar (gerçek göç: önce _bak yedeği!)
  python scripts/goc_kapsam_tum.py --petek aero-control        # tek petek
  python scripts/goc_kapsam_tum.py --petek aero-control --petek difuzyon-modelleri
  python scripts/goc_kapsam_tum.py --atla tasinabilir,korpus   # adım atla: grind,pack,korpus,tasinabilir
  python scripts/goc_kapsam_tum.py --stage-timeout 28800       # kovan_grind aşama zaman aşımı (sn; varsayılan 10800)
  python scripts/goc_kapsam_tum.py --runtime cuda --uzerine-yaz --log <yol>

Yollar: petek kökü `kovan_paths.space_root(<ad>)` ile bulunur (KOVAN_SPACES_DIR /
KOVAN_SPACE ile başka dizin gösterilebilir); sabit makine yolu yoktur. Taşınabilir paket
hedefi: <peteklerin üst dizini>/tasinabilir/<petek>-tum-<YYYYMMDD> (`--tasinabilir-dir`
veya `--tarih` ile değişir).

Not: Adım komutları A1–A4 sözleşmelerine göre yazıldı (`--kapsam tum`, `space_pack.py <p>`,
`kovan_grind.py --stages ...`). Gerçek koşu öncesi `--dry-run` çıktısını `--help` ile karşılaştırın.
"""
from __future__ import annotations

import argparse
import re
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

SCRIPT_DIZINI = Path(__file__).resolve().parent
if str(SCRIPT_DIZINI) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIZINI))
import kovan_paths as kp  # noqa: E402

VARSAYILAN_PETEKLER = ("aero-control", "gizli-latent-iletisim", "difuzyon-modelleri")

#: kovan_grind'e verilecek aşamalar (sıra önemli: convert → vector → graph → norm → cards → pack)
GRIND_ASAMALARI = "convert,vector,graph,norm,cards,pack"

#: Adım kimlikleri (sırayla) ve `--atla` takma adları
ADIMLAR = ("grind", "pack", "korpus", "tasinabilir")
ADIM_ETIKET = {
    "grind": "kovan_grind --once --stages ...",
    "pack": "space_pack",
    "korpus": "korpus_paketi --kapsam tum",
    "tasinabilir": "tasinabilir_paket --kapsam tum",
}
_ADIM_ESLEME = {
    "grind": "grind", "kovan_grind": "grind", "ogut": "grind", "ogutme": "grind",
    "pack": "pack", "space_pack": "pack",
    "korpus": "korpus", "korpus_paketi": "korpus", "korpus-paketi": "korpus",
    "tasinabilir": "tasinabilir", "tasinabilir_paket": "tasinabilir",
    "tasinabilir-paket": "tasinabilir",
}


def _simdi() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _sure_metni(sn: float) -> str:
    return f"{sn:.1f}s"


class Gunluk:
    """Konsol + (isteğe bağlı) dosya günlüğü. dry-run'da dosyaya yazmaz."""

    def __init__(self, yol=None, sessiz=False):
        self.yol = Path(yol) if yol else None
        self.sessiz = sessiz

    def yaz(self, mesaj: str) -> None:
        satir = f"[{_simdi()}] {mesaj}"
        if not self.sessiz:
            print(satir, flush=True)
        if self.yol is not None:
            try:
                self.yol.parent.mkdir(parents=True, exist_ok=True)
                with open(self.yol, "a", encoding="utf-8") as f:
                    f.write(satir + "\n")
            except OSError as e:  # log yazılamazsa akış bozulmasın
                print(f"[uyarı] log yazılamadı ({self.yol}): {e}", file=sys.stderr, flush=True)


def _komut(komut_listesi) -> str:
    return subprocess.list2cmdline([str(x) for x in komut_listesi])


def adim_komutu(adim: str, space: Path, ctx: dict) -> list:
    """Bir adımın komut listesini (argv) üretir. Yan etki yoktur."""
    python = ctx["python"]
    scripts = ctx["scripts_dir"]
    if adim == "grind":
        return [python, str(scripts / "kovan_grind.py"),
                "--space", str(space), "--once",
                "--stages", GRIND_ASAMALARI,
                "--stage-timeout", str(ctx["stage_timeout"])]
    if adim == "pack":
        return [python, str(scripts / "space_pack.py"), str(space)]
    if adim == "korpus":
        return [python, str(scripts / "korpus_paketi.py"),
                "--space", str(space), "--kapsam", "tum"]
    if adim == "tasinabilir":
        hedef = ctx["tasinabilir_dir"] / f"{space.name}-tum-{ctx['tarih']}"
        cmd = [python, str(scripts / "tasinabilir_paket.py"),
               "--kaynak", str(space), "--hedef", str(hedef),
               "--kapsam", "tum", "--runtime", ctx["runtime"], "--dogrula"]
        if ctx["uzerine_yaz"]:
            cmd.append("--uzerine-yaz")
        return cmd
    raise ValueError(f"bilinmeyen adım: {adim}")


def atlanan_adimlari_coz(metin: str, hata_fn) -> set:
    atlanan = set()
    for parca in re.split(r"[,\s;]+", metin or ""):
        p = parca.strip().lower()
        if not p:
            continue
        if p not in _ADIM_ESLEME:
            hata_fn(f"bilinmeyen adım {parca!r}; geçerli: {', '.join(ADIMLAR)}")
        atlanan.add(_ADIM_ESLEME[p])
    return atlanan


def petekleri_coz(adlar) -> list:
    """Ad listesini tekrarsız sırayla döndürür; boşsa varsayılan 3 petek."""
    kaynak = list(adlar) if adlar else list(VARSAYILAN_PETEKLER)
    out, gorulen = [], set()
    for ad in kaynak:
        s = str(ad or "").strip()
        if not s or s in gorulen:
            continue
        gorulen.add(s)
        out.append(s)
    return out


def arguman_ayristirici() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        prog="goc_kapsam_tum.py",
        description=("KOVAN 'Her Şeyi Çek' veri göçü: 3 petekte sırayla kovan_grind (--stages) → "
                     "space_pack → korpus_paketi --kapsam tum → tasinabilir_paket --kapsam tum. "
                     "Her adım süre/rc ile loglanır; hata halinde durur."),
        epilog=(f"Varsayılan petekler: {', '.join(VARSAYILAN_PETEKLER)}. "
                "Gerçek koşudan önce tam yedek (_bak) alın ve --dry-run çıktısını doğrulayın."),
    )
    ap.add_argument("--dry-run", action="store_true",
                    help="komutları yazdır; hiçbir şeyi çalıştırma ve (varsayılan) log dosyasına yazma")
    ap.add_argument("--petek", action="append", default=[], metavar="AD",
                    help="işlenecek petek adı (tekrarlanabilir; boşsa 3 varsayılan petek)")
    ap.add_argument("--atla", default="", metavar="ADIM,...",
                    help="atlanacak adımlar (virgülle): grind, pack, korpus, tasinabilir")
    ap.add_argument("--stage-timeout", type=int, default=10800, metavar="SN",
                    help="kovan_grind --stage-timeout değeri (sn; varsayılan 10800 = 3 saat)")
    ap.add_argument("--runtime", choices=("cpu", "cuda"), default="cpu",
                    help="tasinabilir_paket --runtime (varsayılan cpu)")
    ap.add_argument("--tasinabilir-dir", default=None, metavar="DIR",
                    help="taşınabilir paket kökü (varsayılan: <peteklerin üst dizini>/tasinabilir)")
    ap.add_argument("--tarih", default=None, metavar="YYYYMMDD",
                    help="taşınabilir paket hedef adındaki tarih (varsayılan: bugün)")
    ap.add_argument("--uzerine-yaz", action="store_true",
                    help="tasinabilir_paket'e --uzerine-yaz ekle (hedef doluysa üzerine yaz)")
    ap.add_argument("--log", default=None, metavar="YOL",
                    help="log dosyası (varsayılan: <runtime>/outputs/logs/goc_kapsam_tum.log; dry-run'da kapalı)")
    ap.add_argument("--sessiz", action="store_true", help="konsola yazma (yalnız log dosyası)")
    return ap


def main(argv=None) -> int:
    ap = arguman_ayristirici()
    args = ap.parse_args(argv)

    atlanan = atlanan_adimlari_coz(args.atla, ap.error)
    adimlar = [a for a in ADIMLAR if a not in atlanan]
    if not adimlar:
        ap.error("tüm adımlar --atla ile atlandı; yapılacak iş yok")
    if args.stage_timeout <= 0:
        ap.error("--stage-timeout pozitif olmalı")

    petekler = petekleri_coz(args.petek)
    tarih = (args.tarih or datetime.now().strftime("%Y%m%d")).strip()
    if not re.fullmatch(r"\d{8}", tarih):
        ap.error("--tarih YYYYMMDD biçiminde olmalı")

    if args.tasinabilir_dir:
        tasinabilir_dir = Path(args.tasinabilir_dir).expanduser()
    else:
        try:
            tasinabilir_dir = kp.spaces_dir().resolve().parent / "tasinabilir"
        except OSError:
            tasinabilir_dir = kp.spaces_dir().parent / "tasinabilir"

    if args.log:
        log_yolu = Path(args.log).expanduser()
    elif args.dry_run:
        log_yolu = None
    else:
        log_yolu = kp.RUNTIME_ROOT / "outputs" / "logs" / "goc_kapsam_tum.log"

    log = Gunluk(log_yolu, sessiz=args.sessiz)
    ctx = {
        "python": sys.executable,
        "scripts_dir": SCRIPT_DIZINI,
        "runtime_root": kp.RUNTIME_ROOT,
        "stage_timeout": int(args.stage_timeout),
        "runtime": args.runtime,
        "tasinabilir_dir": tasinabilir_dir,
        "tarih": tarih,
        "uzerine_yaz": bool(args.uzerine_yaz),
    }

    petek_yollari = [(ad, kp.space_root(ad)) for ad in petekler]
    mod = "DRY-RUN" if args.dry_run else "GERÇEK"
    log.yaz(f"KOVAN 'Her Şeyi Çek' veri göçü [{mod}] — petekler: {', '.join(petekler)} | "
            f"adımlar: {', '.join(adimlar)}" + (f" | atlanan: {', '.join(sorted(atlanan))}" if atlanan else ""))
    log.yaz(f"python={ctx['python']} | scripts={ctx['scripts_dir']} | runtime={ctx['runtime_root']} | "
            f"tasinabilir_dir={tasinabilir_dir} | tarih={tarih}" + (" | log dosyası yazılmaz" if log_yolu is None else ""))
    if args.dry_run:
        log.yaz("DRY-RUN: hiçbir komut çalıştırılmaz, hiçbir dosya/dizin oluşturulmaz (komutlar aşağıda).")

    toplam_adim = len(petek_yollari) * len(adimlar)
    sayac = 0
    baslangic = time.monotonic()
    hata = None

    for ad, space in petek_yollari:
        if not space.is_dir():
            mesaj = f"petek klasörü yok: {ad!r} -> {space}"
            if args.dry_run:
                log.yaz(f"UYARI (dry-run): {mesaj}")
            else:
                log.yaz(f"HATA: {mesaj}")
                hata = ("petek-yok", ad, "", mesaj)
                break
        for adim in adimlar:
            sayac += 1
            cmd = adim_komutu(adim, space, ctx)
            etiket = f"[{ad}] [{sayac}/{toplam_adim}] {adim} ({ADIM_ETIKET[adim]})"
            if args.dry_run:
                log.yaz(f"DRY-RUN {etiket} cwd={ctx['runtime_root']} :: {_komut(cmd)}")
                continue
            log.yaz(f"BASLAR {etiket} cwd={ctx['runtime_root']} :: {_komut(cmd)}")
            t0 = time.monotonic()
            baslatilamadi = None
            try:
                sonuc = subprocess.run([str(x) for x in cmd], cwd=str(ctx["runtime_root"]))
                rc = int(sonuc.returncode)
            except OSError as e:
                rc = 127
                baslatilamadi = f"{type(e).__name__}: {e}"
            sure = time.monotonic() - t0
            if rc != 0:
                ek = f" ({baslatilamadi})" if baslatilamadi else ""
                log.yaz(f"HATA {etiket} rc={rc} sure={_sure_metni(sure)}{ek} — DURDURULDU")
                hata = ("adim", ad, adim, f"rc={rc}")
                break
            log.yaz(f"OK {etiket} rc={rc} sure={_sure_metni(sure)}")
        if hata:
            break

    toplam_sure = time.monotonic() - baslangic
    if hata:
        log.yaz(f"DURDU: {hata[3]} ({hata[1] or '-'} / {hata[2] or 'ön kontrol'}) — "
                f"tamamlanan {sayac if not args.dry_run else 0}/{toplam_adim} adım, sure={_sure_metni(toplam_sure)}")
        return 1
    if args.dry_run:
        log.yaz(f"DRY-RUN bitti: {len(petek_yollari)} petek × {len(adimlar)} adım = {toplam_adim} komut listelendi "
                f"(çalıştırılmadı), sure={_sure_metni(toplam_sure)}")
        return 0
    log.yaz(f"BITTI: {len(petek_yollari)} petek, {toplam_adim} adım başarılı (rc=0), toplam sure={_sure_metni(toplam_sure)}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print("KESİLDİ (Ctrl+C)", file=sys.stderr)
        sys.exit(130)

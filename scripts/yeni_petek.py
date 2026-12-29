"""KOVAN — yeni petek (bilgi alanı) iskeleti üretici.

templates/ şablonlarını kopyalayıp <kök>/<petek>/ altına açar:
  config.yaml, ontology.yaml, persona.md, manifest.yaml, eval/questions.yaml

Kullanım:
  py yeni_petek.py <petek-ismi> [--kok <petekler-dizini>]
Varsayılan --kok: kovan_paths.SPACES_DIR (KOVAN_SPACES_DIR veya <runtime>/spaces).
Örnek:
  py yeni_petek.py robotik-manipülasyon
"""
import argparse, json, re, shutil, sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import kovan_paths as kp

TEMPLATES = kp.RUNTIME_ROOT / "templates"

def olustur(isim, kok, baslik=None):
    """<kok>/<isim> peteğini açar ve yolunu döndürür; varsa FileExistsError.

    `baslik` verilirse config.yaml'a slug + başlık yazılır, boş kimlikler.json ve inbox/ açılır
    (Collecting'in yeni araştırması: lisans filtresi ilk eserden itibaren geçerli olsun).
    """
    dst = Path(kok) / isim
    dst.mkdir(parents=True)
    for sub in ("sources/raw/rejected", "cleaned", "index/vector", "index/lightrag", "inbox",
                "outputs/logs", "outputs/testler", "outputs/raporlar", "eval"):
        (dst / sub).mkdir(parents=True, exist_ok=True)
    kopyalar = [
        ("config.template.yaml", dst / "config.yaml"),
        ("ontology.template.yaml", dst / "ontology.yaml"),
        ("persona.template.md", dst / "persona.md"),
        ("manifest.template.yaml", dst / "manifest.yaml"),
        ("questions.template.yaml", dst / "eval" / "questions.yaml"),
    ]
    for src_name, dst_path in kopyalar:
        src = TEMPLATES / src_name
        if src.exists():
            shutil.copy(src, dst_path)
        else:
            print(f"UYARI: şablon yok {src_name}")
    if baslik:
        cfg = dst / "config.yaml"
        satirlar = cfg.read_text(encoding="utf-8").splitlines() if cfg.exists() else []
        satirlar = [ln for ln in satirlar if not re.match(r"(slug|title)\s*:", ln)]
        satirlar += [f"slug: {isim}", "title: " + json.dumps(str(baslik), ensure_ascii=False)]
        cfg.write_text("\n".join(satirlar) + "\n", encoding="utf-8")
        (dst / "kimlikler.json").write_text(json.dumps(
            {"surum": 1, "uretildi": datetime.now().isoformat(timespec="seconds"), "eserler": {}, "ayrilan": {}},
            ensure_ascii=False, indent=1), encoding="utf-8")
        # şablon soruları/personası başka konuya ait: sınav yok, tarafsız persona
        (dst / "eval" / "questions.yaml").unlink(missing_ok=True)
        (dst / "persona.md").write_text(
            f"# Persona — {isim}\n\nSen \"{baslik}\" konusunun uzmanısın. Yalnızca sana sağlanan bilgi uzayındaki "
            "kaynaklara dayanarak konuşursun.\n\n- Kapsam dışındaki sorulara \"Bu, bilgi uzayımın kapsamı dışında\" de.\n"
            "- Her önemli iddiaya kaynak ekle; kaynaklarda olmayan sayı, sonuç veya atıf uydurma.\n"
            "- Türkçe, sade ve teknik olarak titiz yaz.\n", encoding="utf-8")
    return dst


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("isim", help="petek adı (klasör adı olur; boşluk yerine tire)")
    ap.add_argument("--kok", default=str(kp.SPACES_DIR), help="peteklerin yaşadığı kök dizin")
    args = ap.parse_args()
    isim = args.isim.strip().lower().replace(" ", "-")
    try:
        dst = olustur(isim, args.kok)
    except FileExistsError:
        raise SystemExit(f"zaten var: {Path(args.kok) / isim}")
    print(f"petek hazır: {dst}")
    print("sonraki adımlar: config.yaml'ı doldur → ontology.yaml'a alan şemasını yaz →"
          " pdf_bul_ve_indir ile korpus topla")

if __name__ == "__main__":
    main()

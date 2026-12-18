"""KOVAN — yeni petek (bilgi alanı) iskeleti üretici.

templates/ şablonlarını kopyalayıp <kök>/<petek>/ altına açar:
  config.yaml, ontology.yaml, persona.md, manifest.yaml, eval/questions.yaml

Kullanım:
  py yeni_petek.py <petek-ismi> [--kok D:/kovan/spaces]
Örnek:
  py yeni_petek.py robotik-manipülasyon
"""
import argparse, shutil
from pathlib import Path

HERE = Path(__file__).resolve().parent
TEMPLATES = HERE.parent / "templates"

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("isim", help="petek adı (klasör adı olur; boşluk yerine tire)")
    ap.add_argument("--kok", default="D:/kovan/spaces", help="peteklerin yaşadığı kök dizin")
    args = ap.parse_args()
    isim = args.isim.strip().lower().replace(" ", "-")
    kok = Path(args.kok)
    dst = kok / isim
    if dst.exists():
        raise SystemExit(f"zaten var: {dst}")
    dst.mkdir(parents=True)
    for sub in ("sources/raw/rejected", "cleaned", "index/vector", "index/lightrag",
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
    print(f"petek hazır: {dst}")
    print("sonraki adımlar: config.yaml'ı doldur → ontology.yaml'a alan şemasını yaz →"
          " pdf_bul_ve_indir ile korpus topla")

if __name__ == "__main__":
    main()

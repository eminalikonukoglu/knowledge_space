# -*- coding: utf-8 -*-
"""KOVAN petek senkronu: kimlikler.json (yalnız boş alan doldurma, yedekli) + manifest önerisi."""
from __future__ import annotations

import json
import shutil
import tempfile
from datetime import datetime
from pathlib import Path

import kaynak_veri as kv


def kimlik_senkron(petek: Path | str, kuyruk_satirlari: list[dict], yedek: bool = True) -> dict:
    """sha256 eşleşmesiyle kimlikler.json'daki boş alanları doldurur; kararları ezmez.

    - `kullanim` boşsa `kosul` yazılır; `kaynak_adresi` boşsa `url_kaynak` yazılır.
    - Eşleşmeyen / kimlikler.json olmayan petekte hiçbir şey yazılmaz.
    """
    petek = Path(petek)
    kim = petek / "kimlikler.json"
    ozet = {"tamam": True, "petek": str(petek), "guncellenen": 0, "eslesmeyen": 0, "atlanan": 0,
            "yedek": None, "neden": None}
    if not kim.is_file():
        ozet.update({"tamam": False, "neden": "kimlikler.json yok (filtresiz petek korunur)"})
        return ozet
    try:
        d = json.loads(kim.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        ozet.update({"tamam": False, "neden": f"kimlikler.json okunamadı: {e}"})
        return ozet
    eserler = d.get("eserler") if isinstance(d, dict) else None
    if not isinstance(eserler, dict):
        ozet.update({"tamam": False, "neden": "kimlikler.json 'eserler' sözlüğü yok"})
        return ozet
    sha_haritasi = {}
    for slug, e in eserler.items():
        if isinstance(e, dict) and e.get("sha256"):
            sha_haritasi[str(e["sha256"]).lower()] = slug
    degisti = False
    for s in kuyruk_satirlari or []:
        sha = str(s.get("sha256") or "").lower()
        if not sha:
            continue
        slug = sha_haritasi.get(sha)
        if not slug:
            ozet["eslesmeyen"] += 1
            continue
        e = eserler.get(slug)
        if not isinstance(e, dict):
            ozet["eslesmeyen"] += 1
            continue
        yerel = 0
        if not e.get("kullanim") and s.get("kosul") in ("acik", "kisisel", "belirsiz"):
            e["kullanim"] = s.get("kosul")
            yerel += 1
        if not e.get("kaynak_adresi") and s.get("url_kaynak"):
            e["kaynak_adresi"] = s.get("url_kaynak")
            yerel += 1
        if not e.get("baslik") and s.get("baslik"):
            e["baslik"] = s.get("baslik")
            yerel += 1
        if not e.get("yil") and s.get("yil"):
            e["yil"] = s.get("yil")
            yerel += 1
        if yerel:
            ozet["guncellenen"] += 1
            degisti = True
        else:
            ozet["atlanan"] += 1
    if not degisti:
        return ozet
    if yedek:
        yedek_yol = kim.with_name(f"kimlikler.json.bak-{datetime.now().strftime('%Y%m%d-%H%M%S')}")
        try:
            shutil.copy2(kim, yedek_yol)
            ozet["yedek"] = str(yedek_yol)
        except OSError:
            pass
    fd, gec = tempfile.mkstemp(prefix=kim.name + ".", suffix=".tmp", dir=str(kim.parent))
    try:
        with open(fd, "w", encoding="utf-8", newline="\n") as f:
            json.dump(d, f, ensure_ascii=False, indent=1)
            f.write("\n")
        try:
            kv.replace_dayanikli(gec, kim)
        except Exception:
            import os
            os.replace(gec, kim)
    except BaseException:
        try:
            Path(gec).unlink()
        except OSError:
            pass
        raise
    return ozet


def manifest_onerisi(kuyruk_satirlari: list[dict]) -> str:
    """manifest.yaml için append-only öneri metni (mevcut dosya otomatik değiştirilmez)."""
    L = ["# KOVAN manifest önerisi (kaynak toplama) — mevcut manifest.yaml'a elle ekleyin",
         "# güven: 1-5 (5 = alanın temel eseri; puanı kullanıcı belirler)", ""]
    for s in kuyruk_satirlari or []:
        if (s.get("durum") or "") not in ("dogrulandi", "mevcut"):
            continue
        if not s.get("dosya_adi"):
            continue
        baslik = str(s.get("baslik") or "").replace('"', "'")
        yazar = ", ".join((s.get("yazarlar") or [])[:4]).replace('"', "'")
        notlar = f"kaynak toplama; lisans={s.get('lisans') or 'belirtilmemiş'}; kosul={s.get('kosul')}; job={s.get('job_id')}"
        L += [f'- file: "{s.get("dosya_adi")}"', f'  title: "{baslik}"', f'  author: "{yazar}"',
              f'  year: {s.get("yil") if s.get("yil") else "null"}', f'  type: {s.get("tur") or "other"}',
              f'  language: {s.get("dil") or "null"}', "  trust: 3", f'  notes: "{notlar}"', ""]
    return "\n".join(L) + "\n"

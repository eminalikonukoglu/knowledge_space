# -*- coding: utf-8 -*-
"""KOVAN — Kaynak toplama paketi (v1.0).

Plan: docs/kaynak_toplama_entegrasyon_plani.md
Rehber: docs/kaynak_toplama.md

Yalnız YASAL kaynaklar: açık API'ler, açık erişim, kamu malı, açık metadata.
Gölge/korsan kütüphaneler, bot doğrulama aşma, hesap paylaşımı ve DRM kaldırma YOKTUR;
bu tür alan adları kara_liste.py ile engellenir.

Paket düzeni:
  ayarlar.py    ortam/ayar çözümü, maskeleme
  kara_liste.py yasak alan adı desenleri
  http.py       certifi TLS, host kapısı, retry, önbellek, kota sayacı
  kayit.py      Sorgu/Kayit veri sınıfları, normalizasyon, slug/id
  adaptorler/   kaynak başına adaptörler + kayıt defteri
  esle.py       tekilleştirme, birleştirme, ilişki, sıralama
  politika.py   lisans → kosul / hukuki_durum, onay
  jats.py       JATS / TEI XML → Markdown (güvenli ayrıştırma)
  indir.py      güvenli indirme, .part, doğrulama, _red, kopya
  rapor.py      rapor.md, durum.json, sonuclar.csv
  kuyruk.py     kaynak_kuyrugu.jsonl, eski CSV export
  entegrasyon.py gelen/ teslim, kimlikler.json senkron önerisi
  akis.py       ara/topla/indir/devam/onayla akışı
  toplu.py      toplu ithalat (DOI/arXiv/URL listesi, BibTeX/RIS/CSV, tek URL, yerel klasör)
  mcp_araclari.py ajan araçları (JSON)

D27 (29 Ara 2026): lisans/koşul etiketi bilgi amaçlıdır; indirme/işleme engeli değildir. Tek engel
kara liste (politika_disi) ve güvenlik denetimidir. Varsayılan kaynaklar = tüm yasal adaptörler (21).
"""
from __future__ import annotations

import sys
from pathlib import Path

# scripts/ dizinini içe aktarma yoluna ekle (kaynak_veri, kovan_paths, kimlik için)
_SCRIPTS = str(Path(__file__).resolve().parents[1])
if _SCRIPTS not in sys.path:
    sys.path.insert(0, _SCRIPTS)

SURUM = "1.0.0"
SURUM_ADI = "KOVAN-kaynak-toplama/1.0"

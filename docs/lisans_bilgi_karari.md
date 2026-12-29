# KOVAN — Lisans Etiketi Bilgi Amaçlıdır (Karar D27)

Tarih: 2026-12-29 · Karar: **D27** ("Her Şeyi Çek" güncellemesi) · Plan:
`knowledge_space/analiz_5ajan/GUNCELLEME_PLANI_5AJAN_2026-12-29.md` §2–§3

## Karar (tek cümle)

`kosul`, `kullanim`, `hukuki_durum`, `lisans.*` alanları **yalnız rapor/arayüz etiketidir**; hiçbir
aşamada (indirme, doğrulama, convert, vektör, graf, kart, paket, korpus, cevap) engel değildir.

## Ne değişti?

| Katman | Önce (29 Ara 2026 öncesi) | Sonra (varsayılan) |
|---|---|---|
| Kaynak motoru (`kaynak_toplama/politika.py`, `akis.py`) | `belirsiz` hiç inmez; `kisisel` yalnız açık onayla iner | `politika_disi` (kara liste) dışında **her aday iner**; lisans etiketi yazılmaya devam eder |
| Graf / kart (`batch_extract.py`, `graf_norm.py`, `build_fact_cards.py`) | `KAYNAK_DISI_KULLANIMLAR` (`kisisel`, `belirsiz`) graf/kart dışı (H18) | Varsayılan küme **boş** → 334/334 eser graf+kart |
| Paket / korpus / gezgin (`space_pack.py`, `korpus_paketi.py`, `tasinabilir_paket.py`, `space_explore.py`) | Yalnız `kullanim == "acik"` eserler (128/334) | Kapsam **`tum`** (334/334); `acik` isteğe bağlı filtre |
| Cevap hattı (`ask_kovan.py`, `hybrid_ask.py`, `cevap_servisi.py`) | `KULLANIM_DISI` (`kisisel`, `belirsiz`) cevapta yok (212/334) | Filtre **boş** → 334/334 |
| Collecting (`toplama.py`) | Zaten lisanstan bağımsız indiriyordu | Değişmedi; `kullanim` etiketi bilgi olarak yazılmaya devam eder |

Kapsam kararı artık `kullanim` etiketinden değil **`kapsam` parametresinden** gelir
(`tum` | `acik`; S-3). `kimlikler.json` içindeki `kullanim` alanı bilgi etiketidir;
`kimlik_uret.py --kosul-tablosu` yalnız etiketi günceller.

## Eski davranışı geri getiren bayraklar (isteğe bağlı)

| Bayrak | Etki |
|---|---|
| `kaynak_topla.py ... --yalniz-acik` | Eski lisans kapısı: yalnız `acik`/`kisisel` iner, `belirsiz` inmez |
| `--kapsam acik` (`space_pack.py`, `korpus_paketi.py`, `tasinabilir_paket.py`, `space_explore.py`) | Yalnız `kullanim == "acik"` eserler (eski paket/korpus/gezgin davranışı) |
| `KOVAN_H18=1` | Eski H18 kümesi: `kisisel`/`belirsiz` eserler graf ve kart dışı |
| `KOVAN_CEVAP_KAPSAM=acik-only` | Eski cevap kapsamı: yalnız `acik` eserler cevap hattında |

Bu bayraklar **varsayılan değildir**; yalnız geri dönüş / karşılaştırma içindir.

## Değişmeyen sınır (plan dışı — dokunulmadı)

- **Kara liste** (`kaynak_toplama/kara_liste.py`): gölge/korsan kütüphane alan adları (LibGen,
  Sci-Hub, Z-Library, Anna's Archive, WeLib…) her URL'de (yönlendirme sonrası dahil) engellenir;
  `hukuki_durum == "politika_disi"` kayıtlar hiçbir modda inmez.
- **DRM**: `drm_temiz.py` yalnız DRM'li dosyayı reddeder, açmaz.
- **Paywall / abonelik**: ödeme duvarı ve abonelik aşma yoktur; erişilemeyen içerik "erişilemedi"
  olarak raporlanır (kullanıcının kendi yasal kopyası `inbox/`a konursa işlenir).
- **Captcha / bot-check**: aşma yoktur; sahte oturum/çerez kullanılmaz.
- **Güvenlik**: HTTPS zorunlu, host kapısı, boyut sınırı, atomik yazım, `_red` karantinası aynen sürer.

## İlgili belgeler

- Plan: `knowledge_space/analiz_5ajan/GUNCELLEME_PLANI_5AJAN_2026-12-29.md` (D27–D38, S-1…S-9)
- [kaynak_toplama.md](kaynak_toplama.md) §17 · [toplama_otonom.md](toplama_otonom.md) §11 ·
  [tasinabilir_paket.md](tasinabilir_paket.md) · [korpus_paketi.md](korpus_paketi.md) · [cevap_hatti.md](cevap_hatti.md)

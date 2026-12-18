# Yol Eşleme (Geçiş Dönemi)

Arka plan koşuları bitene kadar aktif veri D:\kovan altında; runtime üstünden
junction ile görünür. Koşular bittikten sonra (Faz-B migrasyonu) `spaces\`
da buraya taşınacak ve scriptlerdeki kök yollar güncellenecek.

> **DURUM: Faz-B UYGULANDI (2026-12-18).** Yukarıdaki paragraf plan metni olarak
> kalmıştır; junction'lar canlı ve doğrulanmıştır:
> - `runtime\spaces` → `D:\kovan\spaces` — repo yolundan okunan `config.yaml`
>   D:\ kopyayla byte-eşit; `os.path.realpath` iki yolu da `D:\kovan\spaces\aero-control\config.yaml`'a çözer.
> - `D:\kovan\shared\ingest` → `runtime\scripts` — `realpath(D:\kovan\shared\ingest\sistem_durumu.py)`
>   repo scripts yolunu gösterir; sha256'lar eşit (`8e3ce07e8b8eb3ae…`). `ingest_bak` yedeği saklı.
> Kanıt ve ayrıntı: `docs\gece_raporu.md` (Katman tutarlılık denetimi).

| Mantıksal | Şu anki fiziksel | Faz-B planı |
|-----------|------------------|-------------|
| runtime\venv | D:\kovan\.venv | junction kalır (venv taşınamaz) |
| runtime\models | D:\kovan\models | junction kalır |
| spaces\<petek> | D:\kovan\spaces\<petek> | junction: runtime\spaces → D:\kovan\spaces (byte D:'de, repo'da görünür) |
| outputs (D: tarafı) | D:\kovan\spaces\aero-control\outputs | junction üzerinden aynı yerde |
| .env (canlı) | D:\kovan\.env | runtime\.env kopyası canlı; scriptler ikisini de okur |
| D:\kovan\shared\ingest | eski script kopyaları | junction → runtime\scripts (tek gerçek kaynak) |

Gece koşusundan dersler (kalıcılaştırıldı):
- HF cache symlink'leri taşımada kırılır → model snapshot klasöründen doğrudan yükle
- Windows konsol cp1254 → scriptlerde ASCII print + PYTHONIOENCODING=utf-8
- pypdf `LimitReachedError` → pypdfium2 yedeği (marker_runner.extract_pages)
- archive.org item adlarındaki boşluk → fetch() içinde %20 çevrimi

Kural: scriptler kendi kökünü `Path(__file__).parents[1]`'den alsın
(Faz-B'de güncellenir), hardcode D: kalsın (Şu an koşan işler bozulmasın).

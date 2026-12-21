# SPACE_GUIDE — {{slug}}

> **{{title}}** · `kovan-space/1` · üretim {{generated_at}} (`space_pack.py`)

Bu klasör bir **KOVAN space**'tir: {{books}} kitabın Markdown metinleri, vektör indeksi,
bilgi grafiği ve fact-card'ları tek klasörde durur. İçinde **GPU'suz, sadece stdlib**
bir gezginle (`space_explore.py`) gezilir.

## Ne nerede?

| Katman | Yol | İçerik |
|---|---|---|
| metin | `cleaned/<kitap>/<kitap>.md` | Markdown; sayfa işaretleri `<!-- s.N -->` ({{books_with_pages}}/{{books}} kitapta var) |
| vektör | `index/vector/_all.meta.jsonl` + `_all.npy` | {{chunks}} chunk `{book,p0,p1,text}` · `_all.npy` bge-m3 1024d (GPU'lu arama) |
| graf | `outputs/logs/graph_entities_clean.jsonl` + `graph_edges_clean.jsonl` | {{entities}} varlık `{h,file,name,type,desc}` · {{relations}} ilişki `{h,file,from,to,type,evidence}` |
| kart | `index/fact_cards/cards.jsonl` + `cards.npy` (+ `cards.pages.tsv`) | {{cards}} kart `{name,type,text,books,deg}` · sayfa önerileri `cards.pages.tsv` (varsa; `space_explore.py card <ad>`) |
| ham | `sources/raw/*.pdf` | {{pdfs}} PDF (taşımada çıkarılabilir) |
| paket | `manifest.json` · `index/space_map.json` · `index/toc.jsonl` · `index/entity_index.tsv` | bu paketle üretilen harita/dizinler |

Büyük dosyaları (`_all.meta.jsonl`, `cards.jsonl`, graf jsonl'leri) doğrudan okuma; context'i
doldurur. Aşağıdaki komutları kullan.

## GPU'suz keşif — `space_explore.py`

Script runtime'ın `scripts/` klasöründedir (bu space'in üst klasöründe `runtime/` kuruluysa
`python ..\runtime\scripts\space_explore.py . <komut>`; değilse `space_explore.py`'yi yanına kopyala).

```bash
python space_explore.py . overview                       # sayılar + katmanlar + ipuçları
python space_explore.py . books                          # kitap, chunk, sayfa, md KB, PDF
python space_explore.py . toc {{ex_toc_book}}            # başlıklar (bölüm başlığı {{toc_section_books}}/{{books}} kitapta)
python space_explore.py . search "{{ex_query}}" --k 5    # lexical BM25 (Türkçe-duyarlı, diakritik-duyarsız)
python space_explore.py . card "{{ex_entity}}"           # fact-card (en fazla 3)
python space_explore.py . entity "{{ex_entity}}"         # graf varlığı + ilişkiler (en fazla 10)
python space_explore.py . read {{ex_book}} {{ex_page}}   # sayfanın tam metni
python space_explore.py . stats                          # dosya bazlı sayımlar
```

- İlk argüman space klasörüdür (`.` = bu klasör).
- Her komut sonunda `[~N token]` tahmini basar; `--max-tokens N` (varsayılan **1200** ≈ 4.800 kar)
  çıktıyı keser ve `[kırpıldı]` notu düşer. Token bütçeni korumak için küçük tut (ör. 600–1200).
- `search` yalnız chunk metnine bakar (LEXICAL, embedding yok). Chunk metinleri ağırlıklı
  İngilizcedir; Türkçe kavram adları için `card` / `entity` daha zengindir.
- `toc` çoğu kitapta yalnız belge başlığı döndürür (bu space'te bölüm başlığı {{toc_section_books}} kitapta var);
  o kitaplarda `search` + `read` kullan.

## Önerilen akış: overview → search → card/read

1. `overview` — space'in sayıları, katmanları (manifest yoksa anlık hesaplar).
2. `books` / `toc <kitap>` — hangi kitaplar var, sayfa aralıkları.
3. `search "<soru>"` — en iyi {{k}} chunk; her sonuçta skor, `kitap s.X` ve ~300 kar bağlam.
4. `card "<ad>"` / `entity "<ad>"` — kavramın özeti, kitap(lar)ı, graf ilişkileri + kanıt alıntısı.
5. `read <kitap> <sayfa>` — ilgili sayfanın tam chunk metni (token sınırıyla).

## Atıf biçimi

Cevaplarında kaynağı `[K: kitap, s.X]` diye göster — ör. `[K: {{ex_book}}, s.{{ex_page}}]`.
Sayfa bilgisi yoksa (p0=0) `[K: kitap]` yaz; `search` bağlamı + `card` metni yeterlidir.

## GPU'lu soru-cevap (opsiyonel)

{{gpu_note}}

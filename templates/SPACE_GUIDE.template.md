# SPACE_GUIDE — {{slug}}

> **{{title}}** · `{{format_version}}` · üretim {{generated_at}} (`space_pack.py`)

Bu klasör bir **KOVAN space**'tir: {{books}} eser (türler: {{kinds}}; kitap/ofis/kod/repo) —
Markdown metinler, vektör indeksi, graf, fact-card'lar ve yeni katmanlar (sembol, tablo, slayt,
repo haritası) tek klasörde. **GPU'suz, sadece stdlib** gezgin: `space_explore.py`.

## Ne nerede?

| Katman | Yol | İçerik |
|---|---|---|
| metin | `cleaned/<kitap>/<kitap>.md` (+ `_meta.json`) | Markdown; `<!-- s.N -->` blok işaretleri ({{books_with_pages}}/{{books}} eserde); tür `_meta.json`'dan (yoksa `book`) |
| vektör | `index/vector/_all.meta.jsonl` + `_all.npy` | {{chunks}} chunk `{book,p0,p1,text,kind,loc,…}` · `_all.npy` bge-m3 1024d (GPU'lu arama) |
| graf | `outputs/logs/graph_entities_clean.jsonl` + `graph_edges_clean.jsonl` | {{entities}} varlık `{h,file,name,type,desc}` · {{relations}} ilişki `{h,file,from,to,type,evidence}` |
| kart | `index/fact_cards/cards.jsonl` + `cards.npy` (+ `cards.pages.tsv`) | {{cards}} kart `{name,type,text,books,deg}` · sayfa önerileri `cards.pages.tsv` (varsa) |
| sembol | `index/symbols.tsv` | {{symbols}} sembol: `book, path, name, type, container, line_start, line_end, sig, doc90` · `symbol "<ad>"` / `def "<ad>"` |
| tablo | `index/tables/tables.jsonl` | {{tables}} tablo `{table_id, book, kind, sheet, pages, range, headers, n_rows, n_cols, formulas}` · `table <kitap> <sayfa\|sheet> [--range A1:D10] [--formula]` |
| slayt | `index/slides.jsonl` | {{slides}} slayt `{book, slide_no, pages, title, bullets, notes_chars, images, tables}` · `slide <deck> <no>` |
| repo | `index/repo_map.md` + `index/repos/<slug>.json` (+ `index/files.tsv`) | {{repos}} repo ({{code_files}} dosya, {{code_lines}} satır): diller, LOC, giriş noktaları, sıcak dosyalar, semboller · `repo <ad> [--tree\|--symbols\|--hot\|--file <yol>]` |
| ham | `sources/raw/*` (+ `sources/repos/<slug>/`) | {{pdfs}} PDF ve diğer ham kaynaklar (taşımada çıkarılabilir) |
| paket | `manifest.json` · `index/space_map.json` · `index/toc.jsonl` · `index/entity_index.tsv` | bu paketle üretilen harita/dizinler |

Büyük jsonl'leri (`_all.meta.jsonl`, `cards.jsonl`, graf) doğrudan okuma; komutları kullan.

## GPU'suz keşif — `space_explore.py`

Script runtime'ın `scripts/` klasöründedir (bu space'in üst klasöründe `runtime/` kuruluysa
`python ..\runtime\scripts\space_explore.py . <komut>`; değilse `space_explore.py`'yi yanına kopyala).

```bash
python space_explore.py . overview                       # sayılar + katmanlar + tür dağılımı
python space_explore.py . books                          # eser, tür, chunk, sayfa/blok, md KB, ham
python space_explore.py . toc {{ex_toc_book}}            # başlıklar (bölüm başlığı {{toc_section_books}}/{{books}} eserde)
python space_explore.py . search "{{ex_query}}" --k 5    # lexical BM25 (Türkçe-duyarlı; --kind K)
python space_explore.py . card "{{ex_entity}}"           # fact-card (en fazla 3)
python space_explore.py . entity "{{ex_entity}}"         # graf varlığı + ilişkiler (en fazla 10)
python space_explore.py . read {{ex_book}} {{ex_page}} [--parca N]   # cleaned md sayfa bloğunun tam metni (≤ ~2400 kar)
python space_explore.py . table <kitap> <sayfa|sheet> [--range A1:D10] [--formula]   # formül: =… (önbellek)
python space_explore.py . slide <deck> <no>              # başlık, maddeler, notlar, görsel/tablo
python space_explore.py . symbol "<ad>"                  # sembol yeri/tanımı (def "<ad>" eş anlamlı)
python space_explore.py . repo <ad> [--tree|--symbols|--hot|--file <yol>]   # repo haritası / dilim
python space_explore.py . stats                          # dosya bazlı sayımlar
```

- İlk argüman space klasörüdür (`.` = bu klasör). Her komut sonunda `[~N token]` basar;
  `--max-tokens N` (varsayılan **1200** ≈ 4.800 kar) keser, `[kırpıldı]` notu düşer.
- `read` cleaned md'deki sayfa bloğunun **tam metnini** verir (≤ ~2400 kar); 500-kar kırpması yoktur;
  uzun sayfa parçalıysa devamı için `--parca N` kullan.
- `search` LEXICAL'dir (embedding yok); `--kind` tür süzer (book/xlsx/py/…). Chunk metinleri ağırlıklı
  İngilizcedir; Türkçe kavramlar için `card`/`entity` daha zengindir.
- `toc` çoğu kitapta yalnız belge başlığı döndürür (bölüm başlığı {{toc_section_books}} eserde);
  yeni katman dosyası yoksa `table/slide/symbol/repo` boş döner.

## Önerilen akış: overview → search → card/read

1. `overview` — sayılar, tür dağılımı, katmanlar (manifest yoksa anlık hesaplar).
2. `books` / `toc <kitap>` — eserler (tür, blok/sayfa aralığı).
3. `search "<soru>"` — en iyi {{k}} chunk; skor, `kitap s.X` (ve `kind`), ~300 kar bağlam.
4. `card "<ad>"` / `entity "<ad>"` — kavram özeti, kitap(lar), graf ilişkileri + kanıt.
5. `table` / `slide` / `symbol` (`def`) / `repo` — Excel sayfası, slayt, kod sembolü, repo kesiti.
6. `read <kitap> <sayfa> [--parca N]` — cleaned md'deki sayfa bloğunun tam metni (devamı için `--parca N`).

## Atıf biçimi

Kaynağı türüne göre göster: `[K: {{ex_book}}, s.{{ex_page}}]` · `[K: kitap, s.174]` ·
`[K: kitap, s.12 "Şekil 4.2"]` · `[K: kitap, s.Formuller!C2]` (Excel sayfa+hücre) ·
`[K: sunum, slayt 4]` · `[K: repo/scripts/x.py, L199-L293]`.
Sayfa yoksa (p0=0) `[K: kitap]` yaz; `search` bağlamı + `card` metni + `table`/`symbol` kesiti yeterlidir.

## GPU'lu soru-cevap (opsiyonel)

{{gpu_note}}

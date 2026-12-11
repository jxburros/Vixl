# 400 localized variants from a CSV

[Documentation home](../../README.md) · [Guides](../README.md) · [Localization](localization.md) · [Moving from a template API](template-api-migration.md)

The job: one product card, 80 products in a spreadsheet, five languages. That is 400 images, and nobody is going
to open each one. So every language is checked before anything is written, every row is checked as it renders, and
what does not fit is named instead of shipped.

Ten commands do it. On a shared 4-core container the real run of 400 took 79 seconds
([what it costs](#what-it-costs)). The examples below use five rows so you can read the output; the commands are
the same for 80.

| You bring | Vixl writes |
| --- | --- |
| `card.json`: the template as a recipe | `card.vixl`, the editable master |
| `strings.csv`: the fixed copy, one column per language | `localized/card.<code>.vixl` and a preview PNG per language |
| `products.csv`: one row per product | `cards-<code>/0001.png` … in row order, plus a JSON result per language |

## 1. The template

Two kinds of text go on the card. Row data (`name`, `price`, `photo`) comes from the product CSV and is the same in
every language. Fixed copy (`badge`, `benefit`, `cta`) is translated. Both are `${variables}`.

<!-- docs-test: save card.json -->
```json
[
  {"type": "variable", "name": "name", "value": "Alpine Camp Mug"},
  {"type": "variable", "name": "price", "value": "$22"},
  {"type": "variable", "name": "badge", "value": "Back in stock"},
  {"type": "variable", "name": "benefit", "value": "Free delivery on orders over $40."},
  {"type": "variable", "name": "cta", "value": "Shop now"},
  {"type": "layout-apply", "name": "product-card", "seed": 7, "palette": "cream-marigold",
   "title": "${name}", "body": "${benefit}", "label": "${badge}", "caption": "${price}", "cta": "${cta}"},
  {"type": "replace-contents", "target": "image", "path": "photo.jpg", "variable": "photo"}
]
```

The sample values matter: the layout sizes each text box for the text it is given. Pick a sample name that is as
wide as your widest row and has both tall and deep letters ("Alpine Camp Mug" has an `l`, an `i` and a `p`). The
measured run shows what happens otherwise.

```bash
vixl new instagram-post --seed 7 -o card.vixl
vixl -p card.vixl apply card.json
vixl -p card.vixl check
```

`check` must pass on the master before you multiply it by 400. The layout, slots and image binding are explained
in [moving from a template API](template-api-migration.md#2-the-template).

## 2. The translations

Translations arrive as a spreadsheet: one row per key, one column per language. Columns that are not language
codes (`notes`) are ignored. The master's own values are the source language, `en` unless you say otherwise.

<!-- docs-test: save strings.csv -->
```csv
key,de,fr,es,pt-BR,notes
badge,Wieder da,De retour,Otra vez disponible,De volta,label above the name
benefit,Kostenlose Lieferung ab 40 $ Bestellwert.,Livraison offerte dès 40 $ d'achat.,Envío gratis en pedidos de más de 40 $.,Frete grátis em pedidos acima de US$ 40.,line under the name
cta,Kaufen,Acheter,Comprar,Comprar,button
```

## 3. Check every language before writing anything

<!-- docs-test: continue -->
```bash
vixl -p card.vixl check --locales all --strings strings.csv --format markdown
```

Each language is applied to a candidate copy and checked. Nothing is saved. What comes back is a matrix:

```text
| Locale | Status |
| --- | --- |
| `en` (source) | passed |
| `de` | passed |
| `fr` | passed |
| `es` | passed |
| `pt-BR` | passed |
```

A language with findings gets a column per kind (`overflow`, `fonts`, `untranslated`, `missing-key`, `design`) and
the command exits 1. Two real ones from writing this guide:

- A first draft translated the button as "Comprar agora". It ran past the button, the check reported 1.04:1
  contrast on `cta` for `pt-BR`, and that language was held. A button is sized for the master's label, so keep
  translated labels about as short, or give the master the longest one.
- A Japanese column failed with "characters no font can draw" and the fix in the message: `vixl font cover --script
  japanese`. Fonts for other scripts are fallbacks you install once ([localization](localization.md#locale-tables)).

## 4. Build the localized masters

<!-- docs-test: save localize.json -->
```json
{"locales": "all", "strings": "strings.csv", "output_dir": "localized", "formats": ["png"], "fit": "shrink",
 "min_size": 20}
```

<!-- docs-test: continue -->
```bash
vixl -p card.vixl workflow localize --request localize.json
```

Each language that passes gets `localized/card.<code>.vixl`, a full editable copy with that language's text, and
`localized/card.<code>.png`. The result lists `counts` (`completed`, `reused`, `held`) and, for a held language,
its findings; a held language writes nothing and the command exits 1. Run it again after fixing one translation
and only that language is rebuilt.

**Look at the four PNGs.** The checks measure cut-off text and contrast. They do not tell you that a label now
sits tight against the edge of its button, and a person sees that in a second.

## 5. Render every row in every language

One command per language. The English set comes from the master, the others from the localized masters:

<!-- docs-test: save products.csv -->
```csv
name,price,photo
Field Notebook,$14,photo.jpg
Enamel Camp Mug,$22,image.png
Canvas Tote,$36,replacement.jpg
Wool Blanket,$58,photo.jpg
Trail Thermos,$29,image.png
```

<!-- docs-test: continue -->
```bash
vixl -p card.vixl render --data products.csv --out cards-en > cards-en.json
vixl -p localized/card.de.vixl render --data products.csv --out cards-de > cards-de.json
vixl -p localized/card.fr.vixl render --data products.csv --out cards-fr > cards-fr.json
vixl -p localized/card.es.vixl render --data products.csv --out cards-es > cards-es.json
vixl -p localized/card.pt-BR.vixl render --data products.csv --out cards-pt-BR > cards-pt-BR.json
```

Each folder gets `0001.png`, `0002.png` … in row order. The `photo` column names a file beside the CSV. The JSON
result has one entry per row, and a row with findings carries them:

```text
[{"row": 1, "output": "cards-de/0001.png"},
 {"row": 2, "output": "cards-de/0002.png",
  "check": {"passed": false, "errors": 1, "issues": [{"rule": "bounds.text-overflow", "layers": ["headline"], …}]}}]
```

Keep those files: they are the record of what was checked. Three rules to know:

- An output folder is created one level deep (`cards-de`, not `out/de`), and existing files are never replaced.
  Use new folder names per run.
- Add `--strict` to make errors a gate: the master must pass, and the first row with an error stops that language
  and names the row. Review-level notes do not stop it.
- If product names or descriptions are translated too, keep one product CSV per language and pass each to its own
  master. The strings CSV is for copy that is the same on every card.

## 6. Hand it over

<!-- docs-test: continue -->
```bash
vixl package --files "cards-de/*.png" --out cards-de.zip --name "card_{locale}_{doc}.{ext}" --locale de
```

The zip holds the files under readable names (`card_de_0001.png`), `SHA256SUMS`, a `manifest.json` and an offline
proof page of up to 200 files. The manifest says `unvalidated`: a package of loose files has no check record to
read, which is why you keep the JSON results from step 5 beside it. See
[delivery packages](production.md#delivery-packages).

## What to check

1. The locale matrix in step 3: every language `passed`.
2. The four preview PNGs in `localized/`.
3. Each `cards-<code>.json`: count the entries that have a `check` key. Errors need a fix in the template or the
   data; review notes need a look.
4. A handful of outputs per language, including the longest name and the highest price.

## What it costs

The real run: 80 rows, five languages, 400 PNGs at 1080 × 1080, Vixl 0.36.1, on a shared 4-core Linux container
with the fonts already in the cache. One run, not an average; your machine will differ.

| Step | Time |
| --- | --- |
| Create the master, check it, check four languages, build the localized masters | 4 s |
| Render 400 rows, checks included (five commands, one after another) | 75 s |
| Total | 79 s |

That is about 0.19 s per image and 28 MB of PNG. `render --data` runs in one process, so the five languages can run
side by side if you have the cores.

The first measured run used "Enamel Camp Mug" as the sample name. Four names per language (20 of 400 files) were
then reported with `bounds.text-overflow` on the title: names with an `i` and a `p` are 2 px taller than the box
sized for the sample. With "Alpine Camp Mug" as the sample no row had an error; 18 rows per language kept a
review-level note about uneven spacing, and `--strict` passed all 80.

For an agent, this is about ten calls: the recipe, the two checks, `localize`, and one render per language.

## Limits, and where the surrounding script comes in

- Vixl does not translate. `strings.csv` comes from your translators or your translation system.
- Outputs are numbered, not named. `package --name` renames them in the zip; a name from a column needs your own
  script, or the campaign route below.
- `render --data` writes PNG. For other formats, PDF included, use `vixl export` on a document, or a campaign.
- Right-to-left languages are mirrored by `localize`; review those previews with extra care
  ([limits](localization.md#limits)).

**Text-only rows: the campaign route.** `localize` takes a campaign `spec` and runs rows × matrix × languages into
`<output_dir>/<code>/`, with a `production.json` per language, fingerprinted file names, a contact sheet and
re-runs that render only what changed ([localization](localization.md#building-the-locales-localize),
[variant production](production.md#variant-production-and-draftfinal)). Rows are part of the request, so a script
turns your CSV into them. A campaign row cannot name an image file, so cards with a photo per row use the route on
this page.

## Evidence

- [Aetherling Spirits trading cards](https://github.com/jxburros/VixlExamples/blob/main/explorations/07-trading-cards/README.md):
  a 13-row CSV with deliberately awkward rows through `render --data`, a checked production run and a print sheet,
  with the table of which rows were held and why.
- [Marketing pack campaign](https://github.com/jxburros/VixlExamples/blob/main/marketing/output/campaign/production.json):
  the `production.json` of three posts from [`posts.csv`](https://github.com/jxburros/VixlExamples/blob/main/marketing/posts.csv).
- VixlExamples has no localized batch yet. The numbers on this page are from the run described above.

# Guides

[Documentation home](../README.md)

Task-oriented guides, one feature area each. They explain when to use a feature, show working
commands and operations, and state its limits. Exact syntax lives in the [reference](../reference/README.md);
end-to-end walkthroughs live in the [tutorials](../README.md#learn-by-making).

## Layout and starting points (`layout/`)

| Guide | Covers |
| --- | --- |
| [Safe variety from sparse briefs](layout/safe-variety.md) | Defaults that keep designs varied but safe when a brief is short |
| [Named sizes and principled layouts](layout/sizes-and-layouts.md) | Canvas sizes by purpose and the layout rules behind them |
| [Containers, template variants and comic pages](layout/containers-and-templates.md) | Reusable containers and template variants |
| [Guides, grids and placement](layout/guides.md) | Margins, columns, grids and snapping |
| [Workspace brands](layout/brands.md) | Brand kits, palettes and applying them to documents |
| [Design styles](layout/styles.md) | Style guidance and premade checks |
| [Design resources and vector export](layout/agent-resources.md) | Palettes, templates and bundled resources |

## Shapes and objects (`shapes/`)

| Guide | Covers |
| --- | --- |
| [Design tools and template production](shapes/design-tools.md) | Layout, alignment, masks, templates and variants |
| [Objects](shapes/objects.md) | Kinds, parts, isolated review and export |
| [Editable vector shapes, strokes and paths](shapes/vector-paths.md) | Paths, Bezier editing, strokes and pathfinder |
| [Precise transforms and spatial queries](shapes/spatial-transforms.md) | Measuring, hit-testing and exact transforms |
| [Organic shapes](shapes/organic.md) | Seeded organic generators |
| [Diagrams](shapes/diagrams.md) | Flowcharts and diagrams from text |

## Finishing (`finishing/`)

| Guide | Covers |
| --- | --- |
| [Looks](finishing/looks.md) | Finishing flat shapes in one operation |
| [Scene atmosphere and motifs](finishing/atmosphere.md) | Light, haze and repeated motifs |
| [Irregularity and torn edges](finishing/irregular.md) | Imperfect edges and torn paper |
| [Color language and print output](finishing/color-and-print.md) | Color spaces, print profiles, proofing, and dielines (cut, fold and perforation lines) |

## Text (`text/`)

| Guide | Covers |
| --- | --- |
| [Typography](text/typography.md) | Font catalog, pairings and installs |
| [Making a font](text/custom-fonts.md) | Building custom fonts from drawn glyphs |
| [Rich text](text/rich-text.md) | Spans, paragraphs and styles |
| [Text flow frames](text/text-flow.md) | Threaded frames and wrapping |
| [Emojis and custom packs](text/emojis.md) | The bundled emoji library and your own packs |

## Images and drawing (`images/`)

| Guide | Covers |
| --- | --- |
| [Hand drawings](images/drawing.md) | Importing and cleaning up sketches |
| [Local artistic filters](images/artistic-filters.md) | Filters and SVG export |
| [Import from Figma](images/figma.md) | Mapping Figma files to layers |
| [From Canva to Vixl](images/canva.md) | Checking a Canva PDF download as it is, or importing it to edit, check and export |
| [Visual craft and media review](images/media-craft.md) | Materials, light and reviewing media |

## Motion (`motion/`)

| Guide | Covers |
| --- | --- |
| [Motion, characters and compositing](motion/animation-authoring.md) | Rigs, scenes, sound and templates |
| [Brushes and animation timelines](motion/brushes-and-animation.md) | Paint strokes and keyframes |
| [Spacing checks and pixel animation](motion/pixel-animation-spacing.md) | Pixel sprites and spacing checks |
| [Lyric videos](motion/lyric-video.md) | Timed lyric video builds |

## Output and data (`output/`)

| Guide | Covers |
| --- | --- |
| [Choose and verify an export](output/exporting.md) | Formats, import and the SVG round trip |
| [Pages, slides and decks](output/slides.md) | Multi-page documents and PowerPoint |
| [HTML presenter](output/presenter.md) | Presenting a deck in a browser |
| [Forms](output/forms.md) | Fields, validation and fillable PDF |
| [Charts](output/charts.md) | Data-to-geometry charts |
| [QR codes and barcodes](output/codes.md) | Generated codes |
| [Linked documents](output/linked-documents.md) | Reusing one document inside another |
| [Merch mockups and print-ready art](output/merch-mockups.md) | Tees, hoodies, totes, stickers and pins with print areas, finishes and separations |
| [Data merge and print imposition](output/imposition.md) | Variable data and print sheets; saddle-stitch booklet spreads |
| [Marketing builds](output/marketing-builds.md) | Deck legibility profiles and image downsampling |
| [Accessibility](output/accessibility.md) | Alt text, contrast and reading order |

## Automation and collaboration (`automation/`)

| Guide | Covers |
| --- | --- |
| [Checked production workflows](automation/production.md) | Proof pages, logo packages and batch work |
| [Moving from a template-rendering API](automation/template-api-migration.md) | One template, a CSV, several sizes, checked and exported on your own machine |
| [Check designs in CI](automation/ci.md) | The GitHub Action and local checks |
| [Script Vixl from Python](automation/python-scripting.md) | Batch generation from a script: reruns, return values, in-memory images, saving masters |
| [Localization](automation/localization.md) | Locale tables and strings CSVs, the locale check matrix and localized variants |
| [400 localized variants from a CSV](automation/batch-localized-variants.md) | The job start to finish: 80 rows in five languages, checked per language and per row, with measured time |
| [A weekly social set from a data feed](automation/weekly-social-set.md) | A CSV your script rewrites each week, three sizes, only changed rows rendered, held posts named |
| [A print run with proofs and sign-off](automation/print-run-sign-off.md) | Merge and impose, soft proof, proof page, recorded approval and a package for the printer |
| [Run Vixl as a service](automation/run-as-a-service.md) | The container image and `vixl host`: volume, token, limits, health check, clients and what not to expose |
| [Creative tools and collaborative projects](automation/studio.md) | Review, custom tests and branch documents |

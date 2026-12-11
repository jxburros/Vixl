# Choose and verify an export

[Documentation home](../../README.md) · [Color and print](../finishing/color-and-print.md)

Keep the `.vixl` master. Export a separate deliverable appropriate to where it will be
viewed, printed or edited. Inspect the exported file as well as the preview: other viewers
can substitute fonts, emphasize form fields or handle animation differently.

## Format guide

| Need | Output | Behavior and requirements |
| --- | --- | --- |
| Web image with transparency | PNG | Full-color pixels and alpha; broadly supported |
| Photograph or flattened artwork | JPEG | Lossy RGB or CMYK; transparent pixels composite onto a background |
| Smaller web artwork | WebP; AVIF where supported | Encoded image; confirm support in the consuming system |
| Print raster | TIFF or JPEG with CMYK | Supply the printer's ICC profile for controlled separations |
| Scalable supported geometry | SVG | Shapes/text/gradients and supported effects; appearance policy may embed raster fallbacks; carries the editable document ([round trip](#svg-round-trip)) |
| Print or selectable-text pages | PDF | Vector pages where supported; effects can fall back to raster; CMYK PDF stays vector (DeviceCMYK) |
| Editable presentation | PPTX | Real text, supported shapes, images, notes; unsupported appearances become pictures |
| Editable Figma handoff | `.figma.json` / FIGMA | Pages, frames, native shapes, text and basic auto layout; embedded images and an explicit loss report; import with the local [Figma plugin](../images/figma.md#export-to-figma) |
| Layered handoff to Photoshop and similar editors | PSD | One 8-bit RGBA pixel layer per layer with names, opacity, visibility, blend modes and layer groups, plus the flattened composite; text is pixels (`psd_text: "editable"` also writes plain text as type layers) |
| Interactive form | Fillable PDF | AcroForm widgets over artwork; RGB output; verify target PDF viewer |
| A font drawn in the document | TTF, OTF, WOFF (WOFF2 with `brotli`) | The document's font design as an installable font; see [making a font](../text/custom-fonts.md) |
| Icons | ICO or icon set | Multiple destination sizes; inspect the smallest icons |
| Motion | WebP, GIF, APNG, sheet or frame ZIP | Offline timeline export; GIF has limited colors |
| Encoded video / audio workflows | MP4 / WebM | ffmpeg required; external generated video also needs a configured gateway |
| Browser presentation of artwork | HTML | Standalone appearance export; title, alt and caption use the same resolved variables as the image; see [studio](../automation/studio.md#svg-import-and-html-export) |
| Logo hand-off | The `logo-package` workflow | Variants, lockups, SVG/PDF/PNG 1x–3x, icons, social images, usage sheet, zip; see [logo packages](../automation/production.md#logo-packages) |
| Legacy print (EPS) | Not produced | Vixl does not write EPS; give the printer the PDF (or the SVG) |

The authoritative options are `vixl export --help`, `vixl export-timeline --help` and
the [interface reference](../../reference/interfaces.md). Export format support can depend on installed codecs.

## Image output and alpha

```bash
vixl -p campaign.vixl export campaign.png
vixl -p campaign.vixl export campaign.jpg --background '#ffffff'
vixl -p chart.vixl export chart.svg --svg-policy strict
```

Strict SVG rejects layers or effects that require embedded raster content; use the
reported layers to simplify the design, or choose appearance policy if raster content is
acceptable. See [design tools](../shapes/design-tools.md) and [artistic filters](../images/artistic-filters.md)
for supported native effects and fallback behavior.

**Since 0.19.0:** CLI/MCP image exports default to `alpha=auto`, producing RGB
when every pixel is opaque and RGBA when needed. `--alpha keep` forces RGBA;
`--alpha flatten --background '#ffffff'` composites onto white. Applies to PNG, WebP,
TIFF and AVIF. Since 0.22.1 Python `Project.export` defaults to `alpha="auto"` too; pass `alpha="keep"` for RGBA.
These options are available in [0.19.0](../../../CHANGELOG.md#0190) and later.

```python
# Requires 0.19.0 or later for the alpha argument:
project.export("opaque.png", alpha="auto")
project.export("transparent.png", alpha="keep")
project.export("flattened.png", alpha="flatten", background="#ffffff")
```

### Large canvases

A canvas over 8 million pixels (about 2900 × 2900) is composited in tiles of 1024 pixels on the render threads
(`VIXL_RENDER_THREADS`). Each tile is drawn exactly as that part of the whole canvas, so the pixels do not depend
on the tiling or on the number of threads. A PNG export of such a canvas is also encoded band by band, so the
canvas is never held in memory whole: a 6000 × 6000 poster of 2,000 shapes peaked at 373 MiB instead of 722 MiB,
and a 7000 × 10,000 one at 629 MiB instead of 1,108 MiB. Layers blended over most of the canvas no longer need
working memory of the whole canvas either, in a render or in any export. The decoded pixels, the channels
(`alpha`) and the resolution of a streamed PNG are those of the ordinary export; its bytes are not, because it is
compressed in independent blocks.

What stays on one canvas:

- A document that reads the whole canvas: an adjustment layer with a blur, contrast, sharpen, noise or artistic
  filter, canvas-edge blur on a top-level layer, or an effect masked by a canvas selection.
- A document whose layers too large to cache (over 24 megapixels each) add up to more than two canvases, other
  than plain fills, unstroked rectangles and gradients, which are drawn per tile.
- JPEG, WebP, TIFF, AVIF and raster PDF exports, scaled exports (`scale` below 1, `nearest` sampling), export
  profiles with a size, `proof` and `simulate`: these are composited in tiles and then encoded from the whole
  canvas.

The pixel limit (`--max-pixels`, 40 million by default) applies to tiled canvases as before.

## Print: physical size, bleed and color

Start with a print size so Vixl can retain dpi, trim, bleed and safe-area metadata.

```bash
vixl new letter --bleed -o flyer.vixl
# Add artwork that extends into the bleed, and keep critical content inside the safe area.
vixl -p flyer.vixl check --checks print color_vision
vixl -p flyer.vixl export flyer.pdf --cmyk --icc printer.icc
```

`printer.icc` is the profile supplied for your actual press/paper. Without an ICC profile,
CMYK uses a device-naive GCR approximation with optional ink limiting. Documents edit in
RGBA8 sRGB; CMYK is an export setting, not an editing space. Spot-colour (Pantone) inks for artwork and RAW
development are outside the implementation; the separations Vixl writes are the flat-ink film
positives of [print-ready art](merch-mockups.md#print-ready-art), for screen printing a design on a
garment, and [dielines](../finishing/color-and-print.md#dielines-cut-fold-and-perforation-lines): cut, fold and
perforation lines go into a PDF as named spot colours on their own layers, and `--dielines exclude` or
`--dielines only` (`dielines=` in MCP, REST and Python) leaves them out or exports them alone. A proof image helps assess separations but does not replace a printer proof. See [color and print](../finishing/color-and-print.md) for ink limits and simulations.

A document made from a print size exports a PDF page of exactly trim plus bleed on every side, with a
TrimBox and BleedBox, including when the bleed is a fraction of a pixel (raster PDFs too). Verify the
PDF's page dimensions and boxes when print precision matters, and record the source revision alongside
your output.

## Pages, forms and motion

```bash
vixl -p slides.vixl export slides.pdf
vixl -p slides.vixl export slides.pptx
vixl -p slides.vixl export slide.png --pages all
vixl -p registration.vixl export registration.pdf --fillable
vixl -p slides.vixl export slides-tagged.pdf --tagged
vixl -p motion.vixl export-timeline --out motion.webp --fps 12
```

PowerPoint references font families, so install those fonts on the receiving system.
Multi-page vector PDF embeds supported TrueType subsets with Unicode mappings.
`--tagged` (`tagged=True`, MCP and REST `tagged: true`) writes a tagged PDF for screen readers and accessibility
checkers: a structure tree with headings, paragraphs, described figures and form fields in the page's reading
order, `/MarkInfo` and the language. It is off by default and leaves an untagged export byte-identical; see
[tagged PDF](accessibility.md#tagged-pdf).
Export reports can list `raster_fallbacks` and `fonts`; inspect those before promising
fully editable content. Text in a [colour font](../text/typography.md#colour-fonts) is one such fallback in PowerPoint and,
except for flat COLR version 0 layers, in PDF. [Slides](slides.md) documents these details.

For fillable forms, test interactive entry and tab order. Filled copies can be flattened
or remain editable; values are validated and do not mutate the blank master.
[Forms](forms.md) describes entry-font limitations and validation.

For motion, check time coverage and final playback. `render --time 1s` produces one pose;
`timeline-sheet` produces an overview; `export-timeline` produces the sequence. Pixel-frame
animations use `export-animation` instead. See [motion tutorial](../../tutorials/motion.md).

MP4 and WebM accept `--preset draft` for a faster encode, or `--preset final` (the default).
The preset keeps the same `quality`, dimensions, frame rate and rendered pixels; draft files can be larger
and compression can differ. MP4 uses x264 `veryfast` for draft and `medium` for final. WebM uses threaded
VP9 with `cpu-used` 6 for draft and 4 for final. Python, MCP and REST use `preset: "draft"` or `"final"` too.

Timeline exports measure the first chunk of frames before starting render workers. Short or cheap animations
stay in one process; expensive remaining frames use up to four workers, leaving a core for the encoder.
`VIXL_FRAME_WORKERS=1` keeps all rendering in-process; another positive count requests that many workers
when the export has enough frames. Previews and linked documents stay in-process. Frame ZIPs use faster PNG
compression: they preserve every pixel and can be larger than individually exported PNGs.

### Lottie, dotLottie and Telegram stickers

`export-timeline --out motion.json` writes a Lottie animation; `.lottie` writes a self-contained dotLottie ZIP,
and `.tgs` writes a Telegram sticker. MCP uses `vixl_export` with `kind: "timeline"` (required for a plain
`.json` filename); REST's timeline export route and Python's `export_timeline` accept the same extensions.

Shapes, paths, outlined text, ordinary transforms, fills, strokes, linear gradients and circular radial gradients
stay vector. Groups become precompositions so overlapping children retain their group's opacity.

Motion keeps its easing. Every property is sampled at the selected `fps`, and each span between keyframes becomes
one Bezier key when the source curve reproduces every sampled frame: `linear`, the named `ease-*` curves and
`cubic-bezier()`, also where another track's keyframe cuts a segment in two. Keyframes that fall between frames
are sampled as well and keyed at their fractional frame, so each curve starts where its segment starts. A layer rotates and scales about the
centre of its box, and its position splits into separate x and y curves when the axes ease differently. Spans that
are not one Bezier curve (`bounce-*`, `elastic-out`, `spring`, `steps()`, colour mixing, or several tracks moving
one property) keep a held key per changed frame. The result's `motion` counts `eased` and `baked` spans, and a
warning names the baked ones.

Linked documents (`link` and `animation-instance`) become precompositions of their own vectors. The source is
sampled at the source times the instance shows, and a time remap plays them: `offset`, `speed`, trim, `loop` and
`pingpong` become straight runs of the remap, `before`/`after: "hidden"` set the layer's in and out points, and a
`crop` or `fit` box becomes a mask. Instances with the same source and times share one composition; `motion.instances`
counts them. A link whose box, source or timing settings animate, or that has a corner pin, is a raster fallback.

Unsupported layers and appearances become embedded PNG sequences that remain animated. The result's `fallbacks`
lists each affected layer and why: images, effects, styles, kinetic text, changing path topology, affine shear,
elliptical radial gradients and clipped vector geometry; a fallback inside a linked document is named
`link / layer`. Backdrop-dependent blends, adjustments or
clipping rasterize the whole composition. `--strict` (`strict: true`) refuses every raster fallback before writing.
Audio and raster-encoder options such as `quality`, `preset`, `poster` and `target_bytes` are refused.

TGS is always strict: 512 × 512 pixels, at most 60 fps, at most three seconds after frame quantization, and at most
64 KiB compressed. Simplify the artwork or choose JSON/dotLottie when those constraints cannot be met. The exporter
also bounds sampled geometry and embedded image bytes; lower `fps`, duration, scale or complexity if a budget fails.
The published [export schema](../../../src/vixl/data/lottie-export.schema.json) describes Vixl's supported subset.

## Layered PSD for designer handoff

```bash
vixl -p poster.vixl export poster.psd
```

`vixl_export(path="poster.psd")`, `Project.export("poster.psd")` and the REST export
(`format: "PSD"`) write an 8-bit RGB Photoshop file (version 1 PSD, PackBits-compressed
channels) that opens in Photoshop, Photopea, GIMP, Affinity and Krita:

- Each layer is one pixel layer, rendered in canvas space with its effects, layer styles,
  mask and clipping, and cropped to what it draws. The layer keeps its name, opacity and
  visibility (hidden layers are written hidden); blend modes map to Photoshop's (`normal`,
  `multiply`, `screen`, `overlay`, `darken`, `lighten`, `difference`, `add` as Linear Dodge,
  `subtract`). A non-transparent canvas background becomes a bottom `Background` layer.
- Groups become layer groups with their children inside. A group Vixl transforms or filters
  as a whole (rotation, flip, skew, a resized box, effects, styles, clip, mask, repeat,
  distortion) cannot be expressed as a Photoshop group and is written as one pixel layer.
- The file also carries the flattened composite, identical to the PNG render, which viewers
  without layer support (and Pillow) show.
- Text is pixels, not editable type: the result lists every text layer under `text_as_pixels`
  as `{layer, id, reason}` and in `warnings`.
- `psd_text: "editable"` (CLI `--psd-text editable`; `psd_text` in `vixl_export`, Python and
  REST) also writes each plain text layer as a type layer: its rendered pixels plus a type-tool
  block (`TySh`) with the text, the font's PostScript name, size, colour, tracking, leading,
  alignment and whether it is point text or a text box (a `text-layout` width), placed with the
  layer's rotation. The result lists these layers under `editable_text`. This is opt-in
  because it is **not yet verified in Photoshop or Photopea** (see below). An editor that reads
  type layers needs the same font installed, and once the layer is edited it sets the text with
  its own engine, so the line breaks of a text box and small spacing can differ from Vixl's
  pixels.
- With `psd_text: "editable"`, text one single-style type layer cannot carry still stays
  pixels only, with the reason in `text_as_pixels`: rich text (styled spans, lists, paragraph
  settings), effects, layer styles (inner shadow, inner glow and bevel included), a stroke or a
  mask, flipped or skewed text, text on a path or warped, hand-set text, small capitals, hanging
  punctuation, a gradient or image fill, a translucent colour, a variable font, a colour font,
  emoji and characters drawn with a fallback font.
- Not preserved: shapes and paths are pixels, not vector layers;
  adjustment layers are applied in the composite only (`adjustments_in_composite_only`);
  group-turned or filtered groups are listed under `flattened_groups`. Kinetic text and other
  timeline motion export the resting document (or one frame with `time`).
- One page of a multi-page document (`page`); CMYK, proofing, profiles, artboards and comps do
  not apply. Each side is at most 30 000 px. Exports refuse to overwrite unless `overwrite` is set.

A default export holds no type-tool block, so it is the same pixel-layer file as before. The
type layers of `psd_text: "editable"` follow the published Photoshop file format and are read
back by Vixl's own PSD reader and by psd-tools, but they have not yet been confirmed by opening
a file in Photoshop or Photopea: check the file in the editor it is going to before handing it
off.

## Handoff checklist

- Keep the master, final exports and content/source assets required for further editing.
- Confirm dimensions, transparency/background, physical print size and expected page/frame count.
- Review text, contrast and smallest output size; run relevant checks and examine their findings.
- Inspect exported files in their destination viewer, including fonts, widgets and playback.
- Record version, source revision when applicable, export settings and font/source licenses.

For repeated output families, use [production workflows](../automation/production.md) to retain manifests,
checks, render decisions and resume information. To send a set of exports for sign-off, write a
[proof page](../automation/production.md#proof-pages): one offline HTML file with thumbnails, metadata, findings and
approve/reject decisions; `vixl diff A B` shows what changed between two exports.

## Verify the delivered file

Checks look at the document; an export check reads the written file back and compares it with a **delivery spec**.
It answers what the printer, platform or client will see: the PDF's page count, TrimBox and BleedBox, whether every
font is embedded, its colour spaces, total ink and form fields; a raster file's size, dpi, ICC profile, mode, alpha
and bytes; a PowerPoint deck's slides, text frames and native charts; and the external URLs of HTML and SVG.

```bash
vixl new letter --bleed -o flyer.vixl
vixl -p flyer.vixl export flyer.pdf --cmyk
vixl check-file flyer.pdf --spec print-letter-bleed
vixl new 1080x1350 --background white -o post.vixl
vixl -p post.vixl export post.jpg
vixl check-file post.jpg --spec '{"preset": "instagram-feed", "max_bytes": 2000000}'
vixl check-file post.jpg --document post.vixl
vixl check-file --list
```

`check-file` exits with an error when a finding must be fixed, so it can gate a CI job. `--document` names the
`.vixl` the file came from, so the fields that depend on the document (editable PowerPoint text when it has text,
native charts when it has charts) know what to expect. Verification only reads the file.

| Preset | What it asks for |
| --- | --- |
| `default` | PDF fonts embedded, HTML and SVG self-contained, PowerPoint text left editable (what `check: true` uses) |
| `print-letter-bleed`, `print-a4-bleed` | PDF, Letter (A4) trim with 0.125 in (3 mm) bleed boxes, fonts embedded, CMYK, ink at most 300% |
| `office-pdf` | PDF, fonts embedded, RGB |
| `instagram-feed` | 1080 px wide JPEG or PNG between 4:5 and 1.91:1, RGB, no alpha, under 8 MB |
| `web-banner` | PNG, JPEG, WebP or AVIF, RGB, at least 1200 px wide, under 300 KB |
| `display-ad` | A standard IAB size, RGB, under 150 KB |
| `slides-pptx` | PowerPoint with editable text and native charts |
| `accessible-deck` | PDF or PowerPoint, fonts embedded, text left editable; design rules at WCAG AA |
| `canva-pdf-print` | A Canva "PDF Print" download: PDF with fonts embedded; design rules for print |
| `web-html` | HTML that loads nothing from the network or other files |

### Design-check a file from another tool

`check-file --design` also looks inside the file. It reads a PDF, an SVG or Figma file JSON through the importers into
a temporary document, runs the design checks on it and reports each finding by **page and element**: the text
itself, the element's id when the file names one (SVG ids, Figma layer names) and its box in the file's own units
(PDF points, SVG pixels). The file does not have to come from Vixl, nothing is written, and the temporary document
never appears in the report.

```bash
vixl new letter --bleed -o flyer.vixl
vixl -p flyer.vixl export flyer.pdf --cmyk
vixl check-file flyer.pdf --profile print-letter-bleed
vixl check-file flyer.pdf --design
vixl check-file flyer.pdf --design --page 1
vixl check-file --list
```

A preset is a whole **profile**: its delivery fields and a `design` block. `--profile NAME` runs both (the same as
`--spec NAME --design`); `--design` alone checks contrast and cut-off text. `--design-only` skips the delivery
fields, for a source file checked against a profile for another format, such as a Figma frame saved as SVG against
`instagram-feed`. `--list` shows what each profile checks.

| Profile | Design rules |
| --- | --- |
| any preset without a `design` block | Text contrast at WCAG AA (4.5:1, 3:1 for large text); no text cut off by the page |
| `print-letter-bleed`, `print-a4-bleed`, `canva-pdf-print` | The same, plus text at least 6 pt, text kept 0.125 in (3 mm) inside the trim, and no text in the bleed |
| `instagram-feed` | The same, plus text at least 24 px on a 1080 px wide post and text kept 5% inside the edge |
| `accessible-deck` | Contrast at WCAG AA, also under colour-vision deficiency; text at least 18 pt on a 13.33 in wide slide; text kept 4% inside the edge |

Inline specs take the same block: `--spec '{"design": {"min_text": "8pt", "safe_area": "0.25in"}}' --design`. Its
fields are `checks` (`bounds`, `contrast`, `safe_area`, `text_size`, `color_vision`), `min_contrast`, `safe_area`,
`min_text`, `reference_width` (the page width `min_text` is written for) and `no_text_in_bleed`.

Limits, stated in the report instead of passing silently:

- **Only files with elements are measured.** A PNG or JPEG holds pixels and a PowerPoint file is not imported:
  their report has `design.measured: false` with the reason, and the outcome needs review. Check the PDF or SVG
  export of the same design.
- **Text converted to outlines is not text.** A "flattened" PDF has nothing to measure; the report's notes say when
  a page has no text elements.
- **Fonts that are not installed are measured in a substitute face.** Contrast and size hold; widths are
  approximate, so edge findings use the file's own text boxes.
- **Up to 50 pages** per file; Figma JSON checks the first frame, or `--node ID`.

To check many such files at once, or in CI, give their paths to
[`vixl check --all`](../automation/ci.md#a-design-repository-with-no-vixl-documents).

Inline fields, alone or on top of a `preset`: `formats`, `max_bytes`, `pages` (a count or `[min, max]`), `trim` (a
size name or `[width, height]` in points or with units such as `"8.5in"`), `bleed` (`"0.125in"`, `"3mm"`, points;
`0` for none), `fonts_embedded`, `color` (`rgb`, `cmyk`, `gray`), `ink_limit` (percent), `fillable`, `tagged` (a tagged PDF),
`spot_colors` (names the PDF must define, such as `["CutContour"]` for a [dieline](../finishing/color-and-print.md#dielines-cut-fold-and-perforation-lines)), `width`, `height`,
`min_width`, `min_height`, `sizes`, `aspect` (`[min, max]` width/height), `dpi` (minimum), `alpha`, `icc`,
`editable_text`, `native_charts` (`true` or a minimum), `self_contained`, `notes` (HTML speaker notes) and
`text_as_text` (SVG `<text>` kept).

The same check runs on export: `vixl_export(path, options={"spec": "web-banner"})` (or `check: true` for the default
checks), each target of a batch (`{"path": "a.png", "spec": "instagram-feed"}`) and `Project.export(path,
spec=..., report=report)` put the result under `export_check`, and the export's `outcome` takes its validation. The
export's own `max_bytes` and `fillable` become requirements. Without a `report`, `Project.export` raises
`export_check_failed` when the file fails (the file is still written). Findings use the design-check shape:
`check: "export"`, a `code` such as `font-not-embedded`, `bleed-box`, `trim-size`, `color`, `ink-limit`, `max-bytes`,
`size`, `aspect`, `alpha`, `editable-text`, `remote-resource` or `linked-file`, `severity` and `action`.

PDF pages, boxes, fonts and the rendered ink come from pypdfium2 (`pip install 'vixl-engine[pdf]'`). Without it a
byte scan of the PDF's objects reads the boxes, fonts and form fields, and the ink of a CMYK file from its colour
operators and images; ink that needs a render is reported as unmeasured (`validation: incomplete`), never as a pass.
A file whose bytes do not match its extension, or that cannot be decoded, is a `format-mismatch` or `unreadable` fix.

## Package and re-check a delivery

`vixl package` collects the finished exports of a campaign run (`--production out/production.json`) or a set of files
(`--files "exports/*.png"`) into one zip:

```bash
vixl package --production out/production.json --source banner.vixl --out delivery.zip --name "{doc}_{row}.{ext}"
```

Files are named from a template (a name two files would share is refused up front), identical files are packaged once,
and the outputs a run held for review are listed and left out. The zip carries `manifest.json` (per file: the source
document and its revision, export settings, check state, SHA-256, dimensions, colour space and the codec, frame rate
and duration read back from the encoded file), `SHA256SUMS`, the check report and a proof page. It is written atomically
and never replaces an existing package without `--overwrite`. See
[delivery packages](../automation/production.md#delivery-packages).

To know later whether an export would come out the same, record it in a render lockfile and verify it:
`vixl reproduce --write-lock poster.lock.json --export png "jpg:quality=85" mp4`, then
`vixl reproduce --lock poster.lock.json --export`. PNG, SVG and PDF are compared by their bytes; JPEG, WebP, GIF and
video by their decoded pixels, because their bytes depend on the encoder; the report gives `byte_identical` and
`visually_equivalent` separately ([reproduction](../../reference/agent-trust.md#reproduction), and
[what differs between machines](../automation/ci.md#the-limits-of-exact-reproduction)). Pass the lockfile to `package`
(`--lock poster.lock.json`) to put the result in the manifest.

## Python export consistency

`Project.export`, `Project.export_animation`, `export_timeline` and MCP `vixl_export`
protect existing files by default (`overwrite=False`). Pass `overwrite=True`
for repeatable builds that intentionally replace outputs; CLI render/export and
saved-frame animation commands accept `--overwrite`.

Raster exports accept `page="all"` or `pages=["cover", "results"]` to write one
contact sheet. `width` is the width of each page tile (default 480), `columns`
controls the grid, and `labels=False` hides page labels. PDF/PPTX `pages` still
selects actual document pages.

```python
p.export("overview.png", page="all", width=320, columns=3, overwrite=True)
```

## Proof and export diagnostics

A proof continues past a document that cannot render, recording its error alongside successful items. The report's `failed` list must be empty before approval. Preview images are embedded once and reused for the zoom view, reducing HTML size. Contact sheets downsample full page renders, so small previews preserve the page's actual wrapping.

Python `Project.export(..., pages="all")` selects all visible pages; for a raster export it writes the contact sheet. CMYK PDF export without an ICC profile reports that conversion is unprofiled. Supply the intended printer profile for managed colour output.

**One object or layer alone.** `isolate=["guitar"]` (CLI `--isolate guitar`) exports only those layers, object
paths (`person/guitar`) or `object:KIND`, cropped to their ink plus `padding` pixels on a transparent canvas, in
every format; a `.vixl` path writes a portable object document for `object-place source=`. SVG, PowerPoint and
PSD keep declared [objects](../shapes/objects.md) as named groups, and every format carries alt text and the document
language ([accessibility](accessibility.md)).

SVG export writes `multiply`, `screen`, `overlay`, `darken`, `lighten` and `difference` layers as native `mix-blend-mode` groups inside an isolated root, keeping every shape and text vector. `add`, `subtract` and other backdrop-dependent operations still rasterize the document and report the fallback; strict mode rejects them.

**Strokes land in the same place in every format.** A closed shape (rectangle, rounded rectangle, capsule, ellipse,
polygon, star, shortcut or catalog shape) strokes `inside` by default: the stroke's outer edge is the outline, so a
10 px stroke on a rectangle covers the 10 px just inside its box edge and the fill runs under it. Paths, arcs, lines and
open shapes stroke `center`. An explicit `stroke_align` (`inside`, `center`, `outside`) means the same with or without
dashes, width profiles or markers, in PNG, SVG, PDF and PPTX; a rounded corner keeps its `radius` on the outside. A
`rectangle` created with a `radius` is stored as a `rounded-rectangle` (reported under `normalized`), so its corners are round in
every output. See [vector shapes and strokes](../shapes/vector-paths.md#strokes) and [render parity](../../project/render-parity.md).

## SVG round trip

An SVG Vixl exports carries the document it shows, so importing it back gives the same editable document: the same
layers with their IDs and names, live text in its fonts, groups, effects, layer styles, masks and every other field.
Use SVG as an interchange file without losing the master.

```bash
vixl new 1080x1350 -o poster.vixl
vixl -p poster.vixl text add 'Spring fair' --name title --size 96
vixl -p poster.vixl export poster.svg
vixl new 1080x1350 -o copy.vixl
vixl -p copy.vixl import poster.svg
```

- The SVG holds `<metadata id="vixl-document">` with the page's document JSON (the [file format](../../reference/file-format.md)'s
  `state`, a multi-page document's exported page as a single page) and a SHA-256 digest of the rest of the SVG.
  Every layer's group also carries `data-vixl-id` (its layer ID) and `data-layer` (its name). Browsers and other
  editors ignore the metadata; the SVG draws exactly as before.
- Each file the page uses is stored once. An image the page shows as it is (its own size, no effects) is drawn by
  an `<image>` holding the file's own bytes, and the metadata points at that element. Other files (images of hidden
  layers, images drawn resized or with effects, masks, brushes, patterns) are stored in the metadata as base64.
- Fonts are never stored in the SVG, only named: family, weight, style and source (a bundled face, a Google Fonts
  family, or a file you imported). A blank document is a few KB, and a published SVG does not redistribute font
  files. On import each font is found again: the same file already in the document, the bundled face, a font the
  document registers under the same name (or with the same family and style), then the Google Fonts style from the
  font cache, and with `install_fonts` a download when the cache does not have it (see [SVG fonts](#svg-fonts):
  on for `vixl import`, off elsewhere unless asked for). The result's `fonts` says how each registered font was
  found. A font none of these supplies (an
  imported file you do not have registered) is drawn with the bundled Noto Sans and listed in `warnings`; the
  import does not fail, and importing and registering the font under the same name restores it. Everything except
  the font files round-trips exactly.
- Importing into a document without layers takes the embedded canvas and resources too, so the result equals the
  exported page. Importing into a document with layers places the layers as one group at their original position
  (names the document already uses are prefixed with the group's name).
- When the SVG was edited after export (the digest no longer matches), when its stored files exceeded 32 MiB and
  were left out, or when the embedded document does not pass the checks a `.vixl` file must pass, the import reads
  the SVG's visible elements instead and says why in `warnings`.
- `svg_document=False` (Python, REST) leaves the metadata out, for example for a web asset. HTML exports and
  presentation slides never carry it.

## Importing SVG and PDF

`vixl import FILE.svg` / `FILE.pdf` (MCP `import-document` step, REST `POST /import`, Python
`vixl.imports.import_document`) adds the file's content to the current document as one revision. `svg_mode` chooses
how, for SVG and PDF alike:

| `svg_mode` | SVG | PDF |
| --- | --- | --- |
| `editable` (default) | Vixl's own SVG: the embedded document. Other SVG: editable layers; an unsupported element fails the import. | The page as editable layers; objects Vixl cannot represent become image layers. |
| `auto` | As `editable`, but an unsupported element becomes an image layer of just that element (listed in `rasterized`); an unreadable stylesheet imports the whole SVG as one image. | As `editable`. |
| `appearance` | The whole SVG as one image layer, its source kept in the archive. | The page as one image at `dpi` (default 144). |

**Other SVG.** `rect`, `circle`, `ellipse`, `line`, `polyline`, `polygon` and `path` become path shape layers with
their fill (nonzero or even-odd), stroke, stroke width, caps, joins, dashes and opacity; transforms are applied to
the geometry. `<text>` and `<tspan>` become live text layers (size, colour, `text-anchor`, rotation, letter spacing;
lines that share an `x` become one multi-line layer). A font family the document has registered (by registered name
or by the font's own family name) is used, else the default face with a warning; a text with mixed span styles takes
its first style. `<g>` elements with an `id`, `data-layer` or Inkscape label, or with opacity, become groups (a group
of one layer passes its name and opacity to it). Linear and radial gradients become gradient layers on rectangles
(and radial glows on circles) and the `fill_gradient` of other shapes, translucent stops included. Embedded PNG, JPEG and WebP `<image>` data
becomes an image layer. `<use>` and `<symbol>` are expanded, and `<style>` rules with type, class and ID selectors
apply. Filters, masks, clip paths, patterns, markers, skewed text and external references are not editable: `auto`
draws each such element as an image layer. External resources are never fetched.

Untrusted SVG is charged while it is read, so a small file cannot run for minutes. An import that would walk more
than four times the batch limit of elements (40,000 by default, `<use>` copies counted where they expand) or make
more than one batch of layers fails at once with `resource_limit`, before the work is done. The other budgets of
one import, each failing the same way:

| Budget | Limit |
| --- | --- |
| Stylesheet rules (selectors, all `<style>` elements together) | 4,096; rules are indexed by ID, class and type, and the comparisons with the elements they could match are capped at 2 million |
| Embedded images | Each distinct image is decoded and stored once, however many `<use>` references or copies draw it |
| Elements drawn as images (`auto`) | 64 |
| Pixels decoded and rendered | `Limits.max_load_pixels` (160 million by default) for the embedded images plus the raster fallbacks together. A fallback renders the whole canvas, so a 1920×1080 canvas affords 64 of them and an 8000×5000 canvas four |

An SVG over a budget imports with `svg_mode: "appearance"` instead, which draws the whole file as one image.

**PDF.** A page's text objects become live text layers with their text, size, colour, position and rotation;
consecutive lines of one style that share a left edge, centre or right edge become one multi-line layer, and a text
outline pass becomes the layer's `stroke_color` and `stroke_width`. Fonts are matched as described under
[PDF fonts](#pdf-fonts) below. Path objects become path shape layers (fill and even-odd
fill, stroke, width, caps, joins, dashes); a stroke painted right after a fill of the same path joins that layer, and
so does one that runs half its width inside the fill's outline (how Vixl writes an inside stroke), which becomes
`stroke_align: "inside"`.
Image objects become image layers at their position, size and rotation. Shadings, clipped objects, patterns,
mirrored text and other content Vixl cannot represent are drawn, run by run in stacking order, as image layers
(listed in `rasterized`). Into a document without layers the page size becomes the canvas and a full-page backdrop
its background (white otherwise). A PDF Vixl exported maps back to the pixels it was made at (it records `VixlDPI`);
other PDFs map one point to one pixel, and `dpi` applies to `appearance` imports only. Rotated pages, form fields,
annotations, blend modes and transparency groups are not read as such: rotated pages import as one image, and
the others as what pdfium reports for each object.

Untrusted PDF is charged while it is read too. One import reads at most 20,000 objects (the contents of a form
XObject count wherever the form is drawn, and forms nest at most 16 deep), 2 million path and clip segments (100,000
in one path), 8 MiB of text (1 MiB in one string, checked against the size pdfium reports before a buffer is
allocated) and 64 runs of objects drawn as images. The pixels of the images it decodes and of those runs (each
renders the whole page) share `Limits.max_load_pixels`, as for SVG. A page over a budget fails with
`resource_limit` before the work is done; import it with `svg_mode: "appearance"`.

### SVG fonts

An SVG that is not Vixl's own names fonts by family. `font_map` (CLI `--font-map SRC=NAME`, REST `font_map=SRC=NAME`) maps those families to registered fonts or roles, first, exactly as for PDF, and fails with `missing_font` for an unregistered target. Vixl's own SVG names its fonts by identity and ignores `font_map`; `install_fonts` applies to it: a Google Fonts style the font cache lacks may be downloaded, never with `VIXL_OFFLINE=1`.

`install_fonts` is on for the command line (`vixl import FILE.svg`; `--no-install-fonts` turns it off) and off for
every other caller (MCP, REST, Host and Python) unless the call passes `install_fonts: true`: a served import makes
no network request by default, and a font that is not in the font cache falls back to the bundled face with a
warning that names it. The Vixl document in an SVG may name at most `Limits.max_load_fonts` fonts (64); with more,
none is looked up and the SVG's visible elements are imported instead, with a warning. Records that name the same
Google Fonts style share one lookup.

### PDF fonts

A PDF embeds only the glyphs it uses (a subset), so its fonts cannot be registered as they are. Each PDF font is
found again, in this order:

1. `font_map`: `{"Literata": "literata-400", "Literata Bold": "literata-700"}` maps a PDF family (with `Bold`,
   `Italic` or `Bold Italic` for a style) to a font registered in the document or a role such as `heading`. CLI:
   `--font-map SRC=NAME`, repeatable. A target that is not registered fails with `missing_font`.
2. A font the document registers under that family name in the same style.
3. For a PDF Vixl exported: its document information lists each embedded face (`VixlFonts`: BaseFont to family,
   weight, italic and the SHA-256 of the whole font file). The same file already in the document is used, then the
   style from the font cache (`VIXL_FONT_CACHE`), which is registered as `family-weight[-italic]`. For other PDFs the
   family and style the PDF names are looked up in the font cache.
4. With `install_fonts: true` (CLI `--install-fonts`), a Google Fonts download. Nothing is downloaded by default,
   and with `VIXL_OFFLINE=1` the download is refused and reported as a warning.
5. A registration of the family in another style, or the bundled DejaVu Sans when the PDF names it (an embedded
   Noto Sans is found in the cache or downloaded and registered, since text in the bundled proofing face counts as
   type still to choose).

Anything else uses the document's default face, with a warning. The result's `fonts` lists one
`{source, used, how}` entry per PDF font, where `how` is `mapped`, `registered`, `cache`, `installed` or `default`;
only `default` entries warn. Registered fonts and the imported layers are one revision.

<!-- docs-test: skip needs a PDF file and registered Literata fonts -->
```bash
vixl import report.pdf --font-map "Literata=literata-400" --font-map "Literata Bold=literata-700"
```

Mapping changes the face, not the layout: line breaks and widths follow the mapped font. When the exact appearance
matters, import with `svg_mode: "appearance"` (one image), or keep the `.vixl` or SVG master, which carry the
document itself.

## Importing a layered PSD

```bash
vixl -p poster.vixl import design.psd
vixl -p poster.vixl import design.psd --svg-mode appearance --name reference
```

`vixl import FILE.psd` (an `import-document` step with a `.psd` path or `format: "psd"`, REST
`POST /import?format=psd`, Python `import_document(project, data, "psd")`) reads a layered Photoshop file with
Vixl's own reader (no extra package) and adds it as one revision:

| In the PSD | In Vixl |
| --- | --- |
| Pixel layer | An image layer at its position, with its name, opacity (fill opacity multiplied in) and visibility |
| Layer group | A group with the same members, in the same order |
| Blend mode | `normal`, `multiply`, `screen`, `overlay`, `darken`, `lighten`, `difference`, Linear Dodge (`add`) and `subtract`; any other draws as `normal` and is listed |
| Layer mask | The layer's mask (a disabled mask stays disabled); a mask that hides nothing is dropped |
| Type layer, smart object, shape layer | An image of the pixels the file stores for it; a type layer's text, font, size and colour are listed under `text` in the result |
| Adjustment layers, fill layers without pixels, layer effects, clipping to the layer below, vector masks, a group's mask, mask density and feather, pass-through blending of a group's layers | Not applied; each is listed under `not_applied` as `{layer, reason}` |

Into a document without layers the PSD's size and resolution become the canvas; otherwise its layers arrive as
one group called `name` and the canvas stays. `svg_mode: "appearance"` imports the file's merged image as one
layer, which is the import to use when `not_applied` says the layers alone do not look like the file; a PSD
without pixel layers imports that way by itself.

**Supported files.** PSD (version 1), 8 bits per channel, RGB, with raw or RLE (PackBits) channel data: what
Photoshop, Photopea, GIMP, Affinity and Krita write for an ordinary RGB document. PSB, 16- and 32-bit, CMYK,
greyscale, indexed and Lab files, and ZIP-compressed channels, fail with `unsupported_psd` and say what to
convert.

**Limits.** A PSD is untrusted input. The file is at most the asset byte limit (64 MiB), it has at most 4,096
layers, the canvas and each layer stay inside the dimension and pixel limits, and the canvas, all layers and
all masks together stay inside the load limit of 160 million pixels. These are checked from the sizes the file
declares, before any pixel buffer exists. A length that points past the end of the file, a compressed row that
would decode past its width or an unclosed group fails with `invalid_psd`; a limit fails with `resource_limit`.
A failed import leaves the document unchanged.

## Check state and a quote before export

Run `vixl check` before delivery. File exports and previews report the last check's revision and scope, or say it
is stale/not run. CLI file output shows a short check line. Use `export FILE --strict` to run a fresh check and
refuse a failing design before writing. Use `--no-check-status` only to hide the status line.

`export FILE --dry-run` returns page and megapixel units without writing; a timeline export also reports frames
and duration. A quote over the service limits returns `within_limits: false`. Reduce scale, pages or frame range
before running it. Byte size is unknown until encoding; vector fallback counts are estimates.

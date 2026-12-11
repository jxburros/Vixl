# Color language and print output

[Documentation home](../../README.md) · [Getting started](../../getting-started.md) · [Visual gallery](../../gallery.md)

Vixl documents are RGBA8 sRGB. Every color field accepts a rich color language that resolves to sRGB, and print output is separated to CMYK when you export. This keeps editing simple and predictable while still producing press-ready files.

## Writing colors

Anywhere a color is accepted (`color`, `fill`, `stroke`, gradient stops, swatches, keyframes, layout overrides), you can write:

| Form | Examples |
| --- | --- |
| Names | `tomato`, `rebeccapurple` (148 CSS names) and 938 public-domain [xkcd survey](https://xkcd.com/color/rgb/) names such as `dusty rose`, `sage green` or `xkcd:green`. CSS names win when both define a name. |
| Hex | `#abc`, `#abcd`, `#aabbcc`, `#aabbccdd` |
| sRGB | `rgb(37 99 235)`, `rgb(37, 99, 235, 0.5)`, `rgba(…)`, `rgb(14% 39% 92% / 50%)` |
| Cylindrical | `hsl(220 83% 53%)`, `hsv(…)`/`hsb(…)`, `hwb(220 15% 8%)` |
| Perceptual | `lab(45 20 -70)` (CIE Lab, D50 as in CSS), `lch(45 72 290)`, `oklab(0.55 -0.02 -0.19)`, `oklch(0.55 0.2 263)` |
| Wide gamut | `color(display-p3 1 0 0)`, `color(rec2020 0 1 0)`, `color(srgb-linear …)`, `color(xyz-d65 …)`, `color(xyz-d50 …)` |
| Print | `cmyk(0 100 100 0)`, `cmyk(0%, 100%, 100%, 0%)`, `device-cmyk(0.2 0 0 0.2 / 50%)`. Plain numbers above 1 are read as percentages. |
| Other | `gray(50%)`, `kelvin(2700)` (blackbody light, 1000–40000 K), `transparent` |
| Mixing | `color-mix(in oklab, red 30%, blue)` with spaces `srgb`, `srgb-linear`, `oklab`, `oklch`, `lab`, `lch`, `hsl`, `hwb`, `xyz` |
| Modifiers | `lighten(c, 10%)`, `darken(c, 10%)`, `saturate(c, 20%)`, `desaturate(c, 50%)`, `mix(a, b, 25%)`, `tint(c, 30%)`, `shade(c, 30%)`, `tone(c, 30%)`, `alpha(c, 0.5)` (also `fade`/`opacity`), `rotate(c, 30deg)` (also `spin`/`hue-rotate`), `complement(c)`, `invert(c)`, `grayscale(c)`, `readable(bg[, candidates…])` |
| Swatches | `@brand`, and swatches inside expressions: `mix(@brand, white, 20%)`. A swatch may be defined from another swatch, so one definition can retint a whole document. |

Lightness and saturation modifiers work in OKLCH, so they look even across hues. Colors outside sRGB (wide-gamut, extreme Lab/OKLCH) are gamut-mapped by reducing chroma at constant lightness and hue, not by clipping. Unknown names suggest close matches.

## Color tools

```bash
vixl color '#2563eb'                          # hex, rgb, hsl, hwb, oklch, lab, cmyk, names, contrast
vixl color convert 'oklch(0.7 0.15 30)' --to cmyk   # a colour outside sRGB reports `clipped` and a warning
vixl color harmony '#2563eb' --scheme triadic  # complementary, analogous, triadic, split-complementary,
                                               # tetradic, square, monochromatic, tints, shades, tones
vixl color scale '#2563eb'                     # 50–950 ramp; the base keeps its own step
vixl color scale '#1f6f50' '#f4efe6' --count 5 --space oklch  # 5 steps from the first colour to the last
vixl color mix '#2563eb' white --amount 0.3 --space oklch
vixl color contrast white '#2563eb'            # WCAG ratio with AA/AAA verdicts
vixl color names sage                          # search names
```

Operations that store colors in the document:

```json
{"type": "palette-generate", "name": "brand", "color": "#2563eb", "scheme": "scale"}
{"type": "palette-generate", "name": "pair", "color": "@brand-500", "scheme": "split-complementary"}
{"type": "swatch", "name": "brand-soft", "color": "mix(@brand-500, white, 70%)"}
```

`scale` creates `brand-50` … `brand-950`; harmonies create `NAME-1` … `NAME-n`. MCP agents use `vixl_reference('color', name='#2563eb')` (with `action`, `scheme`, `to` …); REST clients `POST /color`.

## Print output

Start print work from a physical size so the canvas carries dpi, bleed and a safe area:

```bash
vixl new letter --bleed -o flyer.vixl          # 2625 × 3375 px: 8.5 × 11 in at 300 dpi + ⅛ in (37.5 px) bleed
# The bleed is kept to the half pixel, so trim + 2 × bleed is exactly the physical size. The trim-* guides sit
# exactly on the trim (37.5); the safe-* guides round inward to whole pixels (37.5 + 56 = 93.5 becomes 94).
vixl new business-card --bleed --landscape -o card.vixl
```

**A printer's own template.** When the printer or a print-on-demand service supplies a template (a PNG or PSD with
dashed lines for the trim, each panel's safe area, a barcode keep-out and the folds), import it instead of
measuring it: `vixl guides-import template.png --color '#00a651=safe' --color '#ed1c24=keep-out' --color
'#00aeef=fold'` writes those lines as guides with roles, `vixl check` (the `safe_area` check) then reports ink
outside a panel's safe area, inside the keep-out and text crossing a fold, and `--save NAME` keeps them as a guide
set for the next document of that product (`vixl guide-set NAME`). See
[a printer's template](../layout/guides.md#a-printers-template-guide-roles).

Export formats:

| Output | Command |
| --- | --- |
| PDF (RGB) | `vixl export flyer.pdf` |
| CMYK PDF/TIFF/JPEG | `vixl export flyer.pdf --cmyk`, `vixl export flyer.tif --cmyk --ink-limit 300` |
| CMYK PDF as one image per page | `vixl export flyer.pdf --cmyk --pdf-content raster` |
| Press separation with the printer's profile | `vixl export flyer.pdf --cmyk --icc ISOcoated_v2.icc --intent relative` |
| Soft proof (how print will look) | `vixl export proof.png --proof [--icc PROFILE.icc]` |
| Explicit resolution metadata | `--dpi 300` (defaults to the canvas dpi × scale; a TIFF of a canvas without a dpi gets 72 dpi × scale) |

Without a profile, CMYK uses a predictable device-naive separation with gray-component replacement: `--black-generation` (0–1, default 1, full GCR) and `--ink-limit` (total area coverage in percent) control it. With `--icc`, LittleCMS converts sRGB to the profile's CMYK with the chosen rendering intent (`perceptual`, `relative`, `saturation`, `absolute`) and embeds the profile in TIFF and JPEG files; the profile decides black generation, and `--ink-limit`, when given, still caps total coverage by reducing C, M and Y. Vixl does not bundle press profiles; use the one your printer supplies. Alpha is flattened onto `--background` (white by default).

**CMYK PDFs keep vectors.** A CMYK PDF is vector by default, as an RGB one is: text stays real, embedded-font text, shapes and paths stay paths, and gradients stay PDF shadings, with their colours written as DeviceCMYK (`k`/`K` operators and CMYK shading functions) instead of RGB. Only what PDF cannot draw (effects, layer styles, masks, blend modes and the like, listed under `raster_fallbacks`) and image layers become images, and those are CMYK images with a soft mask where they are translucent. Vector colours go through the same separation as images (the `--icc` profile or GCR with `--black-generation` and `--ink-limit`), so a vector page and a raster page of one document print the same ink; with a profile, pure `#000000` text and shapes stay 100% K instead of the profile's rich black. TrimBox and BleedBox are kept and the file is deterministic. `--pdf-content raster` writes one CMYK image per page when you want the whole page flattened. A blend mode or adjustment layer makes its page one image (`raster_fallbacks` names it). Vixl does not write PDF/X, an OutputIntent or spot colors.

`vixl check --checks print` reports:

- total ink coverage above `--ink-limit` (default 300%), with the affected region;
- raster images below `--min-ppi` (default 200) at the canvas dpi;
- type smaller than 6 pt;
- text outside the live area (bleed + safe inset);
- layers that stop at the trim instead of extending into the bleed;
- artwork that reaches a cut dieline without continuing the bleed past it, and dielines that would export as
  pixels (see [dielines](#dielines-cut-fold-and-perforation-lines)).

## Dielines: cut, fold and perforation lines

A dieline is the drawing a cutter or die maker works from: where the knife cuts, where the sheet is creased and
where it is perforated. In Vixl it is an ordinary stroked shape layer that carries a role, `dieline: "cut"`,
`"fold"` or `"perf"`. On screen and in image exports it draws as the stroke it is. The role changes how it is
exported to PDF and what the print check verifies.

Three operations write dielines:

| Operation | What it draws |
| --- | --- |
| [`die-cut`](../shapes/vector-paths.md#constructive-paths) | A cut line around the ink of the target layers, grown by a distance (a sticker or label outline). |
| `dieline` | Marks shape layers you drew (`targets`) as cut, fold or perf lines, or adds a line through canvas `points` (`closed` for an outline). `kind: "none"` makes a layer an ordinary shape again. |
| `dieline-net` | A whole packaging net from the finished size: `folded-card` (a sheet in 2–8 equal panels), `sleeve` (glue flap, front, side, back, side) or `box` (a straight tuck-end carton). One cut layer (`NAME-cut`, a single closed outline) and one fold layer (`NAME-fold`). |

```bash
vixl new 2700x2700 --dpi 300 --background white -o carton.vixl
vixl -p carton.vixl dieline-net box --width 60 --height 90 --depth 25 --unit mm
vixl -p carton.vixl dieline --points 300,200 900,200 --kind perf --name tear-strip
vixl -p carton.vixl check --checks print
vixl -p carton.vixl export carton.pdf --cmyk            # artwork and dielines, each on its own plate and layer
vixl -p carton.vixl export carton-die.pdf --dielines only
vixl -p carton.vixl export carton-art.pdf --cmyk --dielines exclude
```

`dieline-net` centres the net on the canvas (or puts it at `x`, `y`), takes sizes in `px`, `mm`, `cm` or `in`
(physical units need a canvas dpi) and refuses a net that does not fit: make the canvas the net's size plus the
bleed on every side. Its result lists every panel with its canvas box (`dieline_net[0].panels`: `front`, `back`,
`side-1`, `side-2`, `glue-flap`, and for a box `top`, `top-tuck`, `bottom`, `bottom-tuck`), so artwork can be
placed panel by panel. For a box, `flap` and `tuck` set the glue flap width and the tuck flap length.

**The look.** `dieline` gives the layers it marks the conventional appearance: no fill, a 1 px line, magenta
`#ec008c` for a cut, dashed cyan `#00aeef` for a fold and dotted orange `#f7941d` for a perforation. `stroke`
and `stroke_width` override it, and `restyle: false` keeps a layer as you drew it. The colours are for people; the
PDF does not depend on them.

**PDF: separate plates and layers.** Each dieline is drawn in a named spot colour (a `/Separation` colour space)
set to overprint, inside an optional content group (a PDF layer) of the same name:

| Role | Spot colour and PDF layer |
| --- | --- |
| `cut` | `CutContour` |
| `fold` | `Crease` |
| `perf` | `PerfCutContour` |

Printers and cutters name these differently, so `spot` on `dieline` or `die-cut` sets the name a layer exports
under (`"spot": "Thru-cut"`). Lines that share a name share one plate and one layer. The artwork stays in process
colour outside every group, so prepress can switch the dielines off, print them as their own plate, or send that
plate to the cutter, and because they overprint, they never knock a white line out of the art. Fold and
perforation dashes are real dashed strokes along the centre line, not outlined pieces. The export report lists what
was written under `dielines` (`{"CutContour": {"kind": "cut", "layers": 1}, ...}`), and a delivery spec can
require the names: `vixl check-file carton.pdf --spec '{"spot_colors": ["CutContour", "Crease"]}'`.

A page that exports as one image (`--pdf-content raster`, or a page with blend modes or adjustment layers) still
gets its dielines as vector strokes on top of an image drawn without them. A dieline layer that itself needs
pixels (an effect, a mask, a blend mode, a group with opacity around it) cannot be kept apart, and the print check
says so (`dieline-flattened`).

**Leaving them out.** `--dielines exclude` (`dielines="exclude"` in `vixl_export`, REST and Python) exports the
artwork alone and `--dielines only` the die drawing alone on an empty page, for PDF, SVG, HTML and image exports
of one page. Other formats (PowerPoint, PSD) take the layers as they are: hide them first.

**Other formats.** In PNG, JPEG, WebP and TIFF a dieline is a visible stroke unless excluded; there are no plates
in an image. In SVG it is the same stroke, with `data-vixl-dieline="cut"` (or `fold`, `perf`) on its group. In
PowerPoint and PSD it is an ordinary shape or pixel layer. In every format it stays unfilled.

**Bleed past the cut.** `vixl check --checks print` looks at every cut line that encloses an area. Where artwork
reaches the line (ink within 2 px inside it), the artwork has to continue the bleed distance outside it,
because a cutter drifts; where the artwork stays clear of the line (a sticker with a white border) nothing has to
bleed. White counts as paper, not ink. The bleed is the line's own `bleed` (pixels, set by `dieline`, `die-cut` or
`dieline-net`), else the canvas bleed, else 1/8 inch at the canvas dpi (72 without one).

| Finding (`check: print`) | Severity | Meaning |
| --- | --- | --- |
| `dieline-bleed` | warning (review) | Artwork reaches a cut line and stops short of the bleed. `region` is the bare area, `bare` the share of the required bleed that has no ink; the message says when the cut is closer than the bleed to the canvas edge. |
| `dieline-flattened` | warning (review) | A dieline layer would export as pixels (`reason`), so it cannot go on its own separation. |
| `dieline-fill` | warning (review) | A dieline layer has a fill. |
| `dieline-open` | info | A cut line encloses no area (a slit, an open path), so bleed past it is not checked. |

The `overlap` check does not report a dieline crossing artwork or text.

**Limits.** The nets are three simple parametric constructions for proofs and short runs: no locks, thumb cuts,
hang tabs, crash-lock bottoms or board-thickness allowances, and no library of standard carton styles. Other
structures are drawn as paths and marked with `dieline`, or imported as an SVG and marked. Fold lines are not
checked against the artwork (use [role guides](../layout/guides.md#a-printers-template-guide-roles) for safe areas
and folds). Dielines are the only spot colours Vixl writes.

## Accessibility and color vision

`--simulate protanopia|deuteranopia|tritanopia|achromatopsia` (CLI export/render), `simulate=` (MCP preview/export) and `vixl check --checks color_vision` use Machado et al. (2009) matrices to show or detect text whose contrast collapses for color-blind readers, and chart series whose colors merge (mark a chart that also uses labels or patterns with `layer-intent color_vision_safe`). Fix such text with a lightness difference, not a different hue.

## Boundaries

Documents remain 8-bit RGBA sRGB: there is no CMYK editing, spot colour for artwork, overprint control for artwork, trapping or high-bit-depth pipeline. The exception is [dielines](#dielines-cut-fold-and-perforation-lines): cut, fold and perforation lines export to PDF as named, overprinting spot colours on their own layers. CMYK values written in documents are converted to sRGB, so exact plate values are not preserved through export; use an ICC profile for accurate separations. The one separation Vixl writes is the flat-ink film positives of the mockup workflow's [`print-art`](../output/merch-mockups.md#print-ready-art) action (a design posterized to N inks, plus a white underbase): they are not named spot-colour plates, and there is no overprint or trapping there.

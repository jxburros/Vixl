# Typography: catalog, pairings and installs

[Documentation home](../../README.md) · [Getting started](../../getting-started.md) · [Visual gallery](../../gallery.md)

Vixl bundles Noto Sans (`NotoSans-Regular.ttf`) only as a proofing fallback, so text renders before anyone has chosen type. Characters a font lacks fall back to the document's `font-fallbacks`, then to the bundled Noto Sans, DejaVu Sans, Noto Sans Symbols, Noto Sans Symbols 2 and Noto Sans Math, so mixed Latin, Greek, Cyrillic, Arabic, Hebrew and symbol text draws without empty boxes offline. CJK, Devanagari and Thai are not bundled (those faces are large): they draw from a matching face already on the machine, else an apply that sets such text says so in its `warnings`, naming the scripts and the `font-cover` step that fixes them (see [Scripts the bundled fonts do not draw](#scripts-the-bundled-fonts-do-not-draw)). DejaVu Sans was the proofing face before Noto Sans and stays bundled: see [Keeping DejaVu Sans](#keeping-dejavu-sans). Design type comes from a researched catalog and is downloaded only when you ask. The default `fonts` check warns while any text still uses the fallback (a fix-level finding, so `check.passed` stays false until real type is installed), and an apply that asks for the `heading` or `body` role before the document has typography says so in its `warnings`. Pass `font_pairing` to `vixl_document(action='create')` (or call `font-pair`) to give the roles real typefaces.

## The catalog

127 open-licensed families: 107 from Google Fonts (OFL, Apache, UFL): neo-grotesque, grotesque, geometric and humanist sans; old-style, transitional, didone, slab and glyphic serifs; monospace, display, handwriting and blackletter; and Noto families for Japanese, Simplified and Traditional Chinese, Korean, Arabic, Devanagari and Thai. Each entry records its classification, verified weights and italics, x-height, width, stroke contrast, era, mood, suitable roles, best uses, misuse cautions and a note on its character. Every Google Fonts family, weight and italic was checked against the Google Fonts CSS API. `scripts/verify_fonts.py --check src/vixl/data/fonts.json src/vixl/data/font-pairings.json` repeats the check.

The other 20 are the **Vixl Originals** (`"source": "vixl"`, OFL 1.1), typefaces drawn with Vixl's own [font maker](custom-fonts.md) from shared glyph skeletons: Orbit (geometric sans), Bolt (geometric black), Hairline, Tessera (squarish techno), Facet (chamfered condensed), Block (square heavy), Mono (rounded monospace), Slab (slab serif), Bubble (fat rounded), Quill (high-contrast serif), Nib (broad-nib italic), Marker and Sketch (hand-drawn), Inline, Neon (hollow tubes), Marquee (dotted bulbs), Pixel, Matrix and Scanline (5 x 7 bitmaps) and Slice. Each has one weight and covers printable ASCII, so use them for headings and display text and pair them with a catalog text face for long or non-English copy. They install like any family (`vixl font install "Vixl Orbit"`), but from the pinned `fonts` content pack instead of Google Fonts; see [Installing](#installing). Their sources, masters and specimens are in the [VixlPacks repository](https://github.com/jxburros/VixlPacks/tree/main/fonts/originals).

```bash
vixl fonts --category serif            # or a classification: --category didone
vixl fonts --role heading --mood playful
vixl font show "Space Grotesk"         # full entry plus the pairings that use it
```

## Pairings

96 curated heading/body pairings: the original 60, 16 tiered ones (4 safe, 8 bold, 4 avant-garde; `tier` in each entry) and 20 that use the Vixl Originals (`vixl-…`; 6 bold, 14 avant-garde). They are described by their relationship (`contrast` of classification, `superfamily`, or `concord`), mood and best uses, a one-line reason they work, a caution and, where one exists, a published source. Single-family pairings get weight contrast from one family.

```bash
vixl font pairings --mood editorial --for reports
vixl font pairing dm-serif-dm-sans     # why it works, and the caution
vixl font principles                   # the full guide on choosing and combining type
```

The guide, `vixl font principles` (MCP: `vixl_reference('fonts', options={view: 'principles'})`), covers:

- **Classification:** Vox-ATypI and the sans subclasses.
- **Eight pairing principles:** contrast of classification without contrast of everything, matching x-height, shared construction or era, superfamilies, two families at most, fixed roles, and weight contrast.
- **Role assignment:** which faces suit headings, body, captions, UI, numerals and code.
- **Size and spacing:** leading, measure and tracking.
- **Where faces stop working:** display and script faces only at size, thumbnail legibility, and multilingual coverage.
- **Choosing at random:** pick the pairing first, then a palette whose mood fits it.

Layouts set their text on the `heading` and `body` roles when the document has typography, so a later `font-pair`, `font-install --role` or `style-use` reaches it; a layout applied before any typography sets its text on the proofing fallback, and `font-pair` then restyles it (since 0.35). `apply_to: "fallback"` (the default) gives such text the role its layout meant (heading for headlines, body for the rest) and keeps a face set by hand; `apply_to: "roles"` puts every layout layer on its role whatever face it had; `apply_to: "new"` changes nothing existing. The result lists the layers under `restyled`, counts `still_fallback` and says so in `note`; the `fonts` check's fallback warning names the exact step under `fix` with the pairing the layout chose (CLI `vixl font pair NAME --apply-to fallback`).

## Default size and leading

Text without a `size` uses the body size of the document's type scale (the `body` character style that `type-scale`
and layouts define), else about 2.6% of the canvas short side on screen, or a readable point size in print: 28 px on
1080×1080, 104 px on 4000×4000. The apply result lists filled-in values under `defaults`.

Leading is one rule everywhere (plain text, rich text, text flows, layouts and diagram labels): a line height as a
multiple of the font size, by text stage.

| Stage | Line height | Used for |
| --- | --- | --- |
| display | 1.0 | Display type, about 2.8 × body and up |
| heading | 1.1 | Headlines and titles |
| lead | 1.35 | Subtitles and lead paragraphs |
| body | 1.45 | Running text |
| caption | 1.3 | Captions, labels, footnotes |

Plain text stores it as `line_height` and the matching `spacing` (pixels added to the font's own line pitch, which is
negative for tight display type); a later size or font change keeps the multiple. `spacing` in pixels overrides it.
Layers saved before 0.23 keep their stored spacing.

## Text stages

Text is set on a ladder of ten stages. Each stage has a font role, a type-scale step, a line-height entry and an
optional case (craft `type_stages` in the house style):

| Stage | Font role | Type-scale step | Line height | Case |
| --- | --- | --- | --- | --- |
| display | heading | display | display (1.0) | |
| h1 | heading | headline | heading (1.1) | |
| h2 | heading | title | heading (1.1) | |
| h3 | heading | subhead | heading (1.1) | |
| subtitle | body | lead | lead (1.35) | |
| lead | body | lead | lead (1.35) | |
| body | body | body | body (1.45) | |
| caption | body | caption | caption (1.3) | |
| citation | body | caption | caption (1.3) | |
| label | body | caption | caption (1.3) | upper |

`text` and `text-set` take `stage` (alias `role`): the stage's font, size (from the document's type scale, else the
body size and a perfect-fourth scale), line height and case fill whatever the operation leaves out. Fonts follow
roles, so two fonts cover the whole ladder; to spread three or four, register a face for a role or a stage:
`{"type": "font-register", "name": "anton-400", "role": "h1"}` gives h1 its own face, and any lowercase role name
(`accent`, `hand`, `mono`) can be registered and named in `font`. A workspace brand maps stages onto its roles with
`stages` (see [brands](../layout/brands.md#font-roles-text-stages-and-extra-colours)). Text that follows a role or stage
changes face when that role is registered again.

Without `font` or `stage`, new text takes the stage its size reads as once the document has typography: from the
title step (h2) up a heading stage in the heading face, below it lead, body or caption in the body face. Markdown
headings (`#`, `##`, `###`) in rich text and text flows use the h1–h3 stage fonts (the heading face, set at its own
weight rather than synthesized bold). Layout slots use the stages too: display, headline (h1), title (h2), subhead
(subtitle), lead, body, caption and label slots take a stage's own face when the document maps one. Before any
typography is set, stages keep the proofing font. Templates may name a role or stage in `font`, or set `stage`.

## Installing

```bash
vixl font pair dm-serif-dm-sans        # heading + body; or: vixl font pair random --mood warm
vixl font install "Fraunces" --weight 700 --role heading
vixl font use dm-sans-400 --role body  # reassign an installed font
vixl font list                         # registered fonts, the document typography and the text stages
vixl font system                       # fonts installed on this machine (any of them works by name)
```

Installs fetch one static TTF per style from the Google Fonts CSS API (`fonts.gstatic.com`, HTTPS only, bounded size). Any Google Fonts family works, not only catalog entries. A Vixl Original comes from the `fonts` content pack instead: the archive downloads once from the pinned VixlPacks commit, is checked against its SHA-256 (`vixl.packs`), and its face is copied into the font cache; `VIXL_FONTS_PACK` points at a local `fonts.zip` for offline machines. Files are validated and cached in `~/.cache/vixl/fonts` (set `VIXL_FONT_CACHE` to move it), then embedded in the document and registered as `family-weight` (for example `dm-serif-display-400`). A saved `.vixl` file therefore renders anywhere without the network. `font pair` and `--role` set `state.typography`, and layouts use it for headings and body unless you pass `font`/`display_font`. The structured operation is `{"type": "font-register", "name": "dm-sans-400", "role": "body"}`.

**Body italics.** `font pair`, and `font install` with `--role body`, also fetch the italic of a body face that is a
catalog text face with an italic (one more file, registered as `family-weight-italic`, such as
`source-sans-3-400-italic`), so italic rich text in body copy draws the real italic instead of a slanted roman. The
result names it under `body.body_italic` (`font install`: `body_italic`) with its `origin`; when it cannot be fetched
(offline, not in the cache) the pair still succeeds and `body_italic.skipped` says why. Rolls and new documents
install the two styles only. Installs are static files: optical sizes (`opsz`) are not used and are not planned: no catalog face is variable, so a text size never selects an optical instance.

Each install reports where the font came from, so agents and CI can verify offline behaviour: `source.origin` is `cache` (served from `source.cache_file` with no network), `pack` (a Vixl Original read from the `fonts` content pack; `source.member` names the file) or `download` (with the Google Fonts stylesheet in `source.stylesheet` and the font file in `source.url`; `cache_file` is the copy it was stored as, or null when the cache is not writable). `source.cache_dir` is the cache directory and `source.cache_dir_from` says whether `VIXL_FONT_CACHE` or the default chose it. `family`, `weight`, `italic` and `name` give the resolved style, and `file` names the embedded asset (`fonts/<sha256>.ttf`), its byte size and hash. `font pair` returns this for both the heading and body fonts plus `origin` (`cache`, `download` or `mixed`); an applied roll (the `roll` step of `vixl_apply`, `vixl roll --apply`) returns the same under `fonts`. `source.bundled_fallback` is always false: a font that cannot be downloaded or found in the cache fails with `font_download_failed` (or `unknown_font`), and the bundled proofing face is never substituted silently. To run offline, pre-fill the cache (or set `VIXL_FONT_CACHE` to a directory holding `family-weight[-italic].ttf` files such as `inter-400.ttf`) and check for `origin: "cache"`. Set `VIXL_OFFLINE=1` (or start the server with `--offline`) to make sure nothing is downloaded: a style that is not in the cache then fails with `network_disabled` instead of reaching Google Fonts, and font imports from a URL are refused the same way.

### Scripts the bundled fonts do not draw

The bundled faces cover Latin, Greek, Cyrillic, Arabic, Hebrew, symbols and math. Devanagari, Chinese, Japanese, Korean and Thai need a face that covers them. When no document font does, text draws them from a matching face already on this machine, without the document registering it:

- the `cjk` content pack: `VIXL_CJK_PACK` names a font file, or a zip of font files named like the font cache (`noto-sans-sc-400.ttf`);
- the font cache (`VIXL_FONT_CACHE`): every style of the script's catalog Noto face that `font-cover` or `font install` left there (Noto Sans SC, JP, KR, Devanagari or Thai; for Han, a Traditional Chinese, Japanese or Korean face serves too).

A render never downloads one. The document does not embed such a face, so the apply warns that the characters would be empty boxes on another machine and names the step that embeds it, and `vixl check` reports a `fonts` warning; exports draw it like any fallback face (a PDF embeds the subset it draws, SVG draws outlines, PPTX names the face). With no face on the machine either, the characters draw as empty boxes: the apply returns one warning per layer naming the scripts with a sample of the characters and the exact `font-cover` step and command, and `vixl check` reports them as a `fonts` error.

One step fixes it: `font-cover` installs the catalog Noto face for each script no available font draws and appends it to `font-fallbacks` (existing fallbacks stay first). It uses the font cache first; a download honours `VIXL_OFFLINE`, and when a face is neither cached nor downloadable nothing is changed and the error (`network_disabled` or `font_download_failed`) names the families under `families`. Without arguments it covers every text layer's characters; `text` covers given characters and `scripts` names the scripts (`Devanagari`, `Han`, `Hiragana/Katakana`, `Hangul`, `Thai`, `Arabic`, or `japanese`, `chinese`, `korean`, `hindi`). Han text with kana gets Noto Sans JP, Han alone Noto Sans SC (Noto Sans TC is in the catalog for Traditional Chinese: install it and list it yourself).

```bash
vixl font cover                        # every text layer's uncovered scripts
vixl font cover --script Thai --script Hangul
```

In a batch: `{"type": "font-cover"}`. The result lists the `scripts`, the `families`, each `installed` face with its `origin` (`cache` or `download`) and the new `font_fallbacks`. Without arguments it also embeds the faces text draws only from the machine. The manual route is the same as for any face: `font install "Noto Sans JP"`, then `{"type": "font-fallbacks", "fonts": ["noto-sans-jp-400"]}` (the list replaces the previous one; repeat its entries to keep them).

### Keeping DejaVu Sans

Noto Sans replaced DejaVu Sans as the proofing face; DejaVu Sans stays bundled, after Noto Sans in the fallback order. Layers that name `DejaVuSans.ttf` (text without a chosen font in documents saved while it was the proofing face) keep drawing it, and the [conversion kit](../../reference/converting.md)'s `preserve` look writes it into the chart, table and diagram recipes of documents saved before 0.27 (recipes in later documents that name no face redraw in Noto Sans on their next edit). To set new text in it, name it on the layer (`"font": "DejaVuSans.ttf"`), or embed it as a role's face:

```json
[{"type": "font-register", "name": "dejavu", "asset": "DejaVuSans.ttf", "role": "body"},
 {"type": "font-register", "name": "dejavu", "role": "heading"}]
```

`font-register` embeds a bundled face named as its `asset` (`NotoSans-Regular.ttf` or `DejaVuSans.ttf`) like an imported file. The `fonts` check reports text in either bundled face as the proofing fallback, and text in a registered (embedded) copy as chosen type.

### Fonts installed on this machine

Any font installed on the machine works by name, as in other design apps. Vixl finds the same fonts other programs
see: on Linux and BSD through fontconfig (`fc-list`, so the directories in your `fonts.conf` count), or, without
fontconfig, `/usr/share/fonts`, `/usr/local/share/fonts`, `~/.local/share/fonts`, `~/.fonts` and
`$XDG_DATA_DIRS/fonts`; on Windows from the font registrations in the registry (machine and per-user, so fonts
installed for one user outside `%WINDIR%\Fonts` count) plus `%WINDIR%\Fonts` and
`%LOCALAPPDATA%\Microsoft\Windows\Fonts`; on macOS from `/System/Library/Fonts`, `/Library/Fonts` and
`~/Library/Fonts`. `VIXL_FONT_DIRS` adds directories (separated like `PATH`) searched first. `.ttf`, `.otf`, `.ttc`
and `.otc` files are read; every face of a collection and every named instance of a variable font is a style.

```bash
vixl font system                       # installed families with each style's weight, slope, PostScript name, file
vixl font system georgia --styles      # filter; --styles lists only the style names; --refresh probes again
vixl text "Quarterly report" --font "Georgia Bold Italic"
```

A text layer's `font` (and `display_font`, a rich-text span's `font`) takes:

- a family, `"Georgia"` (its regular face);
- a family and a style, `"Georgia Bold Italic"`, `"Inter SemiBold"`, `"Inter 600 Italic"`;
- a full or PostScript name, `"Georgia-BoldItalic"`;
- a font file name, `"georgia.ttf"`;

all compared ignoring case, spaces, hyphens and underscores. When the family lacks the style asked for, the nearest
weight with the same slope is used, as CSS font matching does (heavier first above 500, lighter first below 400).
Names that already meant something keep their meaning: a registered font, a role or stage, a bundled face, a file
path, then the installed fonts; only names that failed before now resolve. Text without a font still uses the
bundled proofing face on every machine, and `DejaVu Sans` and `Noto Sans` name the bundled files whatever is
installed.

The chosen face is embedded in the document (`fonts/<sha256>.ttf`) and registered as `family-weight[-italic]`
(`georgia-700-italic`), so the document renders, and exports to SVG, PDF and PPTX, on a machine without the font. A
collection member is extracted as a standalone font and a variable font's instance is made static, so exporters get
one face. The result lists each one under `installed_fonts` (family, style, weight, PostScript name, embedding
permission and licence when the font names one). Bold and italic rich-text spans in an installed family embed that
family's bold and italic faces too, instead of synthesizing them. Faces of the catalog script families (Noto Sans
SC, JP, Devanagari …, and Noto Sans CJK or Source Han Sans under their system names) also serve as the
[script fallbacks](#scripts-the-bundled-fonts-do-not-draw).

Licences: the font's OS/2 embedding permission is reported. A face marked `restricted` or `preview-print` is still
embedded locally, with a warning to check its licence before sharing the document; through MCP and REST it is
refused, since the client receives the document. An unknown name fails with `missing_font`, and the error suggests
installed families with close names.

MCP lists the fonts with `vixl_reference('fonts', view='installed', query=…)` (style names only, at most 60
families), REST with `GET /typefaces/installed?query=…&styles=true` (no file paths), Python with
`vixl.system_fonts.families(query)` and `vixl.system_fonts.lookup(name)`. `vixl fonts` and
`vixl_reference('fonts', view='fonts')` mark catalog families that are installed with `installed: true`. Services
accept installed names because they read only the host's own font folders, never a path a client sends.

The sources are probed once per process (again on a miss after 30 seconds) and the faces of each file are kept in
`~/.cache/vixl/system-fonts.json` (`VIXL_SYSTEM_FONT_INDEX`; `off` keeps no index), keyed by file size and
modification time, so a process parses only the fonts that changed. At most 6,000 files are indexed and files over
64 MB are skipped, as are files that cannot be read. `VIXL_SYSTEM_FONTS=off` turns installed fonts off (documents then
use only embedded, registered and bundled fonts); `VIXL_SYSTEM_FONTS=extra` keeps only `VIXL_FONT_DIRS`, for
reproducible servers and CI.

### Your own font

A font you draw in Vixl (glyphs made of shapes and paths) is embedded the same way: `font-build` registers it
under a name for text layers, and `export NAME.otf` (or `.ttf`, `.woff`) writes it for other apps. See
[making a font](custom-fonts.md).

### Colour fonts

A colour font file works like any other font: import it (`import-font`, `text --font FILE`) or name an installed
one, and text set in it draws its colour glyphs. All five formats are read: layered flat colours (COLR version 0),
gradient paint graphs (COLR version 1), OpenType-SVG glyphs, and the bitmap strikes of CBDT/CBLC (Noto Color
Emoji) and sbix (Apple Color Emoji). Glyphs sit on the baseline at the font size, wrap and fit like outline text,
count in `ink_bounds` and the overflow checks, and work in rich text, text flows, text on a path,
`text-animate` and hand-set text (`hand_set`, span `rise` and `rotate`: each glyph is lifted, turned and resized
like an outline one, in PNG, SVG and PDF). A glyph without colour data keeps its outline in the text colour, and a palette's foreground
entry is drawn in the text colour.

| Export | COLR v0 | COLR v1, OpenType-SVG | CBDT, sbix |
| --- | --- | --- | --- |
| PNG and other raster formats | drawn | drawn | drawn from the smallest strike at least as large as the text, scaled |
| SVG, HTML | vector paths | vector paths and gradients | the strike as an embedded image, listed under `raster_fallbacks` (`svg_policy: strict` refuses it) |
| PDF | vector paths | an image of the text layer, listed under `raster_fallbacks` | an image of the text layer, listed under `raster_fallbacks` |
| PowerPoint | a picture of the text layer, listed under `raster_fallbacks` | the same | the same |

Limits: the first palette is used; a sweep gradient is drawn as 120 flat wedges; of the composite modes, `src-out`,
`dest-out`, `xor` and `plus` are drawn as plain source-over; scripts, styles, links and animation inside SVG glyphs
are removed; a colour glyph takes no outline stroke, bold or slant and cannot be bent by a text warp (use unwarped
text); a translucent text colour does not fade the foreground-colour layers of a COLR glyph, which are drawn
opaque in the text colour (use the layer's `opacity` to fade the text); the font maker cannot turn one into an outline. A bitmap font with neither outlines nor colour glyphs is
still drawn by the fallback renderer.

For emoji the [VIXL Line library](emojis.md) stays the default even when the layer's font has a colour glyph for
the character: set `emoji-mode` to `font` to draw emoji from the font (Noto Color Emoji, for example) instead.

### Workspace default fonts

A workspace can give every new document the same typography. A `{type: font-pair, pairing: …, scope: workspace}` step in `vixl_apply` (CLI `vixl font pair NAME --scope workspace`, REST `POST /typefaces/pair` with `"scope": "workspace"`) writes `pairing` into the workspace `brand.json`; `a font-install step` (CLI `vixl font install FAMILY --role heading --scope workspace`) embeds that one style in `brand.json` under `fonts.<role>`, overriding the pairing for that role; without a role it becomes the heading font and the result says so under `normalized`. On the CLI, `--workspace DIR` writes the `brand.json` in DIR instead of the current directory (and implies `--scope workspace`). A workspace pairing replaces embedded `fonts.heading`/`fonts.body` entries (other roles stay), and the result lists them under `workspace.replaced`. Both fetch the fonts immediately, so an unknown family fails at once, and neither changes existing documents.

`vixl_document(action='create')`, `Session.create` and `vixl new` then download (or reuse from the cache) and embed the workspace fonts as part of the creation step, and report them under `workspace_fonts` (`pairing`, and `applied.heading`/`applied.body` with each font's `name` and whether it came `from` the pairing or `fonts`). Fonts are embedded in each document, so files stay portable. Passing `font_pairing` to `vixl_document(action='create')`, `workspace_fonts: false` (CLI `--no-workspace-fonts`) skips them. When a pairing cannot be fetched (offline, empty cache), the document is still created and `workspace_fonts.error` says why; run `font-pair` later. The CLI uses the `brand.json` beside the new document (`--scope workspace` writes it in the current directory).

MCP: `vixl_reference('fonts')` (a pairing or family as `name`, or `view` `fonts`, `font`, `pairings`, `pairing`, `principles`, `installed`) and the `font-pair` and `font-install` steps of `vixl_apply`. REST: `GET /typefaces`, `GET /typefaces/installed`, `GET /typefaces/pairings`, `POST /typefaces/pair`, `POST /typefaces/install`.

## Baselines

Text results and `inspect` report each text layer's `baseline` (the first line), `baselines` (every line),
`ascent`, `descent`, `cap_height` and `x_height` in the layer's parent coordinates. Three operations position
text by its baseline instead of its box:

- **`baseline_y`** on `text` (creating, or editing with a `target`), `text-set` and `move` places the layer
  so its **first** line's baseline sits at that y, in the same coordinates as `y` (a grouped layer's group).
  Give `y` or `baseline_y`, not both. Multi-line text is positioned by its first line; to line up the last
  line, read `baselines[-1]` from `inspect` and move by the difference. Rich text with several sizes or fonts
  uses the measured first line, so a large word on that line counts. `baseline_y` positions once, like `y`:
  a later size change keeps the box's top, so give `baseline_y` again with the new size.
  `{"type": "text-set", "target": "price", "size": 64, "baseline_y": 540}`
- **`align` with `alignment: "baseline"`** moves text layers vertically so their first baselines match: the
  first of `targets` sets the line, or `relative_to` names a text layer. `margin` shifts the shared line down.
  Other layer kinds have no baseline and are rejected with a message saying so.
- **`snap` with `anchors: ["baseline"]`** snaps text layers' first baselines onto guides, for example the
  lines of a baseline grid (`{"type": "grid", "kind": "baseline", "spacing": 24}`). `baseline` is not one of
  the nine box anchors (`geometry.ANCHORS`): pivots, fits, link positions and the other anchor fields do not
  take it.

Rotated or skewed text is not positioned by baseline (the measurements are in the upright frame).

## Overhanging glyphs

Script faces, italics and outlines often draw past the box their advance widths make (the swash of a final
`t`, the top of a slanted `f`). Vixl keeps that box for layout and draws the overhang outside it, so glyphs are
not clipped; compare `ink_bounds` with the box in `inspect` to see how far it reaches before placing text near
the canvas edge. See [rich text](rich-text.md#character-styles).

## Rolling a direction

When a brief leaves the look open, roll instead of settling for defaults:

```bash
vixl roll --for poster --size instagram-post --mood warm
vixl roll --seed 11 --lock palette=sage --lock pairing=dm-serif-dm-sans
```

A roll picks a pairing first, then a palette whose mood fits it, a layout suited to the purpose and canvas, and the mode, type scale, density and accent. It returns the steps and a ready `layout-apply` operation. The same seed reproduces it. Roll several times, preview, and keep the one you like (MCP `vixl_reference('roll')`, REST `GET /roll`). With a document (`vixl -p DOC roll` or the session's current document) the preview uses its canvas, so it picks the same direction `--apply` will. `--apply` leaves slots you did not fill out (`--unfilled omit`, the default when you pass `--set`/`slots`), so the result passes `check` with no second layout pass; `--unfilled blank` keeps `[Label]` placeholders for slots to fill later.

## Emoji artwork

[Emojis and custom packs](emojis.md) describes default VIXL emoji rendering, opting into font rendering, portable replacements, editable masters and destination-ready exports. Text-default symbols remain font text unless VS16 requests emoji presentation.

## Letter spacing and edits

Tracking is letter spacing in local pixels between characters (never after the last one on a line); negative values tighten text. Set it on the layer with `text` or `text-set`, for example `{"type":"text-set","target":"headline","tracking":4}`: layer tracking applies to whatever text the layer holds, including text changed later by `text` keyframes, typewriter or captions, and `${variable}` values. `text-style` tracking styles a matched phrase, range or paragraph, and rich-text spans take `tracking` too; a span's own (nonzero) tracking replaces the layer's. `letter_spacing` is accepted as an alias. This is the letter-spacing control, distinct from `spacing` and `line_height` (line spacing). Inspect and preview after tracking changes because the text may wrap differently. Tracked text is laid out by the rich-text engine; a layer whose text had no rich formatting keeps its line pitch and its box (top at the ink), so adding tracking, on the layer or with a first `text-style`, does not move the text. Because no tracking follows a line's last letter, tracked text measures, wraps, centres and right-aligns by its glyphs, and PNG, SVG, PDF, PPTX, scaled previews and linked documents agree.

Text on a `path` or with a `warp` takes layer tracking too, added between the glyphs along the bend.

`text_transform` draws the text in a case without changing the stored text: `uppercase`, `lowercase`, `capitalize` (the first letter of each word), `small-caps` or `none`. Like tracking it is a layer property, so `{"type":"text-set","target":"lyric","text_transform":"uppercase","tracking":4}` gives keyed lyric lines and merge-field values the brand's caps and tracking. `text-transform`, `case`, `font_variant`, and values such as `caps`, `upper`, `title` and `smallcaps` are accepted and reported under `normalized`. Rendering, `inspect`, `check`, `fit-text` and the SVG, PDF and PPTX exports all use the cased, tracked text.

## Small caps

`text_transform: "small-caps"` draws lowercase letters as small capitals and leaves capitals, figures and
punctuation as they are, so "Summer Night Market" reads as a capital S, N and M over small capitals. When the font has
its own small capitals (the OpenType `smcp` feature, as the bundled Noto Sans and many text faces do), those glyphs are
used; otherwise they are synthesized from the capitals at 0.7 of the size with 5% of the size added between them, so
they keep their weight and colour next to full capitals. The stored text keeps its case.

```json
{"type": "text", "name": "eyebrow", "text": "The Harbour Review", "size": 32, "x": 60, "y": 60,
 "text_transform": "small-caps", "tracking": 2}
```

A rich-text span takes `small_caps` (Markdown `[words]{small-caps}`, `text-style` `small_caps: true`, CLI
`--small-caps`), for small capitals inside a line: an acronym in running text, a byline. Small caps are laid out by the
rich-text engine, like tracking: PNG, SVG and PDF draw the same glyphs at the same places, and PPTX writes the run's own
text with `cap="small"`, so PowerPoint sets it in small capitals too. A PDF reads synthesized small capitals back as
the capitals they are drawn with. On a layer with tab stops, small caps set its tabs as four spaces, as tracking does.

Width-only `text-layout` boxes grow vertically after `text-set` or variable substitution. Give both width and height to keep a fixed box and let overflow checks report copy that does not fit. Markdown text-flow retains its size-based line-height calculation when splitting across frames.

`check` flags a wrapped display line that strands a word: text of 24 px or more whose paragraph wraps and whose last line is under 20% of the longest line, or is one word under half the longest line in a paragraph with more words than lines, gets a `legibility` finding with `code: runt` and `action: review`. A two-word title set one word per line is not a runt: there is nothing to rebalance. Set the box's `wrap` (below), widen the box, break the line yourself, or run `fit-text`.

## Line breaking

`text-layout` (and `rich-text` with a width) takes `wrap`, how a box breaks its lines:

- `greedy` fills each line before starting the next, the way the box always has.
- `balance` sets the same number of lines as `greedy`, with widths as even as the words allow. Use it for headings,
  titles and short text: "The gulls are sleeping on the silver / stone" becomes "The gulls are sleeping / on the
  silver stone".
- `pretty` is `greedy` that never leaves one word alone on a paragraph's last line: it moves the word before it down
  when the line above keeps at least two words. Use it for body text and lyrics.

```json
[{"type": "text", "name": "headline", "text": "The gulls are sleeping on the silver stone", "size": 64, "x": 60, "y": 60},
 {"type": "text-layout", "target": "headline", "width": 1080, "wrap": "balance"}]
```

Neither changes the line count, so a box keeps its height. A paragraph holding a word wider than the box keeps its
greedy breaks, and lines you break yourself are never moved. The breaks are worked out once and shared: PNG, SVG and
PDF draw the same lines, and PPTX writes balanced or runt-free lines with explicit line breaks (greedy text is left
for PowerPoint to wrap, as before). `wrap` is kept when the box is resized with another `text-layout`; pass
`"wrap": "greedy"` to go back (CLI: `vixl text-layout NAME --width 1080 --wrap balance`). `balanced`, `even` and `no-runts` are accepted and reported under `normalized`.

**Headings balance, body text is pretty, by default.** A new `text-layout` box on a heading (a heading font role or stage, or text whose size
reads as the h2 step or larger) and every layout headline take `wrap: "balance"`; any other new box takes `wrap: "pretty"`, so body copy
never ends on a one-word line (`craft.wrap` in the house style; the quality and diversity eval shows no loss). A document made with
`house_style: "off"` keeps greedy body breaks. Rich text keeps `greedy` unless you ask. Pass `wrap: "greedy"` on the
`text-layout` for greedy breaks.

## Hanging punctuation

A quotation mark at the start of a line makes the letters look indented. `hanging_punctuation: true` on `text`,
`text-set` or `rich-text` sets such marks outside the text edge, so the letters line up with it:

- at the start of lines aligned left (or justified): opening quotes and brackets (`“ ‘ " ' « ( [`), and a bullet with
  the space after it;
- at the end of right-aligned lines: closing quotes and brackets, stops and commas;
- in centred lines, both, so the words are centred between the marks.

```json
[{"type": "text", "name": "quote", "text": "“The tide waits for no one,” she said.", "size": 48, "x": 80, "y": 60,
  "hanging_punctuation": true},
 {"type": "text-layout", "target": "quote", "width": 600}]
```

The marks reach past the layer's box: auto-sized text gets a box that starts at the first letter, and in a text box a
hung mark needs no room, so a line holding one fits as if it were not there, and `fit-text` sizes the letters to the box.
The bounds and safe-area checks count the hung marks, so text placed at the canvas edge is still reported as cut off;
leave a margin for them. Lists keep their marker column, and a line with tab stops does not hang. Text without a mark
that could hang draws exactly as before. PNG, SVG and PDF draw the marks where the layout puts them; PPTX writes
`hangingPunct` on the paragraph and hangs the first line of a left-aligned paragraph with a negative first-line indent
(PowerPoint does not hang wrapped lines or line ends). `hanging`, `hang_quotes` and `optical_margin` are accepted and
reported under `normalized`; `false` removes it. It is opt-in: no default sets it.

## Hand-set lettering

A hand-lettered look gives every word its own size, baseline and tilt. Do not convert the words to outlines for it:
outlined words are shapes, so the contrast, size, clipping and font checks have nothing to read and the words cannot
be edited. `hand_set` on `text`, `text-set` or `rich-text` draws the variation when the layer is drawn, and the layer
stays text.

```json
[{"type": "text", "name": "sign", "text": "Fresh bread daily", "size": 64, "x": 80, "y": 60,
  "hand_set": {"seed": 4, "rise": 6, "rotate": 5, "scale": 0.12}},
 {"type": "text", "name": "note", "text": "baked this morning", "size": 40, "x": 80, "y": 170,
  "hand_set": {"seed": 2, "unit": "glyph", "rotate": 8, "tracking": 2}}]
```

| field | meaning | when left out |
| --- | --- | --- |
| `seed` | which set of variations to draw; the same seed always gives the same lettering | 0 |
| `unit` | `word` varies whole words, `glyph` every letter | `word` |
| `rise` | largest baseline lift or drop, in pixels | 4% of the size |
| `rotate` | largest turn either way, in degrees (up to 45) | 3 |
| `scale` | largest size change, as a fraction (0.12 = up to 12% larger or smaller) | 0.06 |
| `tracking` | largest change in letter spacing, in pixels | 0 |

`"hand_set": true` uses the amounts in the last column; `false` (or `null`) removes it. On the CLI:
`vixl text-set sign --hand-set '{"seed": 4}'`.

- **The text is unchanged.** The layer keeps its `text`, font, size and colour, `text-set` edits it, `${variables}`
  and text keyframes fill it, and every check that reads text layers (contrast, text size, bounds, fonts, brand fonts,
  spelling) reads it as before.
- **Seeded and stable.** Each word (or letter) draws its numbers from the seed and its position in the text, so
  changing the letters of one word leaves every other word as it was. Adding or removing a word renumbers the ones
  after it. Try a few seeds and keep the one that reads best.
- **The box does not move.** Line breaks follow the varied word widths, but line heights and the layer's box are
  those of the unvaried text, so editing a word does not shift the layer. Lifted or turned letters may reach a few
  pixels past the box; they are drawn, not cut off.
- **Words turn about the middle of their baseline**, letters about the middle of their own advance. By letter, `scale`
  resizes a letter where it stands.
- **For a single word**, style it instead: rich-text spans take `rise`, `rotate` and `scale`
  ([rich text](rich-text.md#character-styles)); the two add up.
- **Exports.** PNG, SVG and PDF draw the same glyphs in the same places; in PDF the words are still real, selectable
  text (a turned word is a text run with the turn in its text matrix). PowerPoint has no per-word lift or turn, so
  PPTX draws the layer as a picture of the render, described by its text and listed under `raster_fallbacks`.
- **Not with tab stops, a warp or a path.** Text set by `tabs`, `text-layout` `warp` or `path` is drawn as before;
  `hand_set` stays on the layer and applies again when those are removed.
- `handset` and `hand_lettered` are accepted and reported under `normalized`. `irregular` still refuses text layers
  and points here.

## Tab stops and leaders

A plain text layer takes `tabs`, a list of tab stops: each tab character (`\t`) in its text moves what follows to the
next stop past the pen. A stop has `at` (pixels from the text's left edge, or a percentage of the text box width, of
the canvas width without a box), `align` and an optional `leader`:

- `left` (default) starts the text at the stop, `right` ends it there, `center` centres it on the stop, and `decimal`
  puts its decimal point there (a figure without one ends where the point would be).
- `leader` repeats across the gap before the stop, such as `"."` for a menu's dot leader. Leaders sit on a grid from
  the line start, so the dots of stacked lines line up.

```json
[{"type": "text", "name": "menu", "text": "Espresso\t3.25\nFlat white\t4.50\nTea\t3", "size": 28, "x": 60, "y": 60,
  "tabs": [{"at": "100%", "align": "right", "leader": "."}]},
 {"type": "text-layout", "target": "menu", "width": 520}]
```

A line with a tab is set on one line and not wrapped; past the last stop a tab moves to the next multiple of four
spaces. Without `tabs`, a tab is four spaces, as before. `text-set` with `"tabs": []` removes them; `tab_stops` is
accepted, and the CLI takes the stops as JSON in `--tabs`. PNG, SVG and PDF draw the stops and leaders; PPTX writes native tab stops (left, right, centre, decimal) and
the leader as characters before the tab, since PowerPoint has no leaders. Rich text keeps tabs as spaces. For a price
list with several columns, a `table` with a decimal column and a column `leader` does the same
([tables](../output/charts.md#tables)).

### Size at real use

`check` also judges text at the size the piece is really seen and reports what is too small there as a `legibility` finding with `code: use-size` and `action: review`. The use comes from the named size, else from a custom canvas with exactly a named size's pixels (3000×3000 is cover art, 1600×2560 a book cover), else from the purpose in the house style:

| Use | Where it comes from | Minimum |
| --- | --- | --- |
| cover art at 120 px wide | `album-art` (alias `podcast-cover`) | 10 px at that width |
| shop thumbnail at 160 px wide | `ebook-cover` (alias `book-cover`) | 10 px at that width |
| home-screen icon at 60 px, browser tab at 32 px | app-icon masters, `favicon` | 10 px at that width |
| feed thumbnail at 320 px (600 for `og-image`, `x-post`) | the social purpose | 10 px at that width |
| projected slide | the slides purpose, and landscape diagrams | 18 pt projected: 36 px on a 1080 px tall slide |
| infographic thumbnail at 400 px wide | portrait and square diagrams | 10 px at that width |
| poster read across a room | the poster purpose on poster and print sheets or custom canvases | 3% of the sheet's short side |

The minimum grows for light weights (×1.2 at 300, ×1.4 at 200) and for faint colours (+15% per contrast point below the 4.6:1 secondary-text target), and shrinks for bold faces as WCAG's large-text rule does (×0.78 at 700). The finding names the layer, the use, the size it needs there and, when one would do, the weight that would pass at its current size. Decorative layers (`layer-intent decorative`) are skipped and waivers apply; `thumbnail_width: null` turns the thumbnail uses off, and an explicit `thumbnail_width` replaces their width. Documents, forms, logos and motion have no use size. The values live in the house style (`craft.minimum_text`, each purpose's `use`) and in `vixl sizes` (`use`).

For social and poster purposes, automatic legibility checking and generated layout minor text use the house minimum (2.2% of the short canvas side). Explicit thumbnail widths remain a caller-selected viewing-context check. Print keeps the 6-point minimum and decks keep their profile checks. The contrast check treats bold text (font weight 700+) from 18.66 px (14 pt) as large, needing 3:1; regular text needs 24 px. Shared spacing expressions such as `2u` use half the body size per unit.

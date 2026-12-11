# Named sizes and principled layouts

[Documentation home](../../README.md) · [Getting started](../../getting-started.md) · [Visual gallery](../../gallery.md)

## Named sizes

150 sizes are built in. Print sizes are stored in inches or millimetres with a default resolution, a standard bleed and a safe (live-area) margin; screen sizes are pixels with a recommended safe inset.

| Category | Examples |
| --- | --- |
| print | `letter`, `legal`, `tabloid`, `half-letter`, `a3`–`a7`, `b4`, `b5` |
| stationery | `business-card`, `business-card-eu`, `letterhead`, `letterhead-a4`, `envelope-10`, `postcard`, `invitation`, `certificate`, `menu`, `book-6x9`, `magazine`, `sticker`, `ticket` |
| photo / poster | `photo-4x6` … `photo-8x10`, `poster-11x17`, `poster-18x24`, `poster-24x36`, `a0`–`a2` |
| packaging | `cd-cover`, `vinyl-cover`, `album-art` (also `podcast-cover`), `ebook-cover` (also `book-cover`), `tshirt-print`, `mug-wrap` |
| social | `instagram-square`/`-portrait`/`-landscape`/`-story`, `facebook-post`/`-cover`, `x-post`, `linkedin-post`, `youtube-thumbnail`/`-banner`, `pinterest-pin`, `tiktok`, `discord`, `profile-picture` |
| web, ads, email | `og-image`, `web-hero`, `blog-featured`, IAB `medium-rectangle`, `leaderboard`, `billboard`, `half-page`, `mobile-banner`, `email-header` |
| video, slides, screens | `video-1080p`, `video-4k`, `video-vertical`, `slide`, `slide-4x3`, `desktop-4k`, `phone-wallpaper` |
| app stores | `iphone-screenshot`, `ipad-screenshot`, `android-screenshot`, `play-feature-graphic` |
| icons | `favicon` (512 master), `favicon-16/32/48`, `apple-touch-icon`, `android-chrome-192/512`, `pwa-maskable`, `android-adaptive-icon`, `ios-app-icon`, `macos-app-icon`, `windows-tile`, `icon-16` … `icon-256` |
| logos | `logo`, `logo-mark`, `logo-horizontal`, `logo-stacked`, `wordmark`, `logo-wide`, `logo-badge`, `logo-avatar`, `email-logo` |
| game | `sprite-16/32/64`, `tile-16/32`, `game-cover`, `game-banner` |

```bash
vixl sizes --category print            # list (also --search card)
vixl sizes show a5 --landscape --bleed --dpi 150
vixl new letter --bleed -o flyer.vixl  # or: vixl new favicon, vixl new logo-horizontal …
vixl canvas size instagram-story       # change an open document
vixl canvas dpi 300
```

Operations: `{"type": "canvas", "size": "a4", "orientation": "landscape", "bleed": true, "dpi": 300}`; `canvas.preset` and `artboard.preset` accept the same names (older preset names still work). MCP: `vixl_document(action='create', path, size="letter", bleed=true)` and `vixl_reference('sizes')`.

A sized canvas records `size`, `dpi`, `physical`, `bleed` and `safe` (pixels; print sizes default to a quarter inch, story sizes to 250 px at the top and bottom and 60 px at the sides, as a `{left, top, right, bottom}` object when the sides differ), and generated guides `trim-*` and `safe-*` (trim guides sit exactly on the trim, which can be a half pixel with a 37.5 px bleed; safe guides round inward to whole pixels, and the print and safe-area checks allow 0.5 px, so text on an older document's half-pixel guide still passes), so layers can be anchored with constraints such as `{"left": "guide:safe-left.left"}`. A document made at a custom size (`vixl new 1000x1000`, `Project(w, h)`) or resized to one gets the craft default
safe area, 5% of the short side (50 px on 1000×1000); a named size keeps its own, including an explicit none (favicons,
sprites, wallpapers). A custom canvas resize drops the size metadata and generated guides but keeps `dpi` and any guide a
layer is anchored to. Full-bleed pictures in layouts (memes, photo captions, split images) are marked `allow_crop`, so
only their copy has to sit inside the safe area. Export uses the canvas dpi for PNG/JPEG/TIFF/PDF metadata, and `vixl check` tests text and artwork against the safe area by default (`--checks print` also uses the bleed).

Icon sets: design on `favicon` (or any square canvas) and run `vixl export-icons --out icons --set web|apple|android|windows|all`, or export `favicon.ico` directly (`--icon-sizes 16 32 48`).

## Layouts: structure without sameness

Fixed templates make every adopter look alike. A layout is a composition system instead: it encodes a design principle, reads the canvas (aspect ratio, safe area, bleed, dpi) and uses a seed to choose among sound variations. The result is ordinary, editable layers plus the system they came from:

- **Color roles** — swatches `@background`, `@surface`, `@ink`, `@muted`, `@accent`, `@accent-text` and `@on-accent`, assigned from a palette with checked contrast: ink at least 7:1 on the background, muted and accent text at least 4.5:1 on the background and surface panels, the accent at least 3:1. A rolled direction with two or three accents (`direction.accent_count`) adds `@accent-2` and
`@accent-3` with `-text` variants under the same rules and spreads the accent-bearing layers over them; with none, the
accent takes the ink colour ([accent colours](safe-variety.md#accent-colours)). Retint a whole layout by editing one swatch.
- **Type scale** — character styles `caption`, `body`, `lead`, `subhead`, `title`, `headline` and `display` from a medium-appropriate base size and a modular ratio (`minor-third` 1.2 … `golden` 1.618). Print bases are set in points at the canvas dpi. Safe compositions and rolled directions on social and poster canvases keep every role at least 2.2% of the canvas short side (24 px on 1080), the minor-text minimum the legibility check also uses. Without `base_size`, every layout also sets each role at least as large as the check's use size asks of a regular face: 36 px on a 1080 px slide, 3% of a poster's short side, 10 px at a cover's 120 px or a book cover's 160 px thumbnail, 10 px at a 400 px thumbnail for a portrait diagram (see [Size at real use](../text/typography.md#size-at-real-use)). On a poster (a sheet read across a room), whichever of these minimums raises the body (in a roll, the thumbnail minimum is the larger on a big sheet), the roles above body step up from the raised body by the scale's ratio, so lead, subhead and headings keep their hierarchy over body text instead of being flattened to the minimum; the raised roles are recorded in the document's type scale as set, and the spacing unit follows the raised body, so a poster is spaced like the same design at social size and the composition check measures it in the same unit.
- **Spacing** — margins from the density (`airy`, `balanced`, `dense`), never inside the safe area, and gaps on a spacing unit (half the body size, at least 2 px); Headline lockups group by proximity: in `hero-statement`, `asymmetric-balance` and `centered-axis` the label and subtitle (or the divider) sit two units from the headline and the call to action five or six units below, so no line floats midway between equal gaps. `gap` overrides the content-stack gaps in pixels or units such as `"2u"` (one gap for every entry). Text and buttons stay inside the canvas safe area: type shrinks until they fit, and on a 3:1 banner the safe compositions set their copy in two columns. Rails, panels, accents and full-bleed pictures are marked as decoration or intentional crop.
- **Corners** — buttons, panels and rounded parts of placed containers take the document's corner style (the rolled `corner`, else the house corner, sharp).
- **Details** — a rolled direction also says how the call to action and a date line look. `cta: "pill"` sets the `cta` slot as a pill (fully rounded ends, whatever the corner style); `cta: "button"` keeps the corner-styled button. `date: "highlight"` sets the composition's date line (the first short one-line label, caption, subtitle or body that reads as a date, such as `Fri · November 19` or `21/6`) in `@on-accent` on an `@accent` highlight whose edge stays on the column edge; `date: "plain"` leaves it as text. The roll picks them from the seed, by tier (pills about two rolls in five for safe directions, three in five for bold ones; highlights a little less often), never pills for square-cornered styles (Swiss, brutalist, Bauhaus, editorial …) and always for a pill corner. A layout's own button style (the product card's rounded button) still wins, and the event poster keeps its date block. Lock them like any other choice (`--lock cta=button --lock date=plain`), pass them in `direction`.
- **Rules and the copy** — a footer rule keeps one spacing unit between itself and the last line of copy: copy too tall to leave that room is set smaller, as copy that would leave the safe area is. Rule accents above the copy already keep at least one unit. One unit is the smallest step of the spacing scale and twice the half-unit gap the [craft plan](../../project/archive/craft-plan.md) counts as crowding.
- **Composition** — alignment, focal placement, split proportions, accent device (`rule`, `bar`, `dot`, `block`, `outline`, `none`) and button shape.

To carry a generated layout to another size, `adapt-layout` rebuilds it from the saved recipe at the new canvas while it is unedited; see [carrying a design to other sizes](#carrying-a-design-to-other-sizes).

Explicit seeds are deterministic. Without one, sparse designs get a fresh seed unless the document or workspace sets `variety: "fixed"`. The applied choices are recorded in `state.layout` (and reported in the change summary), so you can reproduce a result with its returned seed or pin any choice explicitly. See [safe variety](safe-variety.md) for safe pools, expanded roll dimensions and workspace history.

Each layout recommends named sizes (`sizes` in `vixl layout show NAME` and `vixl_reference('layouts')`), derived from its `best_for` purposes with a few curated choices; `tests/test_layout_quality.py` builds every layout at those sizes with its example copy and requires no fix or composition finding, so a first result at a recommended size should need no repair round.

| Layout | Principles | Best for | Sizes |
| --- | --- | --- | --- |
| `hero-statement` | single focal point, scale contrast, negative space | social, posters, web, slides | `instagram-post`, `instagram-story`, `poster-18x24`, `og-image`, `slide` |
| `editorial-grid` | modular column grid, typographic hierarchy, rules; on an upright page short copy gives its spare height to the picture, so the column ends on the bottom margin | print, posters, web | `letter`, `poster-18x24`, `og-image`, `slide` |
| `split-screen` | figure–ground zones, proportional division; side by side on a wide canvas, stacked on an upright one and on a square whose column would cap the headline under its step over the body. Stacked, the copy sits on a `@surface` panel (which also owns a story's safe inset), and the picture gives up height (down to 30%) before the headline comes down, so the supporting lines keep their minimum size | web, social, slides, ads | `og-image`, `instagram-post`, `instagram-story`, `slide` |
| `centered-axis` | symmetrical balance, optical centering | invitations, announcements | `invitation`, `instagram-post`, `instagram-story`, `certificate` |
| `asymmetric-balance` | asymmetric visual weight, tension | posters, social | `poster-18x24`, `instagram-post`, `instagram-story`, `og-image` |
| `z-pattern` | Z reading path ending at the call to action; the label and note keep the top row and the button the bottom corner, the headline grows toward the free height and shares it with the body (which lifts off the bottom row on a tall canvas), and on a shallow banner the body takes the width beside the button | ads, web, banners | `instagram-post`, `og-image`, `web-banner`, `instagram-story` |
| `f-pattern` | scannable left edge, parallel subheads | print, slides, infographics | `letter`, `slide`, `pinterest-long`, `og-image` |
| `rule-of-thirds` | focal point on a thirds intersection; on a square or upright canvas the copy takes the full width above or below the focal point and the two share the height: the copy never crosses the focal point, which sits on the thirds line where the gap to the copy allows | social, posters, photo | `instagram-post`, `instagram-story`, `poster-18x24`, `photo-5x7` |
| `golden-section` | golden-ratio division; stacked on a square or upright canvas, where short copy grows (up to 1.6 times) to fill the minor section, the picture takes what is still spare or gives up height for long copy, and on a story the section is a `@surface` panel over the safe inset | print, web, social | `letter`, `og-image`, `instagram-post`, `instagram-story` |
| `big-number` | data as focal point | infographics, slides | `pinterest-long`, `instagram-post`, `instagram-story`, `slide` |
| `quote-card` | typographic focal point, hanging punctuation | social, slides | `instagram-post`, `instagram-story`, `slide`, `letter` |
| `framed` | enclosure, symmetry, formality | certificates, invitations, menus | `certificate`, `invitation`, `menu`, `letter` |
| `diagonal-band` | diagonal energy | sales, sports, posters | `instagram-post`, `instagram-story`, `poster-18x24` |
| `typographic-poster` | type as image, extreme scale contrast | posters, covers | `poster-18x24`, `instagram-post`, `instagram-story`, `ebook-cover` |
| `product-card` | proximity grouping, price emphasis | ecommerce, ads | `instagram-post`, `instagram-story` |
| `event-poster` | information hierarchy, chunked details; the type grows until the headline, date block and details fill the page, the two breaks of the stack take what the dead-band check allows and the rest centres the group, so a short event never leaves an empty middle; the call to action and caption share a footer row when the caption fits beside the button, otherwise the caption takes its own row under it | posters, flyers | `poster-18x24`, `instagram-post`, `instagram-story`, `letter` |
| `banner` | horizontal flow, CTA in terminal area; the headline keeps a step of 1.6 times over the subtitle where the use-size minimum would set both at one size | ads, headers, email | `instagram-post`, `og-image`, `email-banner`, `x-header` |
| `letterhead` | identity consistency, quiet hierarchy | stationery | `letterhead`, `letterhead-a4` |
| `business-card` | proximity, one alignment edge | stationery | `business-card` |
| `slide-title`, `slide-content` | one idea per slide, parallel bullets | slides | `slide` |
| `logo-horizontal`, `logo-stacked`, `emblem`, `monogram` | clear space, reduction, small-size legibility | logos, badges | `logo` |
| `app-icon` | keyline grid, single glyph | icons, favicons | `app-icon`, `favicon` |
| `thumbnail-bold` | legibility at thumbnail size | YouTube, covers | `youtube-thumbnail`, `instagram-post`, `instagram-story`, `ebook-cover` |
| `story-vertical` | UI safe zones, thumb-reach CTA | stories, reels, TikTok | `instagram-story`, `tiktok` |
| `price-list` | tabular alignment, row rhythm | menus, price lists | `menu`, `letter` |
| `photo-caption` | scrim for contrast; the headline keeps a step of 1.6 times over the subtitle on a cover | social, covers | `instagram-post`, `instagram-story`, `og-image`, `ebook-cover` |
| `minimal-mark` | negative space, restraint | posters, covers | `poster-18x24`, `instagram-post`, `instagram-story`, `ebook-cover` |
| `bento-grid` | modular tiles of varied span | web, slides, infographics | `og-image`, `instagram-post`, `instagram-story`, `slide`, `pinterest-long` |
| `meme-top-bottom`, `meme-caption-above`, `meme-reaction` | text over or beside one picture, caption contrast | memes, social, GIFs | `instagram-post`, `instagram-story` |
| `meme-comparison`, `meme-four-panel`, `meme-labelled` | panels in reading order, short labels | memes, social | `instagram-post` |

```bash
vixl layout list
vixl layout show golden-section
vixl new instagram-portrait -o post.vixl
vixl layout apply hero-statement --set title='Spring collection' --set subtitle='New colors, same fit' \
  --set cta='Shop now' --palette sage --mode light --type-scale perfect-fourth --seed 7
vixl check
```

### Slots: fill in the blanks

Each layout is a form. `vixl layout show NAME` (or `vixl_reference('layouts')`) lists its slots, with a label and a hint for what each one means in that layout. In `event-poster`, for example, `label` is the date and `body` is one detail per line. Slot keys are `title`, `subtitle`, `body`, `label`, `cta`, `caption`, `items` (newline-separated; `Name | Price` rows for price lists, `Heading: text` for F-pattern) and `image` (an embedded asset ID); multi-panel layouts take `images`, a list of asset IDs in reading order.

- **Unfilled slots are blanks, not sample copy.** A slot the composition needs renders as a visible `[Label]` placeholder (`[Date]`, `[Time]`, `[Action]`) and is recorded in `state.blanks` and in the layout's `blanks` list. `check` reports every unfilled blank as an error, so placeholder text can never ship silently. An image slot without an asset draws a placeholder frame that is also a blank until you pass `image` or use `replace-contents`. Pass `unfilled: "omit"` to leave unfilled slots out instead: the layout is composed around the copy it has, passes `check`, and the layout record's `omitted` lists what was left out (supplying one later re-lays the layout out; text added by hand does not).
- **Unfilled image slots say how to fill them.** `vixl layout show NAME` gives the `image` slot a `fill_with` list, and the
  `layout-apply` result carries `next_steps` for every unfilled slot. For an image it names the frame layer, its
  `bounds` and `aspect_ratio`, and four options: **import** (`import-image` returns an asset; re-apply with `image=`
  and the same seed, or `replace-contents` on the frame), **resource** (`shape-place` a saved shape or container),
  **draw** (build it from `shape`, `pen`, `pathfinder`, `organic` and `paint` inside the bounds, group it, remove the
  placeholder; `rasterize` the group to get an asset for `replace-contents`) and **AI** (`vixl_ai_generate`, which needs a
  configured provider). Text slots get a re-apply hint with the seed.
- **Memes.** The six `meme-*` layouts are image slots plus caption rules; Vixl ships no meme images, so supply pictures
  you may use. Stroked captions (`meme-top-bottom`, `meme-labelled`, `meme-four-panel`) are uppercase (`uppercase: false`
  keeps the case), white with a black `stroke` style that the contrast check reads them through, and shrink until they
  fit their box without breaking a word. `meme-caption-above` and `meme-comparison` set plain dark text on white;
  `meme-reaction` sets a subtitle line on black. `items` holds one label or caption per line. For an Impact-style face
  install an OFL font such as Anton (`vixl font install Anton --role heading`, or `display_font`).

  GIF recipe: apply `meme-reaction` on `instagram-post`, then
  `{type: animate-preset, target: caption, preset: pop-in, duration: 400}` (or a looping `motion`), set the timeline
  (`timeline-set` 2–4 s, `loop: 0`), check a frame with `vixl_render(action='timeline')` and export with
  `vixl_export(kind='timeline', path="reaction.gif", fps=15)`. Keep GIFs short and small: 480–600 px wide and few colours.
- **Unused slots are errors.** Copy for a slot the layout does not read on this canvas, such as `subtitle` on `event-poster`, fails with `unused_slot` and lists the slots it does use, instead of being dropped.
- **Fill blanks by re-applying.** Re-apply with the copy, `replace: true` and the `seed` the first pass reported. The composition stays the same and type is sized for the real copy. Editing a blank layer's text directly also clears it.

**Accent words.** `accent_words: ["Winter"]` sets those words of the headline (the `title` slot) in the accent text
color (`@accent-text`, the accent adjusted to read on the background), through ordinary rich-text spans, so the
two-tone headline needs no second pass. Matching is by whole word and ignores case (`winter` accents "Winter" but not
"Winterland"); every match is styled. A word that is not in the headline is a warning and is listed under the layout
record's `accent_words.missing`; a layout that sets its headline on the accent color (a filled hero cell) leaves it
one color and warns. `accent` with a list is read as `accent_words` and reported under `normalized`, since `accent`
alone names the accent device (`rule`, `bar` …).

```json
{"type": "layout-apply", "name": "hero-statement", "title": "Winter warmers on the quay", "accent_words": ["Winter"],
 "seed": 3, "unfilled": "omit"}
```

Layout headlines also wrap balanced (`wrap: "balance"`, see
[line breaking](../text/typography.md#line-breaking)).

`prefix` namespaces layer names, `replace: true` removes the previous layout's layers, `update: true` re-runs the document's stored recipe with the slots given (same seed, palette and fonts) and carries the style edits made by hand on the layout's layers (colour, font, opacity, stroke …), so new copy reflows the composition instead of shrinking into the old boxes (`layout.update.carried` lists them; since 0.35), `transparent: true` skips the background, and `font`/`display_font` use registered fonts. Without them, layouts use the document typography set by `font pair`, or the proofing fallback font, which `check` flags.

### Palette roles and keeping your order

`palette` can be a name or a list of colors. Roles are assigned by luminance and chroma and follow mode: in light mode the
lightest color becomes `@background`, in dark mode the darkest, so a list passed as "background, surface, accents" can
come back rearranged. The layout record explains it: `layout.mode` with `layout.mode_source` (the `mode` argument,
inherited from the canvas background, taken from the first palette color, or rolled from the seed) and `layout.roles`,
one entry per role with its `color`, `source` (`palette[2]`, `derived`, `explicit`) and `reason`. When a custom list is
rearranged, `layout.notes` says how to take control:

- `keep_order: true` uses the list as given: first color `@background`, second `@surface`, the rest accents (the first is
  `@accent`). Nothing is lightened or darkened to suit a mode; mode follows the first color. `@ink` is not part of that
  order, so it is derived from the background hue for 7:1 contrast, and `@muted`, `@accent-text` and `@on-accent` are derived
  from it.
- `colors: {background: "#0f172a", accent: "#38bdf8"}` sets individual roles and wins over everything else. A given
  `background` also sets the mode (dark or light from its lightness), and the other roles are chosen to read on it.

`palette-apply` works the same way (`roles` true/false or `{role: color-or-palette-index}`, `keep_order`) and records the
mapping as `palette_roles` in the apply result. `palette-generate` never assigns roles; it only adds numbered swatches.

### Rolling the dice

`seed` accepts `"random"`. Choices you do not make (palette, mode, type scale, density, alignment, accent) are rolled from the seed and listed in the layout record's `rolled`. When most of them were rolled, the result says so and suggests exploring: apply with `seed: "random"` a few times, preview, and keep the seed you like. `vixl roll` (`vixl_reference('roll')`) rolls a whole direction at once: a font pairing, a palette whose mood fits it, a layout suited to the purpose and canvas, and its parameters, returned as a ready `layout-apply` operation. Use `--lock` to keep any choice fixed while re-rolling the rest. Applying a roll (`roll --apply`, the `roll` step of `vixl_apply`) honours `unfilled` (`omit` or `blank`, CLI `--unfilled`): when you pass `slots` the default is `omit`, so slots you did not fill are left out and the applied direction passes `check` without a second layout pass; with no slots every slot would be left out, so the default is `blank` and the `[Label]` placeholders show what to fill. The result lists `unfilled_slots` (blanks) or the layout's `omitted` slots.

## Carrying a design to other sizes

`adapt-layout` resizes the canvas and re-composes the document there, and its report says how under `recomposed` and `reason`:

- **A layout rebuilds itself.** A document built by `layout-apply` and not edited since is rebuilt from its stored recipe at the new size (`mode: "recompose"`), so a square post becomes a story or a banner composed for that format rather than scaled. This is the default; earlier releases needed `recompose: true`. The layout record keeps a fingerprint of the layers it made, so any later edit (new copy, a moved layer, an added logo) keeps the anchoring rules instead, and `reason` says why (`the layout's layers were edited since layout-apply; recompose: true would replace those edits`). `recompose: true` rebuilds anyway, replacing those edits and the generated layer IDs; `recompose: false`, or `anchors`, `where`, `scale`, `text` or `together`, asks for the anchoring rules.
- **Arrangements re-place any document.** `arrangements` tries `stack-vertical` (one centred column), `side-by-side` (image beside the copy), `hero-top` (image above the copy) and `proportional` (the anchoring rules) on copies of the document, scores each with the composition, legibility, bounds and overlap checks and keeps the best. Copy is re-wrapped to its column with balanced lines and set smaller only down to `min_text`; `candidates` lists every score and `outcome` says whether the kept one passed (`validated`), none did (`needs_review`, with `findings`) or required copy does not fit (`validation_failed`).
- **Otherwise proportional.** Layers keep their margins or relative places, backgrounds stretch, photos cover, text scales but not below `min_text`, and layers that sat together move together (see [operations](../../reference/operations.md)).

Mark what may give way with `layer-intent` `priority`: `required` (the default) copy is never hidden or cut off, `optional` and `decorative` layers are hidden when they would be too small to read or an arrangement has no room (decorative first; the report lists them under `dropped`). Required copy that still does not fit is listed under `requirements` with what it missed. Give a photo a `focal` point (`[x, y]` fractions of its box) and a cover crop keeps it in view; `crops` reports each cropped image with the pixels it lost on each side.

```json
[
  {"type": "text", "name": "headline", "text": "Tide Pool Nights", "size": 96, "x": 80, "y": 120, "color": "#1d3557"},
  {"type": "text", "name": "body", "text": "Live music by the water every Friday in June", "size": 36, "x": 80, "y": 260, "color": "#1d3557"},
  {"type": "text", "name": "url", "text": "tidepool.example", "size": 24, "x": 80, "y": 700, "color": "#1d3557"},
  {"type": "layer-intent", "target": "url", "priority": "optional"},
  {"type": "adapt-layout", "size": "story", "arrangements": ["stack-vertical", "proportional"]}
]
```

For a campaign, `vixl_apply(workflow='adapt-sizes')` (CLI `vixl adapt-layout --sizes story leaderboard 1200x628 --directory out`) saves one adapted copy per size, takes the same settings in `options` (`arrangements` included) and runs the document's attached check suites on every copy, so each entry carries its `suites` results and an `outcome` (`suites: false` or `--no-suites` skips them). Auto-layout [stacks](../shapes/design-tools.md#empty-content-and-stacks), which work like CSS flexbox and grid, keep re-flowing inside each adapted size.

Standalone design-system pieces:

```json
{"type": "type-scale", "base": 18, "ratio": "golden", "prefix": "t-"}
{"type": "guidance", "name": "typography", "style": "typography"}
```

Built-in guidance now covers `overall`, `minimal`, `editorial`, `playful`, `logo`, `pixel-art`, `typography`, `color`, `layout`, `stacks`, `accessibility`, `print`, `icon`, `motion`, `brush` and `image-rights`.

Layouts are text compositions, which is why open requests drift toward posters. For icons, characters, scenes, patterns,
mandalas and diagrams, `vixl_reference(brief)` (CLI `vixl guide BRIEF`) names the approach, operations, layouts, looks and
styles for the kind of work and gives a runnable example, with the first layout's slots, the operation fields, the
checks and the export call under `first_build`; see [looks](../finishing/looks.md) and [styles](styles.md).

Layouts are a starting structure, not a finished design: inspect, check and refine them. For open-ended briefs, applying a layout first prevents the common failure modes of unconstrained generation (no hierarchy, crowded edges, low contrast, arbitrary sizes).

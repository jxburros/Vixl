# Recipes

Vixl is a headless design engine for AI agents; people can drive the same interfaces. See [new resources and SVG](resources.md) for 0.11 additions.

Each recipe is a single atomic batch where possible. Use them with MCP `vixl_apply`,
`vixl apply ops.json`, REST `POST /operations`, or `Project.apply`. Over MCP pass `check=true, preview=true` with
the batch, so the same call checks the result and shows it.

## Minimal examples

**MCP**

```text
vixl_document(action='list')                                   # see files; paths are relative to the workspace
vixl_document(action='create', path="poster.vixl", width=1080, height=1350, background="#101828")
vixl_apply(operations=[
  {"type":"import-image","path":"photos/portrait.jpg","name":"portrait"},   # a step: same atomic batch
  {"type":"resize","target":"portrait","width":1080,"keep_aspect":true},
  {"type":"align","target":"portrait","alignment":"top"},
  {"type":"gradient","name":"fade","width":1080,"height":600,"y":750,
   "stops":[{"offset":0,"color":"#10182800"},{"offset":1,"color":"#101828"}]},
  {"type":"text","name":"title","text":"AFTER HOURS","size":120,"color":"#f6ecd7"},
  {"type":"constrain","target":"title","constraints":{"center-x":"canvas.center-x","bottom":"canvas.bottom-120"}},
  {"type":"layer-style","target":"title","name":"drop-shadow","settings":{"blur":8,"dy":6,"opacity":0.6}}
], check=true, preview=true)                            # the edit, the check (overlap, contrast, bounds, legibility) and a preview
vixl_apply(operations=[{"type":"move","target":"title","y":900}], check=true, preview=true)   # every later edit the same way
vixl_export(path="poster.png")
# closer tests and looks are separate calls only when needed:
vixl_check(safe_area="5%") ; vixl_render(region=[0, 750, 1080, 600], max_width=1080, max_height=600)
```

**MCP, from a brief** ("make a launch post for our spring collection")

```text
vixl_document(action='create', path="spring.vixl", size="instagram-portrait")   # returns start: the rolled layout, its slots, margins
vixl_apply(operations=[{"type":"font-pair","pairing":"random","mood":"friendly"},   # heading + body typography
  {"type":"layout-apply","name":"split-screen","title":"Spring collection",
  "subtitle":"New colors, same perfect fit.","label":"Just landed","cta":"Shop now","palette":"spring","seed":11}])
vixl_apply(operations=[{"type":"import-image","path":"photos/spring.jpg","name":"hero"}])   # steps[0].result.asset: "assets/…"
vixl_apply(operations=[{"type":"replace-contents","target":"image","asset":"assets/…"},
  {"type":"remove","target":"hero"}], check=true, preview=true)   # the photo fills the frame; check fails while blanks remain
vixl_export(path="spring.png")
```

**CLI** (quote `#` colors; every edit autosaves)

```bash
vixl new 1080x1350 --background '#101828' -o poster.vixl
vixl -p poster.vixl add photos/portrait.jpg --name portrait
vixl -p poster.vixl resize portrait --width 1080
vixl -p poster.vixl text add 'AFTER HOURS' --name title --size 120 --color '#f6ecd7'
vixl -p poster.vixl constrain title --center-x canvas --bottom canvas.bottom-120
vixl -p poster.vixl layer-style title drop-shadow --settings '{"blur":8,"dy":6,"opacity":0.6}'
vixl -p poster.vixl render --out preview.png
vixl -p poster.vixl export poster.png
```

Or put the operations in a file and run `vixl -p poster.vixl apply ops.json` (atomic, one undo step).

## Poster / social graphic with responsive layout

```json
[
  {"type":"gradient","name":"bg","direction":"angled","angle":35,
   "stops":[{"offset":0,"color":"#152235"},{"offset":0.5,"color":"#b36881"},{"offset":1,"color":"#e8885c"}]},
  {"type":"swatch","name":"ink","color":"#f6ecd7"},
  {"type":"text","name":"title","text":"AFTER HOURS","size":110,"color":"@ink","align":"center"},
  {"type":"text","name":"subtitle","text":"Live jazz · Fridays","size":40,"color":"@ink"},
  {"type":"constrain","target":"title","constraints":{"center-x":"canvas.center-x","center-y":"canvas.center-y-40"}},
  {"type":"constrain","target":"subtitle","constraints":{"center-x":"canvas.center-x","top":"title.bottom+24"}},
  {"type":"layer-style","target":"title","name":"drop-shadow","settings":{"dy":6,"blur":10,"opacity":0.5}}
]
```

Then retarget sizes without re-layout: `{"type":"canvas","preset":"story"}` (constraints reflow), or
keep one document with `artboard` ops (`{"type":"artboard","name":"story","preset":"story"}`) and
export each via `artboard=` / `vixl export-screens`.

QA: `vixl_check(safe_area="5%")` (overlap, contrast, cut-off content, thumbnail legibility; for
YouTube add `avoid=[["85%","85%","15%","15%"]]` for the timestamp), then
`vixl_check(action='validate', profile="instagram-post")`. `vixl_check(action='measure', target="title")` gives the exact contrast.

## Photo cleanup (non-destructive)

```json
[
  {"type":"select","shape":"none"},
  {"type":"denoise","target":"photo","luminance":50,"chroma":60},
  {"type":"auto-tone","target":"photo"},
  {"type":"contrast","target":"photo","amount":8},
  {"type":"saturation","target":"photo","amount":-5},
  {"type":"sharpen","target":"photo","amount":1.2},
  {"type":"vignette","target":"photo","strength":0.3,"radius":0.8}
]
```

`denoise` is a real edge-preserving denoise (non-local means), not a blur: use it for grain and colour noise before sharpening, and keep `search` at 3 for very large photos. Tweak later with `effect-set` (`effect` = index or `fx_` ID from `inspect`), toggle with
`effect-disable`. Save the stack as a preset (`preset-save`) and reuse it (`preset-apply`) — or for
a folder: `vixl batch './in/*.jpg' --run cleanup.vixlscript --output ./out`.

## Local edit through a selection

```json
[
  {"type":"select","shape":"ellipse","x":300,"y":120,"width":400,"height":400,"feather":30},
  {"type":"brightness","target":"photo","amount":15},
  {"type":"select","shape":"invert"},
  {"type":"blur","target":"photo","amount":6},
  {"type":"select","shape":"none"}
]
```

The effects keep their captured selections; clearing at the end prevents surprises in later edits.

## Cut-out with a mask

```json
[
  {"type":"select","shape":"color","color":"#ffffff","tolerance":20},
  {"type":"select","shape":"invert"},
  {"type":"mask","target":"product","action":"from-selection"},
  {"type":"select","shape":"none"}
]
```

Or with a provider: `vixl_ai_remove_background(layer="product")`.

## Template with variables and image slots

```json
[
  {"type":"variable","name":"headline","value":"Summer Sale"},
  {"type":"variable","name":"accent","value":"#ff5a36"},
  {"type":"text","name":"headline","text":"${headline}","size":96,"color":"${accent}"},
  {"type":"frame","name":"hero","asset":"assets/<sha256>.png","width":800,"height":600,"fit":"fill"},
  {"type":"variable","name":"hero_asset","value":"assets/<sha256>.png"},
  {"type":"replace-contents","target":"hero","variable":"hero_asset"}
]
```

Variants: `vixl_render(variables={"headline":"Winter Sale"})`,
`vixl_export(path="winter.png", variables={...})`, or CSV in the CLI:
`vixl render --data rows.csv --out campaign` (headers = variable names; image columns may hold asset
IDs or file paths relative to the CSV). Get embedded asset IDs from
`vixl_document(action='inspect', verbose=true)` / `vixl manifest`.

## Evenly spaced row of cards

```json
[
  {"type":"shape","shape":"rounded-rectangle","name":"card","width":300,"height":400,"radius":24,"fill":"#1f2a3d","y":200},
  {"type":"duplicate","target":"card","name":"card2"},
  {"type":"duplicate","target":"card","name":"card3"},
  {"type":"distribute","targets":["card","card2","card3"],"axis":"horizontal","gap":40},
  {"type":"group","name":"cards","targets":["card","card2","card3"]},
  {"type":"align","target":"cards","alignment":"center"}
]
```

Verify: `vixl_check(action='spacing', targets=["card","card2","card3"], axis="horizontal", expected=40, tolerance=0)`.
(Spacing targets must be siblings — they still are, inside the group.)

## Pattern: stripes clipped to a shape

```json
[
  {"type":"shape","shape":"ellipse","name":"sun","width":640,"height":640,"x":220,"y":40,"fill":"#e8885c"},
  {"type":"shape","shape":"rectangle","name":"stripe","width":700,"height":6,"x":190,"y":360,"fill":"#152235"},
  {"type":"repeat","target":"stripe","count":8,"dy":37,"dh":2},
  {"type":"group","name":"stripes","targets":["stripe"]},
  {"type":"clip","target":"stripes","base":"sun"}
]
```

## Pixel sprite with a 2-frame animation

```json
[
  {"type":"canvas","width":16,"height":16,"background":"transparent"},
  {"type":"pixel-art","name":"coin","palette":{".":"transparent","g":"#ffc44d","s":"#9c5f22","w":"#fff3bd"},
   "rows":["8.","4.4s","3.s4g","2.s5g","2.s5g","2.s5g","2.s5g","2.s5g"],"mirror":"xy"},
  {"type":"frame-save","name":"idle","duration":150},
  {"type":"pixel-draw","target":"coin","rows":{"5":"..s..wwwwww..s.."}},
  {"type":"frame-save","name":"glint","duration":100},
  {"type":"animation-set","order":["idle","glint"],"loop":0}
]
```

Rows take run-length counts (`"4.4s"` = `"....ssss"`; literal when a palette symbol is a digit); `mirror` `"x"`/`"y"`/`"xy"` completes the sprite from its left half, top half or quarter (give `width`/`height` one less than double for a centre line). A later frame gives only what changed: `pixel-draw` with `rows` `{index: row}` and/or `cells` `[[x,y,symbol],…]`.
Inspect as text with `vixl_check(action='pixels', target="coin")`; preview `vixl_render(action='animation', name="glint", scale=8)`;
export `vixl_export(kind='animation', path="coin.gif", format="gif", scale=8)` or, for a game engine,
`path="coin.png", format="sheet"` (writes `coin.png` + `coin.json`). Static enlargements: `sampling="nearest"`.

Several animations in one document: save every pose with `frame-save`, then give each cycle its own
subset, order and timing, and export them separately. Recolour all poses at once with `frames-edit`
(add `"scene": true` to keep the working scene in step so the next `frame-save` stays consistent):

```json
[
  {"type":"animation-set","name":"idle","order":["idle1","idle2"]},
  {"type":"animation-set","name":"walk","order":["walk1","walk2","walk3","walk2"],"duration":120},
  {"type":"frames-edit","scene":true,"operations":[
    {"type":"pixel-palette","target":"upper","colors":{"Y":"#d93a2b"}}]}
]
```

`vixl_export(kind='animation', path="keeper-walk.gif", animation="walk", scale=8)` (likewise `.webp`/`.mp4`), and
`format="sheet"` once for a sprite sheet whose JSON lists every frame rectangle plus the animations.

A character sheet for a game engine (rows of facings × columns of frames): declare the grid, draw each frame in
its cell with `pixel-draw` (`ellipse`, `rect`, `line`, `fill`; `only` to shade existing cells), and derive the
rest with `duplicate` + `pixel-transform`:

```json
[
  {"type":"sprite-sheet","cell":[16,16],"rows":["down","left","right","up"],"columns":2,
   "clips":{"walk":{"duration":120},"idle":{"frames":[0]}}},
  {"type":"pixel-art","name":"left-0","cell":["left",0],"width":16,"height":16,
   "palette":{".":"transparent","s":"#ffcc99","h":"#7a4a21","d":"#4a2c12"}},
  {"type":"pixel-draw","target":"left-0","tool":"ellipse","x":3,"y":1,"width":10,"height":9,"color":"s"},
  {"type":"pixel-draw","target":"left-0","tool":"rect","x":0,"y":0,"width":16,"height":4,"color":"h","only":["s"]},
  {"type":"duplicate","target":"left-0","name":"left-1"},
  {"type":"pixel-transform","target":"left-1","shift":[0,1]},
  {"type":"move","target":"left-1","cell":["left",1]},
  {"type":"duplicate","target":"left-0","name":"right-0"},
  {"type":"pixel-transform","target":"right-0","flip":"horizontal"},
  {"type":"move","target":"right-0","cell":["right",0]}
]
```

`vixl_export(kind="animation", path="hero.png", format="sheet", scale=2)` writes `hero.png` and `hero.json` with
the clips (`walk-down`, `idle-left` …: row, loop, frame rectangles, durations); `metadata="aseprite"` writes
Aseprite's frames and frameTags instead. To place finished sprites in a composition at 3×, import them with
`{"type":"import-image","path":"hero.png","name":"hero","scale":3,"sampling":"nearest"}` (or `scale`/`resize` with
`sampling: "nearest"` later); the layer keeps crisp pixels in every export.

## Explore alternatives safely

```text
vixl_document(action='checkpoint', ref="base")
… edits …                     → vixl_document(action='branch', ref="warm")
vixl_document(action='checkout', ref="base")
… other edits …               → vixl_document(action='branch', ref="cool")
```

MCP: `vixl_render(action='compare', before="warm", after="cool")` returns both side by side (or
`mode="diff"` to highlight changes). CLI: `vixl compare warm cool --out compare.png`. Use a transaction
(`begin` … `commit`/`rollback`) when a multi-call change should be a single undo step.

## Brand system

```json
[
  {"type":"swatch","name":"brand","color":"#e8885c"},
  {"type":"style-define","name":"Heading","settings":{"size":80,"color":"@brand"}},
  {"type":"style-define","name":"Centered","kind":"paragraph","settings":{"align":"center","spacing":8}},
  {"type":"style-apply","target":"title","name":"Heading"},
  {"type":"style-apply","target":"title","name":"Centered","kind":"paragraph"},
  {"type":"symbol","target":"logo","name":"Brandmark"},
  {"type":"symbol-instance","symbol":"Brandmark","name":"footer-logo","x":40,"y":980,"width":80,"height":80}
]
```

Redefining `brand` or `Heading` later updates every linked layer; editing `logo` updates instances.

## Open brief → structured design (layouts)

```text
vixl_reference('slides')                                               # layouts with slots, operation fields, checks, export
vixl_document(action='create', path="talk.vixl", size="slide")
vixl_apply(operations=[{"type":"layout-apply","name":"slide-title",
  "title":"Designing for agents","subtitle":"Jordan Lee · Product Design","caption":"Conf 2026","seed":2}],
  check=true, preview=true)
# Not right? Try another seed or pin choices, replacing the previous layout:
vixl_apply(operations=[{"type":"layout-apply","name":"slide-title","replace":true,"seed":9,
  "title":"Designing for agents","subtitle":"Jordan Lee · Product Design","mode":"dark","type_scale":"golden"}])
# Retint everything by editing one role swatch:
vixl_apply(operations=[{"type":"swatch","name":"accent","color":"oklch(0.68 0.17 35)"}])
```

## Print-ready flyer

```bash
vixl new letter --bleed -o flyer.vixl
vixl -p flyer.vixl layout apply event-poster --set title='Summer Night Market' --set label='Sat · June 21' \
  --set body=$'6 pm – 11 pm\nRiverside Park\nFree entry' --set cta='RSVP' --palette sunset --seed 5
vixl -p flyer.vixl check --checks bounds overlap contrast print
vixl -p flyer.vixl export flyer-proof.png --proof --scale 0.25
vixl -p flyer.vixl export flyer.pdf --cmyk --ink-limit 300        # add --icc PRINTER.icc when supplied
```

## Logo and icon set

```bash
vixl new logo-horizontal -o logo.vixl
vixl -p logo.vixl layout apply logo-horizontal --set title='Harbor' --set subtitle='Coffee roasters' --seed 2
vixl -p logo.vixl export logo.svg --svg-policy strict
vixl new favicon -o icon.vixl
vixl -p icon.vixl layout apply app-icon --set title='Harbor' --palette ocean
vixl -p icon.vixl export-icons --out icons --set all
```

## Hand-drawn accent

```text
vixl_apply(operations=[
  {"type":"paint-layer","name":"marks"},
  {"type":"paint","target":"marks","brush":"marker","points":[[120,610],[420,600],[700,615]],"size":26,"color":"alpha(@accent, 0.7)"},
  {"type":"paint","target":"marks","brush":"brush-pen","points":[[760,540],[800,490],[860,495],[880,540],[860,600]],"size":10,"color":"@ink"}])
```

Through MCP and REST a stroke is given as `points` (an SVG `path` string on `paint` is CLI and Python only).

## Animated social post

```text
vixl_apply(operations=[
  {"type":"timeline-set","duration":"3s","fps":24},
  {"type":"animate-preset","target":"label","preset":"fade-in","duration":"0.4s"},
  {"type":"animate-preset","target":"headline","preset":"slide-in-up","start":"0.2s","duration":"0.7s"},
  {"type":"animate-preset","target":"cta","preset":"pop-in","start":"0.9s","duration":"0.5s"},
  {"type":"animate-preset","target":"cta","preset":"pulse","start":"2s","duration":"0.6s"}])
vixl_render(action='timeline', count=8)
vixl_export(kind='timeline', path="post.mp4")          # needs ffmpeg; otherwise post.webp or post.gif
```

A new timeline of 10 s or less is a seamless loop, so entrances play back before the
loop restarts; add `"loop_mode":"off"` (or `"loop":1`) to `timeline-set` for a post that plays once and holds.


## Character, scene and mandala (no text layout)

Open brief, no copy to set: ask `vixl_reference("a mascot for a coffee brand")` first. It returns the approach,
operations, looks and a runnable example for the kind of work (character, scene, pattern, mandala, icon, logo …).

```json
{"operations":[
  {"type":"shape","shape":"ellipse","name":"body","x":140,"y":160,"width":240,"height":260,"fill":"#ffd23f"},
  {"type":"shape","shape":"ellipse","name":"eye-left","x":200,"y":250,"width":34,"height":44,"fill":"#222"},
  {"type":"shape","shape":"ellipse","name":"eye-right","x":286,"y":250,"width":34,"height":44,"fill":"#222"},
  {"type":"group","name":"mascot","targets":["body","eye-left","eye-right"]},
  {"type":"look","target":"mascot","look":"soft-shadow"}
]}
```

A mandala is one petal and `radial-repeat`, then a glow:

```json
{"operations":[
  {"type":"shape","shape":"ellipse","name":"petal","x":380,"y":120,"width":40,"height":150,"fill":"#7c3aed"},
  {"type":"radial-repeat","target":"petal","count":12,"cx":"50%","cy":"50%","mirror":true,"name":"ring"},
  {"type":"look","target":"ring","look":"glow","color":"#c4b5fd"}
]}
```

A scene stacks a gradient sky, a glowing sun, hills (`allow_crop` for the bleed) and an `organic` tree, then
`look grain`. Water is `organic` preset `water` (filled bands, not line waves); night scenes add `star-field`, `haze`
behind lights, `string-lights` and a `reflection` below the waterline, and `vixl_reference(brief)` lists the brief's
`motifs` (a cup with steam, a lighthouse in the sea) with the shapes that draw them. Tag a style with `vixl_reference('styles')` and run `check --checks style`.

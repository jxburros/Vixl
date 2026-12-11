# Workflow: start here, one-call builds and the core loop

The full default path and the loop the [skill entry point](../SKILL.md) summarizes. Tests and composition checks are
in [testing](testing.md); exact operation fields in [operations](operations.md).

## Start here (the default path)

A new piece with a text frame is one call: `vixl_apply(create={path, purpose or size, layout: {name, …slots}, look,
suites: "composition"}, preview=true)` runs steps 1–5 below atomically ([one call for a new piece](#one-call-for-a-new-piece)).
The steps are for edits, for art without a text frame, and for reading what the one call did. For any new piece,
and above all an open-ended brief ("make a few cool things"), keep this order instead of improvising freehand shapes:

1. **What am I making?** `vixl_reference(brief)` (CLI `vixl guide a mascot for a coffee brand`) maps a brief
   to its kind (poster, social card, logo, icon, character, scene, pattern, mandala, diagram, slides …)
   and returns the operations, layouts, looks and styles that suit it, with a working example. The same response
   carries what a first build needs, so no other lookup has to follow it: `create` (the object for
   `vixl_apply(create=…)`: path, size, purpose, first layout) and `first_build` (`loop`, the three calls; `canvas`;
   `layout`, the first layout's slots with a hint each; `operations`, the fields of the kind's main operations;
   `craft`, the opening of each guidance text; `checks`, what `check=true` runs and the starter suite; the export
   call is the loop's last step).
   `vixl_reference("operations")` lists every operation by purpose. Layouts are *text compositions*:
   ten requests for different things are not ten posters. Icons, characters, scenes and patterns are
   built from `shape`, `pen`, `pathfinder`, `organic` and `radial-repeat`; characters are grouped parts
   with a `pivot` at each joint, patterns scatter motifs rather than tile a grid, and animation loops
   are `motion` recipes (`period`, several `targets`, `stagger`). A kind names the guidance to read:
   `vixl_reference("looping-motion")` (or `natural-motion`, `character-rigging`, `imperfection` …)
   returns the text. A brief that implies a setting also returns `motifs`: draw those specific things
   (a cup with steam, a lighthouse standing in filled water), not a disc or a box standing in for them.
2. **Layout** — `vixl_document(action='create', purpose="social"|"slides"|"logo"…)` picks the size and returns
   `start`: the rolled layout, its slots with hints, the palette, type scale and density a sparse `layout-apply`
   inherits, the margin and safe area in pixels, other layouts the purpose prefers and the next call. A named
   size that implies a purpose (`size="instagram-post"`) returns it too; `width`/`height` or no size (1080×1080)
   return no `start`. Then `layout-apply` with every slot filled (`vixl_reference('layouts')` lists the rest). An unfilled image slot comes back
   with `next_steps` (import, resource, draw, or AI) and its bounds.
3. **Fonts** — creation records the rolled pairing and the first batch with text installs it from the font cache
   or network (`font_install` in that result says so); otherwise, or to choose, `vixl_reference('fonts')` →
   `font-pair` (the bundled font is a proofing fallback).
4. **Finish** — apply a `look` (glow, soft-shadow, hard-shadow, gradient, grain, paper …) so flat shapes
   read as finished work; when the brief names a style (swiss, brutalist, art-deco, kawaii …) use
   `vixl_reference('styles')` and `style-set`, then `check --checks style`. A finish is a look on the surface; it is
   not the *finishing pass* of step 6.
5. **Test** — write the brief's requirements as a check suite before you build ([testing](testing.md)), and run it with
   every batch (`check=true, suites=true, preview=true` on the apply): fix the `fix` findings, glance at `review`, accept `informational` ones;
   mark a deliberate edge crop with `layer-intent` `allow_crop`, and deliberately faint text with
   `layer-intent` `waive: [{check: "contrast", reason}]` (waived findings stay listed as informational).
   `vixl_apply(..., check=true, suites=true, preview=true)` returns the findings (the batch's
   layers plus every `fix` and every composition finding), the suite rules that did not pass and a small
   preview with the edit itself, so the loop is one call.
6. **Finishing pass, then export** — passing checks prove the piece is correct, not that it reads as
   designed. The pass is sized to the purpose's tier (`finishing_pass` in `vixl_reference(kind)`, from the
   house-style purpose data): social and quick web (social, slides, diagram, motion) stop once `vixl_check` and the
   suite pass and the preview reads well, then export (step 5); print and brand work (poster, document, form, logo)
   takes the whole pass. Once `vixl_check` and your suite pass:
   1. **Check composition**: `vixl_check(checks=["composition"])` reports dead bands, margin drift,
      uneven rhythm, crowding and clumped scatter as `review` findings, and flat type hierarchy, one weight, no focal
      point and an unused accent. `vixl_apply(workflow='repair-layout')` repairs most spacing findings without adding a
      finding (a dry run by default; see [composition checks](testing.md#composition-checks)); the hierarchy ones come
      back as suggestions. [Finishing pairs](finishing-pairs.md) show the operations that close each gap.
      If the whole composition is generic, `vixl_apply(workflow='variations')` shows 2–4 seeded rolls on one contact sheet
      and changes nothing; apply the chosen tile's `roll` step.
   2. **Critique** in a few lines against the finishing checklist (`vixl_reference('finishing')`, CLI
      `vixl guide finishing`), naming the layer for each miss.
   3. **Fix** everything the critique found in **one** batch (`check=true, preview=true`), not a string
      of nudges. With `check` the result lists every composition finding and `check.regions`, the two
      weakest regions (the most findings, else the densest text and the largest empty area); with
      `preview` their real-size crops come back after the preview (`preview={regions: 0}` leaves them out).
   4. **Look at real size** at two regions: the crops of step 3 are 1:1. For another place (the focal
      point, a detail) `vixl_render(region=[x, y, w, h], max_width=w, max_height=h)` is 1:1. The
      default preview is reduced; halos, crowding, runts and ragged edges only show at real size.
   5. **Export**: `vixl_check(profile="final")` (it also fails on unresolved review findings, composition
      included), then `vixl_export`.

## One call for a new piece

When you already know the size, layout slots, look and operations,
`vixl_apply(create={…})` (CLI `vixl compose --request req.json --preview p.png`) runs steps 1–5
atomically: nothing is saved or exported unless every step succeeds, and an error carries `step`
(request, create, fonts, layout, style, look, operations, check, suites, preview, save, export). `suites` (a starter
such as `"composition"`, a list of names, or `true` for the suites the operations attached) runs them in the same call
and reports them under `suites`; `strict=true` refuses to save while `check` has `fix` findings or a suite fails;
`dry_run=true` builds, checks and previews without writing. Layout `image`/`images`
take workspace paths or https URLs (one-call memes); `background` survives the layout; `style` sets the layout's
alignment and palette and installs its font pairing where you left them open. Keep editing the result with
`vixl_apply`.

## The core loop (do this every time)

0. **Start right** (see *Start here* above: guide → layout → fonts → finish → test → finishing pass) — for a new piece, create it from a named size (`size="instagram-portrait"`,
   `"letter"` with `bleed`, `"favicon"`, `"logo-horizontal"` …) rather than guessed pixels. If the brief
   is open-ended, apply a fitting layout (`layout-apply`) and refine it instead of improvising a
   composition from scratch. Choose a font pairing first (`font pair`), fill every slot the layout
   lists with real copy, and when the brief leaves the look open, roll (`roll`, `seed: "random"`) a few
   times and compare previews. To fill blanks after a first pass, re-apply with the copy,
   `replace: true` and the reported `seed` so the composition stays the same; to change copy later,
   `update: true` with the new slots re-runs the recipe and keeps manual style edits.
1. **Orient** — inspect before editing. MCP: `vixl_document(action='inspect')` returns a compact summary
   (one line per layer with `bounds`; `verbose=true` for every field, `target=` for one layer).
   CLI: `vixl -p F.vixl inspect --json` / `vixl layers`. Note canvas size, layer names/IDs and
   bounds (`[x, y, width, height]` after constraints).
2. **Plan a batch** of canonical operations. Group related edits into one atomic call.
3. **Dry-run anything risky** (`dry_run: true` / `vixl apply ops.json --dry-run`). It returns the
   changes without saving.
4. **Apply, check and look in one call:** `vixl_apply(operations=[…], check=true, preview=true)` is the normal
   edit; a separate `vixl_check` or `vixl_render` call is for a closer test or look (steps 5 and 7), not for every
   batch. Read the returned change summary — new layers come back with ID, name, type and
   `bounds`; changed layers list only their new values. If it contains `normalized`, note the
   canonical spelling it reports and use that next time. Then read `check` and look at the preview.
5. **What the check tests:** `check=true` (`vixl_check` / `vixl check` on its own) reports content cut off by the canvas,
   overlapping text (and decoration running through text, for review), text hidden under a layer stacked above it, low WCAG contrast, safe-area or reserved-zone violations (`safe_area="5%"`,
   `avoid=[[x,y,w,h]]`) and text too small at thumbnail width (on print sizes: below 6 pt). It lists only problems.
   Secondary text too small, light or faint at the size the piece is really seen (cover art at 120 px, a book
   cover at 160 px, a projected slide, a poster across a room) is a `use-size` review finding naming the
   font size or weight it needs; mark ornaments `decorative: true`.
   Then run your own suite (`vixl_apply(workflow='check', request={suite: NAME})`, or `suites=true` on the apply) for
   this brief's requirements; see [testing](testing.md). Fix failures before step 6.
   **Measure, don't eyeball,** when precision matters: `vixl_check(action='measure')` / `vixl info` (colors,
   WCAG contrast of a text layer), `vixl_check(action='spacing')` / `vixl spacing` (gaps),
   `vixl_check(action='validate')` / `vixl validate` (bounds, aspect ratios, assertions).
6. **Finishing pass** (a critique and polish; a *finish* is the look of *Start here* step 4). Run
   `vixl_check(checks=["composition"])` for dead bands, margin drift, uneven rhythm, crowding and clumped
   scatter (workflow `repair-layout` repairs most); write a short critique against the craft checklist
   (`vixl_reference("finishing")`), naming the layer for each miss; then make every fix in one batch with
   `check=true, preview=true`, or `undo` an edit that did not help.
7. **Look closer, at real size.** The preview of step 4 is reduced (`vixl_render()` returns the same image,
   ≤1024 px and ≤1 MiB by default). The fix batch of step 6 already returned 1:1 crops of the two
   weakest regions (`check.regions`). For any other place, such as the focal point or a detail:
   `region=[x,y,w,h]` with `max_width=w, max_height=h` (a larger max enlarges the region up to 8x);
   `isolate=["mascot"]` shows one object alone, cropped to it.
   `vixl_render(action='compare')` shows previous vs current (also with `isolate`).
   CLI: `vixl render --out /tmp/preview.png` then view the file. Never declare a visual
   task done without looking.
8. **Export** after `vixl_check(profile="final")` passes (it also fails on unresolved review findings):
   `vixl_export` / `vixl export`. Profiles: `draft` fails only on errors, `review` on `fix` findings (as a plain
   check does) and runs every attached suite, `final` also fails on `review` findings and adds the `color_vision` and
   `composition` checks; a workspace `.vixl-checks.json` defines more.
   A `.psd` path writes a layered Photoshop handoff file (one pixel layer per layer, groups kept, text as pixels).
   `psd_text: "editable"` also writes plain text as type layers (`editable_text`; the rest stays pixels with a
   reason under `text_as_pixels`); it is not yet confirmed in Photoshop or Photopea, so do not promise it.
   A `.ttf`, `.otf` or `.woff` path writes the font drawn in the document (`font-design`, `font-grid`,
   `font-glyph`; see [typography](typography.md#making-a-font)).

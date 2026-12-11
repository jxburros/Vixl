"""Typed, described request fields for every workflow action, and the check-suite object.

``vixl_reference('workflows')`` publishes these so an agent can build a request from the tool surface
alone. They are descriptive: ``workflows.dispatch`` and the owning modules still validate.
"""

from copy import deepcopy


STR = {"type": "string"}
PATH = {"type": "string", "description": "Workspace-relative path."}
COLOR = {"type": "string", "description": "Any Vixl color: name, #hex, rgb()/hsl()/…, or @swatch."}
STRINGS = {"type": "array", "items": STR}
REGION = {"type": "array", "items": {"type": "integer"}, "minItems": 4, "maxItems": 4,
          "description": "Integer [x, y, width, height] inside the canvas."}
SCALAR = {"type": ["string", "number", "boolean"]}
REPAIR = {"anyOf": [{"type": "boolean"}, {"type": "array", "items": {
    "type": "string", "enum": ["fit-text", "contrast-ink", "safe-area-nudge"]}}],
    "description": "Apply the built-in repair for each failure the map covers (fit-text within the minimum size, text "
                   "colour toward the role ink, nudge inside the safe area; unfilled blanks are held for review) to "
                   "the candidate; kept only if the suites then pass. true for every kind, or a list of kinds."}

COVERAGE_AXIS = {"anyOf": [{"type": "string", "enum": ["all"]},
                           {"type": "array", "items": {"type": ["string", "integer"]}, "minItems": 1}]}

# A value read from another document when the suite runs (#558); accepted by expected, to and ratio.
REF = {"type": "object", "properties": {"ref": {
    "type": "string", "description": "'doc.vixl#layer.field' (a field of a layer, or of canvas, as drawn) or "
                                     "'doc.vixl#suite:rule-id' (the same field of a rule of that document's suite)."}},
    "required": ["ref"], "additionalProperties": False,
    "description": "Read the value from another workspace document each run: {ref: 'master.vixl#logo.fill'}. "
                   "At most 8 per suite; a missing document, layer or rule needs review."}


def _or_ref(base, description):
    """``base`` or a ref, with its own description (shared constants are never mutated)."""
    plain = {key: value for key, value in base.items() if key != "default"}
    types = [plain["type"]] if isinstance(plain["type"], str) else list(plain["type"])
    found = {"type": sorted(set(types) | {"object"}), "anyOf": [plain, REF], "description": description}
    if "default" in base:
        found["default"] = base["default"]
    return found


# Check suite (assert-rule format). Rule fields per kind live in assurance.RULE_FIELDS; each
# rule needs a unique id and a kind, and may set severity and pages.
RULE_KINDS = ("container", "palette", "assert", "design", "property", "gap", "unchanged", "pixels", "text-fit", "alpha",
              "spacing", "relation", "contrast", "color", "ink", "balance", "hierarchy", "count", "focal", "text", "budget")
RULE_PROPERTIES = {
    "id": {"type": "string", "description": "Unique rule ID within the suite; shown in results."},
    "kind": {"type": "string", "enum": list(RULE_KINDS),
             "description": "What the rule measures: assert (expression), property, gap, text-fit, design "
                            "(checks.py options), palette, container, unchanged, pixels, alpha, spacing (equal "
                            "gaps), relation (position, alignment, distance or margin), contrast (one layer's "
                            "text contrast), color (pixel or region colour), ink (how much of a region is drawn), "
                            "balance (visual centre of mass), hierarchy (type sizes step down), count (layers "
                            "matching a name), focal (on a thirds/golden/centre point), text (the copy: phrases, "
                            "patterns, character and word limits) or budget (layers, fonts, bytes, image ppi, render time)."},
    "severity": {"type": "string", "enum": ["error", "warning"], "default": "error",
                 "description": "A failed warning needs review instead of failing the suite."},
    "pages": {**COVERAGE_AXIS, "description": "Limit the rule to these pages (names, ids or 1-based numbers; "
                                              "default every page). On other pages it reads not_applicable with a "
                                              "reason; an unknown page reads needs_review."},
    "expression": {"type": "string",
                   "description": "assert: bounded assertion, e.g. 'layer.logo.bounds within canvas', "
                                  "'canvas.width >= 1080', 'text.title.font-size >= 24', 'layer.logo.opacity == 1'."},
    "target": {"type": "string", "description": "Layer ID or name (property, text-fit, relation, contrast, focal; "
                                                 "container may omit it); count and text: a name, glob ('bullet-*') "
                                                 "or 'group:NAME' (default '*')."},
    "targets": {"type": "array", "items": STR, "minItems": 2,
                "description": "spacing: sibling layers whose gaps should be equal (or expected); hierarchy: text "
                               "layers from most to least important."},
    "to": _or_ref({"type": "string"}, "relation: the other layer, or 'canvas' (or {ref} to read the name from "
                                      "another document)."),
    "position": {"type": "string", "enum": ["left-of", "right-of", "above", "below", "inside", "contains",
                                            "overlapping", "apart"],
                 "description": "relation: where target must sit relative to to (apart: not overlapping)."},
    "align": {"type": "array", "items": {"type": "string", "enum": ["left", "center-x", "right", "top", "center-y",
                                                                   "bottom"]},
              "description": "relation: edges target and to must share (within tolerance)."},
    "bounds": {"type": "string", "enum": ["box", "ink"], "default": "box",
               "description": "relation: compare layer boxes or drawn ink."},
    "point": {"type": "array", "items": {"type": "integer"}, "minItems": 2, "maxItems": 2,
              "description": "color: integer [x, y] canvas pixel to sample (or give region for an average)."},
    "background": {**COLOR, "description": "ink/balance: count pixels that differ from this colour. Omitted: "
                                            "everything except the canvas colour and backdrop layers (role "
                                            "background, or a full-canvas solid, gradient, image or rectangle)."},
    "ratio": _or_ref({"type": "number", "minimum": 1, "default": 1.2},
                     "hierarchy: each rendered font size must be at least this many times the next (or {ref}, e.g. "
                     "the ratio of a master document's rule: {ref: 'master.vixl#brand:type-scale'})."),
    "layer_type": {"type": "string", "description": "count: only layers of this type (text, shape, image …)."},
    "grid": {"type": "string", "enum": ["thirds", "golden", "center"], "default": "thirds",
             "description": "focal: the composition points target's centre should sit near."},
    "field": {"type": "string", "description": "property: the layer field to read, e.g. 'color', 'x', 'opacity'."},
    "expected": {"type": ["string", "number", "boolean", "array", "object", "null"],
                 "description": "property: required value; gap/spacing: required distance in pixels; color: the "
                                "colour; balance: [x, y] centre as fractions of the region (default [0.5, 0.5]). "
                                "{ref: 'master.vixl#logo.fill'} reads it from another document each run."},
    "tolerance": {"type": "number", "minimum": 0,
                  "description": "Allowed difference: numbers for property/gap/spacing/relation (default 1 px), "
                                 "0–255 colour distance for palette, 0–255 channel difference for pixels and color "
                                 "(default 12), 0–255 level counted as ink (default 24), a fraction of the region "
                                 "for balance (default 0.1), pixels for focal (default 5% of the shorter side)."},
    "before": {"type": "string", "description": "gap: the first sibling layer."},
    "after": {"type": "string", "description": "gap: the second sibling layer."},
    "axis": {"type": "string", "enum": ["horizontal", "vertical"], "default": "vertical",
             "description": "gap/spacing: direction of the distance."},
    "minimum": {"type": "number", "description": "text-fit: smallest allowed font size; alpha: lowest fraction "
                                                  "of non-opaque pixels; contrast: lowest ratio (default 4.5); "
                                                  "relation: smallest gap, or smallest margin when inside; ink: "
                                                  "lowest drawn fraction (0–1); count: fewest layers."},
    "maximum": {"type": "number", "description": "alpha: highest fraction (0–1) of pixels with alpha below 255; "
                                                  "relation: largest gap or margin; ink: highest drawn fraction "
                                                  "(0–1); count: most layers."},
    "options": {"type": "object", "description": "design: arguments for the design check, e.g. {checks: "
                                                  "['bounds', 'contrast'], safe_area: '5%', min_contrast: 4.5}."},
    "palette": {"type": "string", "description": "palette: name of a palette (defaults to the applied one)."},
    "colors": {"type": "array", "items": STR, "minItems": 2,
               "description": "palette: allowed colors, instead of a palette name."},
    "max_fraction": {"type": "number", "minimum": 0, "maximum": 1, "default": 0.01,
                     "description": "palette: share of pixels allowed outside the palette."},
    "alpha_min": {"type": "integer", "minimum": 1, "maximum": 255, "default": 1,
                  "description": "palette: lowest alpha that counts as drawn."},
    "region": {**REGION, "description": "palette/pixels/color/ink/balance: [x, y, width, height] to measure "
                                        "(default whole canvas)."},
    "snapshot": {"type": "object", "description": "unchanged: captured layer (written by suite-capture)."},
    "pattern": {"type": ["string", "array"], "items": STR,
                "description": "text: regular expression (or list) each selected layer's drawn text must match."},
    "contains": {"type": ["string", "array"], "items": STR,
                 "description": "text: phrase (or list) that must appear somewhere in the selected layers' copy, "
                                "e.g. 'Terms apply'."},
    "forbid": {"type": ["string", "array"], "items": STR,
               "description": "text: regular expression (or list) no selected layer may match, e.g. "
                              "'(?i)\\bfree\\b'."},
    "min_characters": {"type": "integer", "minimum": 0,
                       "description": "text: fewest characters in each selected layer (line breaks not counted)."},
    "max_characters": {"type": "integer", "minimum": 0,
                       "description": "text: most characters in each selected layer (line breaks not counted)."},
    "min_words": {"type": "integer", "minimum": 0, "description": "text: fewest words in each selected layer."},
    "max_words": {"type": "integer", "minimum": 0, "description": "text: most words in each selected layer."},
    "case": {"type": "string", "enum": ["sensitive", "insensitive"], "default": "sensitive",
             "description": "text: whether pattern, contains and forbid match letter case."},
    "brand": {"type": "boolean", "default": False,
              "description": "text: also forbid the words brand.json lists under words.forbid (whole words, any case)."},
    "spelling": {"type": "boolean", "default": False,
                 "description": "text: also fail on words the spelling dictionary does not know (brand words.allow, "
                                "facts and .vixl/dictionary.txt are accepted); a missing dictionary is needs_review."},
    "max_layers": {"type": "integer", "minimum": 0, "description": "budget: most drawn layers (as count counts them)."},
    "max_fonts": {"type": "integer", "minimum": 0, "description": "budget: most distinct fonts drawn by text."},
    "max_bytes": {"type": "integer", "minimum": 0,
                  "description": "budget: largest document size in bytes (JSON with undo history plus embedded files, "
                                 "before compression)."},
    "min_ppi": {"type": "number", "minimum": 1,
                "description": "budget: lowest effective resolution of a placed image at the canvas dpi (300 when "
                               "unset), as the print check measures it."},
    "max_ppi": {"type": "number", "minimum": 1,
                "description": "budget: highest effective resolution of a placed image; an image with over 4x the "
                               "source pixels it needs at this ppi is over-resolved too (wasted pixels)."},
    "max_render_ms": {"type": "number", "minimum": 1, "maximum": 600000,
                      "description": "budget: slowest warm proxy render in ms (cold and warm are reported). Advisory: "
                                     "the result is always a warning to review, so set it in a budget rule of its "
                                     "own."},
    "proxy": {"type": "integer", "minimum": 64, "maximum": 4096, "default": 1024,
              "description": "budget: longest side in pixels of the max_render_ms proxy render."},
    "asset": {"type": "string", "description": "pixels: embedded baseline image asset (written by suite-capture)."},
}
SUITE = {
    "type": "object",
    "description": "Check suite: rules measured against the rendered document; checks never change it.",
    "properties": {
        "version": {"type": "integer", "enum": [1], "default": 1, "description": "Suite format version."},
        "description": {"type": "string", "description": "What the suite protects."},
        "extends": {"type": "string", "description": "A library suite (built-in, plugin or resource-save'd) this "
                                                     "one runs by reference: the library's current rules, with "
                                                     "this suite's rules overriding those with the same id (same "
                                                     "kind; e.g. severity or tolerance) and adding the rest. rules "
                                                     "may then be empty."},
        "rules": {
            "type": "array", "minItems": 0, "maxItems": 256,
            "description": "One entry per requirement, e.g. {id: 'logo-inside', kind: 'assert', expression: "
                           "'layer.logo.bounds within canvas'}.",
            "items": {"type": "object", "properties": RULE_PROPERTIES, "required": ["id", "kind"]},
        },
        "sampling": {
            "type": "object", "description": "Which animation times to check (default still).",
            "properties": {
                "mode": {"type": "string", "enum": ["still", "sampled", "all", "times"], "default": "still",
                         "description": "still: the current frame; sampled: evenly spaced; all: every frame; times: listed."},
                "count": {"type": "integer", "minimum": 2, "maximum": 3600, "default": 8,
                          "description": "sampled: evenly spaced samples (plus every keyframe time)."},
                "times": {"type": "array", "items": {"type": ["number", "string"]}, "minItems": 1,
                          "maxItems": 3600, "description": "times: ms, '500ms', '1.5s' or marker names."},
                "artboards": {**COVERAGE_AXIS, "description": "Also run over these artboards ('all' or names); "
                                                              "each result names its variant."},
                "pages": {**COVERAGE_AXIS, "description": "Also run over these pages ('all': every page shown on "
                                                          "export, or names/numbers)."},
                "comps": {**COVERAGE_AXIS, "description": "Also run with each of these layer comps ('all' or names)."},
                "include_hidden": {"type": "boolean", "default": False,
                                   "description": "pages 'all' also covers pages hidden from export."},
            },
        },
    },
    "required": ["rules"],
    # Only a suite that extends a library suite may hold no rules of its own.
    "if": {"not": {"required": ["extends"]}}, "then": {"properties": {"rules": {"minItems": 1}}},
    "examples": [{"version": 1, "rules": [
        {"id": "logo-inside", "kind": "assert", "expression": "layer.logo.bounds within canvas"},
        {"id": "title-fits", "kind": "text-fit", "target": "title", "minimum": 24},
        {"id": "title-over-body", "kind": "hierarchy", "targets": ["title", "body"], "ratio": 1.5},
        {"id": "cta-margin", "kind": "relation", "target": "cta", "to": "canvas", "position": "inside",
         "minimum": 48},
        {"id": "quiet-corner", "kind": "ink", "region": [0, 0, 300, 200], "maximum": 0.02},
        {"id": "headline-short", "kind": "text", "target": "title", "max_characters": 40},
        {"id": "no-free", "kind": "text", "forbid": "(?i)\\bfree\\b"},
    ]}],
}

# Fields that mean the same thing in every action. ``describe`` shows an action's override first.
COMMON = {
    "dry_run": {"type": "boolean", "description": "Validate and report without writing."},
    "replace": {"type": "boolean", "default": False, "description": "Overwrite an existing output or package."},
    "workers": {"type": "integer", "minimum": 1, "maximum": 4, "default": 1, "description": "Parallel workers."},
    "output": PATH,
    "directory": {**PATH, "description": "Workspace-relative folder."},
    "spec": {"type": "object", "description": "Specification object; see the action's docs."},
    "job": {"type": "object", "description": "Job description; see submit."},
    "operations": {"type": "array", "items": {"type": "object"}, "minItems": 1, "maxItems": 1000,
                   "description": "Operation objects, as for vixl_apply."},
    "id": {"type": "string", "description": "Job or library item ID returned by an earlier call."},
    "name": {"type": "string", "description": "Resource name: 1–100 letters, numbers, _ or -."},
    "suites": {"type": "array", "items": STR, "description": "Names of attached suites to enforce; omitted "
                                                              "means none."},
    "variables": {"type": "object", "additionalProperties": SCALAR,
                  "description": "Variable overrides {name: string|number|boolean}."},
    "target": {"type": "string", "description": "Layer ID or unique name."},
    "kind": {"type": "string", "enum": ["palettes", "templates", "guidance", "containers", "shapes", "suites",
                                        "workflows", "mockups", "objects", "assets", "pipelines"],
             "description": "Resource category (assets: images {data_base64, media_type, credit, license})."},
    "start": {"type": "boolean", "default": False, "description": "Start the queue's background worker after submitting (nothing new starts while one is "
              "running)."},
}

# Lyric-video request fields (docs/guides/motion/lyric-video.md); identical for plan, build and export.
LYRIC = {
    "audio": {**PATH, "description": "The song (any ffmpeg-readable audio)."},
    "lyrics": {**PATH, "description": "Timed LRC file."},
    "template": {**PATH, "description": "A .vixl template with bg-*, lyric-line and optional lyric-next layers."},
    "build": {**PATH, "description": "Where lyric-video-build writes the keyframed .vixl document."},
    "output": {**PATH, "description": "lyric-video-export: the .mp4 or .webm to write."},
    "fps": {"type": "number", "minimum": 1, "maximum": 60, "default": 24, "description": "Frames per second."},
    "quality": {"type": "string", "enum": ["draft", "final"], "default": "final",
                "description": "draft renders at most 640 px wide."},
    "offset": {"type": "number", "default": 0, "description": "ms added to the LRC offset; positive shows "
                                                              "lyrics earlier."},
    "lead": {"type": "number", "minimum": 0, "maximum": 10000, "default": 150,
             "description": "ms a line shows before its timestamp."},
    "gap": {"type": "number", "minimum": 0, "maximum": 10000, "default": 0,
            "description": "ms a line hides before the next one shows."},
    "max_hold": {"type": "number", "minimum": 100, "default": 8000, "description": "Longest a line stays up, ms."},
    "animation": {"type": "object", "description": "Line entrance/exit.", "properties": {
        "in": {"type": "string", "default": "fade-in", "description": "fade-in, slide-in-left|right|up|down, "
                                                                      "pop-in, zoom-in, typewriter or none."},
        "out": {"type": "string", "default": "fade-out", "description": "fade-out, slide-out-*, pop-out, "
                                                                         "zoom-out or none."},
        "duration": {"type": "number", "minimum": 0, "maximum": 5000, "default": 300, "description": "ms."},
        "distance": {"type": "number", "minimum": 0, "description": "Slide distance in pixels."}}},
    "next_line": {"type": "boolean", "default": True, "description": "Fill lyric-next with the upcoming line."},
    "camera": {"type": "object", "description": "Slow camera move: {from, to}, each [center-x, center-y, zoom] "
                                               "(0–1, 0–1, 1–16).",
               "properties": {"from": {"type": "array", "items": {"type": "number"}, "minItems": 3, "maxItems": 3,
                                       "description": "Start pose [center-x, center-y, zoom]."},
                              "to": {"type": "array", "items": {"type": "number"}, "minItems": 3, "maxItems": 3,
                                     "description": "End pose [center-x, center-y, zoom]."}}},
    "start": {"type": "number", "minimum": 0, "default": 0, "description": "Video position to start at, ms (the song "
                                                                           "position when lead_in is 0)."},
    "end": {"type": "number", "minimum": 1, "description": "Video position to stop at, ms (default the end)."},
    "lead_in": {"type": "number", "minimum": 0, "maximum": 60000, "default": 0,
                "description": "ms of silence before the song, for a title card (intro); every lyric time moves later."},
    "tail": {"type": "number", "minimum": 0, "maximum": 60000, "default": 0,
             "description": "ms of silence after the song, for an end card (outro)."},
    "end_at_audio": {"type": "boolean", "default": False,
                     "description": "Hide the last line when the song ends instead of holding it into the tail."},
    "segments": {"type": "integer", "minimum": 1000, "maximum": 600000,
                 "description": "Export only: render in parts of this many ms, kept beside the output, so re-running "
                                "the same request resumes; the parts are joined and the audio added at the end."},
    "check": {"type": "boolean", "default": True, "description": "Run the design checks on the build."},
    "replace": {"type": "boolean", "default": False, "description": "Overwrite an existing build or output."},
    "width": {"type": "integer", "minimum": 16, "maximum": 4096, "description": "Video width (default template)."},
    "height": {"type": "integer", "minimum": 16, "maximum": 4096, "description": "Video height (default template)."},
    "sample_rate": {"type": "integer", "minimum": 8000, "maximum": 96000,
                    "description": "Audio rate in Hz (default the song's own, up to 48000)."},
    "section_styles": {"type": "object", "description": "Restyle the lyric layers per section: {section or 'default': "
                                                       "{size, color, x, y}}, e.g. {chorus: {size: 72, color: '#ffd166'}}. "
                                                       "Fonts change with lyric-<section> template layers instead.",
                       "additionalProperties": {"type": "object", "description": "Styles for one section.", "properties": {
                           "size": {"type": "integer", "minimum": 1, "maximum": 4096, "description": "Text size, px."},
                           "color": {"type": "string", "description": "Text color."},
                           "x": {"type": "number", "description": "Left edge, px."},
                           "y": {"type": "number", "description": "Top edge, px."}}}},
}

PRODUCTION_SPEC = {
    "type": "object", "description": "Variant plan; see docs/guides/automation/production.md.",
    "properties": {
        "version": {"type": "integer", "enum": [1], "description": "Spec format version."},
        "rows": {"type": "array", "items": {"type": "object"}, "maxItems": 10000,
                 "description": "Input rows {variable: value}; one set of outputs per row."},
        "matrix": {"type": "object", "description": "{variable: [choices]}; every combination is produced "
                                                    "(up to 10 axes, 100 choices each)."},
        "artboards": {"type": "array", "items": STR, "maxItems": 100, "description": "Artboard names to render."},
        "kind": {"type": "string", "enum": ["image", "timeline"], "default": "image",
                 "description": "Stills or animation per variant."},
        "format": {"type": "string", "enum": ["png", "jpg", "webp", "svg", "gif", "mp4", "webm", "zip"],
                   "description": "image: png/jpg/webp/svg; timeline: gif/webp/mp4/webm/zip."},
        "quality": {"type": "string", "enum": ["draft", "final"], "default": "final",
                    "description": "draft renders a 640 px proxy; explicit final also selects the final check profile unless profile overrides it."},
        "suites": {"type": "array", "items": STR, "description": "Suites to check (default all attached, or the "
                                                                 "profile's suites when profile is set)."},
        "profile": {"type": "string", "description": "Check profile (draft, review, final or a workspace profile) "
                                                     "each variant must pass; it picks the design checks, suites and "
                                                     "fail_on."},
        "actions": {"type": "array", "items": STR, "description": "Saved actions to run before checks."},
        "repair_actions": {"type": "array", "items": STR, "maxItems": 3,
                           "description": "Saved actions tried in order when checks fail; 'auto' runs the built-in "
                                          "repair map (fit-text, contrast ink, safe-area nudge) instead."},
        "workers": {"type": "integer", "minimum": 1, "maximum": 4, "default": 1, "description": "Parallel renders."},
        "motion": {"type": "string", "description": "Saved motion to apply."},
        "fps": {"type": "number", "minimum": 1, "maximum": 60, "description": "Timeline fps override."},
        "export_check": {"type": ["boolean", "string", "object"],
                         "description": "Read each written output back and check it: true (the default delivery "
                                        "checks), a delivery spec preset (instagram-feed, web-banner ...) or inline "
                                        "spec fields. A failing output is held for review and not published; the "
                                        "result is the output's export_check."},
    },
}
FILM_SPEC = {
    "type": "object", "description": "Shot sequence; see docs/guides/automation/production.md.",
    "properties": {
        "version": {"type": "integer", "enum": [1], "description": "Spec format version."},
        "width": {"type": "integer", "minimum": 1, "description": "Frame width in pixels."},
        "height": {"type": "integer", "minimum": 1, "description": "Frame height in pixels."},
        "fps": {"type": "number", "minimum": 1, "maximum": 60, "default": 30, "description": "Frames per second."},
        "quality": {"type": "string", "enum": ["draft", "final"], "default": "final",
                    "description": "draft renders half-size proxies."},
        "shots": {"type": "array", "minItems": 1, "maxItems": 100, "description": "Shots in order.", "items": {
            "type": "object", "required": ["source", "duration"], "properties": {
                "source": {**PATH, "description": "A .vixl document (or media) in the workspace."},
                "duration": {"type": "number", "minimum": 10, "description": "Shot length, ms."},
                "trim": {"type": "number", "minimum": 0, "description": "Start offset into the source, ms."},
                "transition": {"type": "number", "minimum": 0, "maximum": 2000, "description": "Crossfade, ms."},
                "camera": {"type": "object", "description": "{from, to} poses [center-x, center-y, zoom]."},
                "variables": {"type": "object", "description": "Variable overrides for the shot."},
                "artboard": {"type": "string", "description": "Artboard to render."}}}},
        "captions": {"type": "array", "maxItems": 1000, "description": "Overlay text with start/end ms.",
                     "items": {"type": "object", "required": ["text", "start", "end"]}},
        "audio": {"type": "array", "maxItems": 8, "description": "Audio tracks {source, start, trim, volume}.",
                  "items": {"type": "object", "required": ["source"]}},
        "sample_rate": {"type": "integer", "minimum": 8000, "maximum": 96000,
                        "description": "Audio rate in Hz; default the highest source rate up to 48000 (48000 for "
                                       "synthesized sound). WebM (Opus) uses the nearest Opus rate at or above it."},
    },
    "required": ["width", "height", "shots"],
}
NOTIFY = {"type": "object", "description": "Completion webhook: POST the completion event (no document content) to url "
          "when the work ends; the host must be in the allow list of .vixl/notify.json.",
          "properties": {"url": {"type": "string", "description": "The receiver: an https URL (http only to localhost)."},
                         "secret_env": {"type": "string", "description": "Environment variable holding the signing "
                                        "secret (X-Vixl-Signature: sha256=HMAC of the body)."}}}
JOB = {
    "type": "object", "required": ["kind", "output"],
    "description": "Background job: kind plus the fields it needs (production/film: spec; lyric-video/form-fill: "
                   "request; video/generate: provider and request).",
    "properties": {
        "kind": {"type": "string", "enum": ["production", "film", "generate", "video", "lyric-video", "form-fill",
                                            "pipeline"],
                 "description": "Which kind of work to queue (pipeline: request {pipeline, documents?, group?}, output "
                                ".vixl-runs/<run id>)."},
        "output": {**PATH, "description": "Where the result is written (must be new, except production folders)."},
        "source": {**PATH, "description": "Source .vixl document; production, generate and form-fill need it."},
        "spec": {"type": "object", "description": "production or film specification (see plan / film-plan)."},
        "request": {"type": "object", "description": "lyric-video, form-fill, video or generate request fields."},
        "provider": {"type": "string", "description": "video/generate: explicit configured provider."},
        "notify": NOTIFY,
    },
}
RECIPE = {
    "type": "object", "description": "Document recipe: typed inputs plus optional actions and examples.",
    "properties": {
        "version": {"type": "integer", "enum": [1], "description": "Recipe format version."},
        "description": {"type": "string", "description": "What the recipe makes."},
        "inputs": {"type": "object", "description": "{input name: {type, default, required, enum, minimum, "
                                                    "maximum, maxLength}}; type is string, number, integer, "
                                                    "boolean, color or asset.",
                   "additionalProperties": {"type": "object", "properties": {
                       "type": {"type": "string", "enum": ["string", "number", "integer", "boolean", "asset", "color"],
                                "default": "string", "description": "Kind of value."},
                       "default": {**SCALAR, "description": "Value used when none is given."},
                       "required": {"type": "boolean", "default": True, "description": "Fail when no value or default."},
                       "enum": {"type": "array", "description": "Allowed values."},
                       "minimum": {"type": "number", "description": "Lowest number."},
                       "maximum": {"type": "number", "description": "Highest number."},
                       "maxLength": {"type": "integer", "minimum": 1, "description": "Longest string."}}}},
        "actions": {"type": "array", "items": STR, "maxItems": 100, "description": "Saved actions run on instantiate."},
        "examples": {"type": "array", "items": {"type": "object"}, "maxItems": 100,
                     "description": "Sample input values, each checked against every attached suite."},
    },
}
MANIFEST = {
    "type": "object", "required": ["api_version", "name", "version", "resources"],
    "description": "Plugin pack: resources namespaced by the pack name (docs/guides/automation/studio.md).",
    "properties": {
        "api_version": {"type": "integer", "enum": [1], "description": "Plugin API version (1)."},
        "name": {"type": "string", "description": "Pack name; resource names must start with '<name>-'."},
        "version": {"type": "string", "pattern": r"^\d+\.\d+\.\d+$", "description": "major.minor.patch."},
        "description": {"type": "string", "description": "What the pack provides."},
        "dependencies": {"type": "object", "additionalProperties": {"type": "string"},
                         "description": "{pack name: exact version}."},
        "resources": {"type": "object", "minProperties": 1, "description": "{category: {name: value}}.",
                      "additionalProperties": {"type": "object"}},
    },
}

# Per-action overrides and fields only one action (or family) uses.
DOCUMENTS = {"type": "array", "items": STR, "description": "Globs or paths of .vixl documents (workspace-relative)."}
FACTS = {"type": "object", "description": "Copy facts to compare across documents: {name: {pattern (regex) | values "
         "(accepted spellings) | format (date such as 'MMM D') | value (the declared value), layers?, ignore_case?}}. "
         "Read from the variable of that name, else text layers named after it (or in layers), else the pattern over "
         "all text. Also read from brand.json facts and the group's facts.",
         "additionalProperties": {"type": "object", "description": "One fact."}}
SELECTION = {
    "accept": {"type": "array", "items": PATH, "description": "Publish only these members."},
    "reject": {"type": "array", "items": PATH, "description": "Leave these members untouched."},
    "decisions": {"type": ["string", "object"], "description": "A review page's downloaded decisions JSON (or its "
                  "path): only approved members are published."},
    "review": {**PATH, "description": "Dry run: write a before/after review, an .html proof page with approve/reject "
               "(its decisions file feeds decisions) or a .png contact sheet."},
    "overwrite": {"type": "boolean", "default": False, "description": "Replace an existing review file."},
}

ACTION_FIELDS = {
    "check": {
        "suite": {"anyOf": [STR, SUITE], "description": "Name of an attached or inherited suite, or an inline "
                                                         "suite object. Omitted: every attached and inherited suite."},
        "suites": {**COMMON["suites"], "description": "Without suite: run only these attached or inherited suites."},
        "mode": {"type": "string", "enum": ["still", "sampled", "all", "times"],
                 "description": "Override the suite's coverage: still frame, sampled times, every frame or times."},
        "variables": {**COMMON["variables"], "description": "Variable overrides applied before checking."},
        "artboard": {"type": "string", "description": "Check this artboard's variant of the document."},
        "page": {"type": ["string", "integer"], "description": "Check this page (name, id or number)."},
        "comp": {"type": "string", "description": "Check with this layer comp applied."},
        "artboards": {**COVERAGE_AXIS, "description": "'all' or artboard names: run over each (with pages and "
                                                      "comps, every combination); results name their variant."},
        "pages": {**COVERAGE_AXIS, "description": "'all' (pages hidden from export skipped) or page names/numbers."},
        "comps": {**COVERAGE_AXIS, "description": "'all' or layer comp names."},
        "include_hidden": {"type": "boolean", "default": False,
                           "description": "pages 'all' also covers pages hidden from export."},
        "locales": {"type": ["string", "array"], "items": {"type": "string"},
                    "description": "'all' or locale codes (de,ja): check each locale's values on a candidate copy and "
                                   "return the locale x finding matrix (localization plugin; see locale-check)."},
    },
    "act": {
        "operations": {**COMMON["operations"], "description": "Operations applied to a candidate; committed only "
                                                              "if every suite passes."},
        "suites": {**COMMON["suites"], "description": "Attached suites that must pass for the change to commit."},
        "dry_run": {"type": "boolean", "description": "Apply and check without committing."},
        "repair": REPAIR,
    },
    "capture": {
        "recipe": RECIPE,
        "bindings": {"type": "object", "description": "{input name: {target: layer, field: text|color|fill|start|end}}.",
                     "additionalProperties": {"type": "object", "required": ["target", "field"], "properties": {
                         "target": {"type": "string", "description": "Layer ID or name."},
                         "field": {"type": "string", "enum": ["text", "color", "fill", "start", "end"],
                                   "description": "The layer field the input fills."}}}},
        "output": {**PATH, "description": "New .vixl file for the recipe document."},
    },
    "plan": {"spec": PRODUCTION_SPEC},
    "run": {"spec": PRODUCTION_SPEC, "output": {**PATH, "description": "Folder for the outputs and production.json."}},
    "preview": {
        "output": {**PATH, "description": "A .png to write."},
        "quality": {"type": "string", "enum": ["draft", "final"], "default": "draft",
                    "description": "draft is a 640 px proxy; final is full size."},
        "time": {"type": ["number", "string"], "description": "Timeline frame: ms, '1.5s' or a marker name."},
    },
    "library-save": {
        "directory": {**PATH, "description": "Component library folder."},
        "name": {"type": "string", "maxLength": 80, "description": "Component name."},
        "description": {"type": "string", "maxLength": 10000, "description": "What the component is for."},
        "tags": {"type": "array", "items": STR, "description": "Search tags."},
    },
    "library-search": {"directory": {**PATH, "description": "Component library folder."},
                       "query": {"type": "string", "default": "", "description": "Words to match (empty lists all)."}},
    "library-open": {"directory": {**PATH, "description": "Component library folder."},
                     "id": {"type": "string", "description": "Component ID from library-search."},
                     "output": {**PATH, "description": "New .vixl file to write."}},
    "library-place": {"directory": {**PATH, "description": "Component library folder."},
                      "id": {"type": "string", "description": "Component ID from library-search."},
                      "name": {"type": "string", "description": "Name for the placed group layer."},
                      "as": {"enum": ["group", "image"], "description": "group (default): the component's layers as "
                             "an editable group with its fonts and images; image: one raster snapshot."}},
    "submit": {"job": JOB, "start": COMMON["start"], "workers": COMMON["workers"]},
    "status": {"id": {"type": "string", "description": "Job ID from submit."}},
    "cancel": {"id": {"type": "string", "description": "Job ID from submit."}},
    "resume": {"id": {"type": "string", "description": "Job ID from submit."}},
    "film-plan": {"spec": FILM_SPEC},
    "film-export": {"spec": FILM_SPEC, "output": {**PATH, "description": "The .mp4, .webm, .gif, .webp or .zip."}},
    "lyric-video-plan": LYRIC, "lyric-video-build": LYRIC, "lyric-video-export": LYRIC,
    "drawing-report": {"target": {"type": "string", "description": "Drawing layer ID or name."}},
    "drawing-compare": {"target": {"type": "string", "description": "Drawing layer ID or name."},
                        "output": {**PATH, "description": "A new .png comparison image."}},
    "proof": {
        "items": {"type": "array", "minItems": 1, "maxItems": 200,
                  "items": {"type": ["string", "object"], "properties": {
                      "path": {**PATH, "description": "A .vixl document or an export (PNG, JPEG, WEBP, TIFF, GIF, "
                               "SVG, PDF, ICO)."},
                      "label": {"type": "string", "description": "Card title (default the file name)."},
                      "before": {"type": "string", "description": "Before/after: another file, or a revision of a "
                                 ".vixl item (previous, head~1, a checkpoint)."},
                      "note": {"type": "string", "description": "Text shown on the card."}}},
                  "description": "What to review: paths, or {path, label?, before?, note?}."},
        "output": {**PATH, "description": "The .html page to write (self-contained, works offline)."},
        "title": {"type": "string", "default": "Proof", "description": "Page heading."},
        "check": {"type": "boolean", "default": True, "description": "Run vixl_check on .vixl items and show the "
                  "findings."},
        "overlay": {"type": "boolean", "default": False, "description": "Outline each fix finding on a .vixl item's "
                    "thumbnail, labelled with its rule and layer ID (needs check)."},
        "decisions": {"type": "boolean", "default": False, "description": "Add approve/reject and a note per item, "
                      "and a button that downloads them as <page>-decisions.json."},
        "max_size": {"type": "integer", "minimum": 128, "maximum": 2400, "default": 1200,
                     "description": "Longest side of each embedded image, px (shown small, enlarged on click)."},
        "overwrite": {"type": "boolean", "default": False, "description": "Replace an existing page."},
    },
    "resource-list": {},
    "resource-get": {"name": {"type": "string", "description": "Resource name from resource-list."}},
    "resource-save": {"name": {"type": "string", "description": "Name for the saved resource."},
                      "value": {"type": ["array", "object", "string"],
                                "description": "Palette: array of colors; template/suite/workflow/shape: object; "
                                               "guidance: text."}},
    "shape-save": {"target": {"type": "string", "description": "Shape or path layer to save."},
                   "name": {"type": "string", "description": "Name for the saved shape."}},
    "suite-use": {"name": {"type": "string", "description": "Saved suite to copy into the document."},
                  "as": {"type": "string", "description": "Name to attach it under (default the same name)."},
                  "reference": {"type": "boolean", "default": False,
                                "description": "Attach by reference ({extends: name}) instead of a copy, so every "
                                               "check runs the library's current rules."}},
    "suite-infer": {"name": {"type": "string", "default": "inferred",
                             "description": "Name for the proposed suite (and the library suite apply saves)."},
                    "apply": {"type": "boolean", "default": False,
                              "description": "Save the proposal as a library suite (never attached to the document)."},
                    "replace": {"type": "boolean", "default": False,
                                "description": "apply: overwrite a library suite of the same name."},
                    "group": {"type": "string", "description": "apply: make this project group inherit the suite."},
                    "from_group": {"type": "string",
                                   "description": "Infer from every member of this project group instead of the open "
                                                  "document, keeping only rules that hold for all of them."}},
    "effect-run": {"name": {"type": "string", "description": "Saved effect workflow."},
                   "variables": {**COMMON["variables"], "description": "Values for the workflow's variables."},
                   "dry_run": {"type": "boolean", "description": "Report the operations without applying."}},
    "palette-check": {
        "palette": {"type": "string", "description": "Palette name (default the applied palette)."},
        "colors": {"type": "array", "items": STR, "minItems": 2, "description": "Allowed colors, instead of a palette."},
        "tolerance": {"type": "number", "minimum": 0, "maximum": 255, "default": 8,
                      "description": "Allowed per-channel distance from a palette color."},
        "max_fraction": {"type": "number", "minimum": 0, "maximum": 1, "default": 0.01,
                         "description": "Share of pixels allowed outside the palette."},
        "alpha_min": {"type": "integer", "minimum": 1, "maximum": 255, "default": 1,
                      "description": "Lowest alpha that counts as drawn."},
        "region": REGION,
    },
    "branch-fork": {"branch": {"type": "string", "description": "New branch name."},
                    "output": {**PATH, "description": "The branch's .vixl copy (must be new)."},
                    "author": {"type": "string", "default": "agent", "description": "Recorded author."}},
    "branch-status": {"branch": {"type": "string", "description": "Branch name."}},
    "branch-merge": {"branch": {"type": "string", "description": "Branch to merge into the open document."},
                     "resolutions": {"type": "object", "additionalProperties": {"enum": ["ours", "theirs"]},
                                     "description": "{conflict path: ours|theirs}."},
                     "dry_run": {"type": "boolean", "default": True,
                                 "description": "Report conflicts without merging (default true)."},
                     "expected_head": {"type": "string", "description": "Refuse if the document's head moved."}},
    "group-define": {"name": {"type": "string", "description": "Group name."},
                     "documents": {"type": "array", "items": PATH, "minItems": 1, "maxItems": 100,
                                   "description": ".vixl files in the group."},
                     "shared": {"type": "object", "description": "Parameters applied to every document.",
                                "properties": {"variables": {"type": "object", "additionalProperties": SCALAR,
                                                            "description": "Variables {name: value} set in each document."},
                                               "swatches": {"type": "object", "additionalProperties": COLOR,
                                                            "description": "Swatches {name: color} set in each document."},
                                               "waivers": {"type": "array", "items": {"type": "object"}, "maxItems": 256,
                                                           "description": "Document waivers {check or rule, reason, "
                                                                          "expires} written into each document."}}},
                     "facts": FACTS,
                     "profiles": {"type": "object", "description": "Check profiles {name: {fail_on, checks, optional, "
                                                                   "suites}} for this group's documents; they override "
                                                                   "the workspace's and the built-in draft/review/final."},
                     "suites": {"type": "array", "items": STR, "maxItems": 32,
                                "description": "Library suites every member inherits by reference: check, run and "
                                               "group-apply run them; a member overrides a rule with a suite that "
                                               "extends the library suite."}},
    "group-show": {"name": {"type": "string", "description": "Group name."}},
    "group-apply": {"name": {"type": "string", "description": "Group name."},
                    "operations": {**COMMON["operations"], "description": "Bulk operations applied to each member."},
                    "suites": {**COMMON["suites"], "description": "Suites every published member must pass (default the "
                               "group's inherited library suites); a dry run reports each member's results (passed) "
                               "instead of refusing."},
                    "profile": {"type": "string", "description": "Check profile (draft, review, final or a group or "
                                                                "workspace profile) every published member must pass, "
                                                                "like suites."},
                    "dry_run": {"type": "boolean", "default": True,
                                "description": "Check without saving (default true)."},
                    "repair": {**REPAIR, "description": "Apply the built-in repair map to each member before its "
                                                        "suites run (bounds, contrast and safe-area fix findings, "
                                                        "text-fit and contrast rules); reported per document."},
                    **SELECTION},
    "group-check": {
        "name": {"type": "string", "description": "Project group to compare (or give documents)."},
        "documents": DOCUMENTS,
        "reference": {**PATH, "description": "Compare every member with this member instead of the majority."},
        "checks": {"type": "array", "items": {"enum": ["layout", "type", "color", "structure", "copy"]},
                   "description": "Which comparisons to run (default all): layout (placement of logo layers), type "
                                  "(fonts, headline-to-body and type-scale ratios), color (swatches, palette), "
                                  "structure (shared and required layers), copy (declared facts)."},
        "layers": {"type": "array", "items": STR, "default": ["*logo*"],
                   "description": "layout: names or globs of the layers whose placement must agree (layers with role "
                                  "logo always count)."},
        "facts": FACTS,
        "required": {"type": "array", "items": STR, "description": "structure: layer names every member must have "
                     "(added to brand.json required_elements)."},
        "tolerance": {"type": "object", "description": "{offset (fraction of the short side, default 0.03), size "
                      "(relative, default 0.2), ratio (relative, default 0.15)}.",
                      "properties": {"offset": {"type": "number", "minimum": 0, "description": "Placement offset."},
                                     "size": {"type": "number", "minimum": 0, "description": "Relative size."},
                                     "ratio": {"type": "number", "minimum": 0, "description": "Type ratios."}}},
    },
    "group-recover": {"name": {"type": "string", "description": "Group (or replace-across journal) whose "
                               "interrupted edit to roll back."}},
    "check-all": {
        "documents": {**DOCUMENTS, "description": "Globs or paths of documents to check (default **/*.vixl when no "
                      "group is given). A path or glob that names a PDF, SVG, PNG, JPEG, WebP, TIFF or PPTX "
                      "(\"exports/**/*.pdf\") checks those files against spec, with design checks."},
        "group": {"type": "string", "description": "Check this project group's members, with the group checks."},
        "checks": {"type": "array", "items": STR, "description": "vixl_check names (default the standard checks)."},
        "suite": {"type": ["object", "string"], "description": "A check suite (object, or a workspace .json file) run "
                  "on every document as well."},
        "suites": {"type": "boolean", "default": True, "description": "Run each document's attached suites."},
        "fail_on": {"type": "string", "enum": ["error", "warning", "fix", "review", "never"],
                    "description": "passed is false when a finding reaches this level: error, warning (or error), fix "
                                   "(any finding whose action is fix), review (fix or review findings) or never. "
                                   "Default: the profile's fail_on with profile, else error. A suite that does not "
                                   "pass counts at every level but never (under a profile, a suite needing review "
                                   "only at warning and review). Waived findings are informational."},
        "profile": {"type": "string", "description": "Check every document under this check profile (draft, review, "
                    "final, or one from .vixl-checks.json or the group's profiles): its checks and suites run and "
                    "its fail_on is the default level."},
        "waivers": {"type": "boolean", "default": True, "description": "Apply each document's layer, document and "
                    "workspace waivers (false reports every finding as if there were none)."},
        "spec": {"type": ["string", "object"], "description": "For files Vixl did not make among documents (PDF, SVG, "
                 "image, PowerPoint): the delivery spec and design profile to check them against, a preset name "
                 "(vixl check-file --list) or inline fields. Default: the default preset."},
        "design": {"type": "boolean", "default": True, "description": "Design-check those files as well: their PDF "
                   "or SVG content is read as elements and checked for contrast, text size, safe area and bleed."},
        "design_only": {"type": "boolean", "default": False, "description": "Check only the design of those files, "
                        "not the spec's delivery fields (a source SVG checked against a raster profile)."},
        "workers": {"type": "integer", "minimum": 1, "maximum": 8, "description": "Documents checked in parallel "
                    "(default up to 4)."},
        "changed_since": {"type": "string", "description": "Only documents changed (or untracked) since this git "
                          "revision."},
        "base": {"type": "string", "description": "Pixel-diff each document against its version at this git revision."},
        "work": {**PATH, "default": ".vixl-checks/work", "description": "With base: folder for base copies and "
                 "diff images."},
        "since_last": {"type": "boolean", "default": False, "description": "Compare with the previous run over the "
                       "same documents and settings: newly failing, newly passing, still failing, version change."},
        "history": {"type": "boolean", "default": True, "description": "Record this run under .vixl-checks/history."},
        "group_checks": {"type": "boolean", "description": "Run the group consistency checks (default: on for a "
                         "group)."},
        "reference": {**PATH, "description": "Group checks: the member to compare against."},
        "facts": FACTS,
        "notify": NOTIFY,
        "outputs": {"type": "object", "description": "Write the report: {json, markdown, junit, sarif, github, proof: "
                    "workspace path}; github is workflow annotation lines, proof an .html page.",
                    "properties": {key: {**PATH, "description": f"Where to write the {key} report."}
                                   for key in ("json", "markdown", "junit", "sarif", "github", "proof")}},
        "overwrite": {"type": "boolean", "default": False, "description": "Replace existing output files."},
    },
    "adapt-sizes": {
        "sizes": {"type": "array", "minItems": 1, "maxItems": 16, "items": {"type": ["string", "object"]},
                  "description": "Target sizes: a named size ('story', 'a4'), 'WIDTHxHEIGHT', or {size | width+height, "
                                 "orientation?, dpi?, bleed?, name?}."},
        "directory": {**PATH, "description": "Folder for the adapted copies (default: the workspace root)."},
        "name": {"type": "string", "default": "{name}-{size}",
                 "description": "File name template for each copy: {name} {size} {index}."},
        "options": {"type": "object", "description": "adapt-layout settings for every size: scale, anchors, where, "
                    "text, recompose, arrangements, safe, min_text, together."},
        "formats": {**STRINGS, "description": "Also export each copy, e.g. ['png']."},
        "overwrite": {"type": "boolean", "default": False, "description": "Replace existing copies and exports."},
        "report": {"type": "string", "enum": ["summary", "layers"], "default": "summary",
                   "description": "layers also lists where each layer went."},
        "suites": {"type": ["boolean", "string", "array"], "items": {"type": "string"}, "default": True,
                   "description": "Run the document's check suites on every copy and attach each copy's results and "
                   "outcome: true (default) runs every attached suite, a name or list runs those, false none."},
    },
    "replace-across": {
        "name": {"type": "string", "description": "Project group whose members to edit (or give documents)."},
        "documents": DOCUMENTS,
        "replace": {"type": "array", "minItems": 1, "maxItems": 50, "items": {"type": "object", "properties": {
            "text": {"type": "string", "description": "Text to find in text layers and string variables."},
            "color": {"type": "string", "description": "Color to find in literal layer colors and swatches."},
            "font": {"type": "string", "description": "Font (name or family) to replace on text layers."},
            "asset": {"type": "string", "description": "Image to replace: a workspace file (matched by checksum) or "
                      "the imported file name."},
            "with": {"type": "string", "description": "Replacement: text, a color or @swatch, a registered font, or "
                     "an image file."},
            "match": {"type": "string", "enum": ["substring", "word", "regex"], "default": "substring",
                      "description": "text: how to match."},
            "ignore_case": {"type": "boolean", "default": False, "description": "text: ignore case."},
            "variables": {"type": "boolean", "default": True, "description": "text: also edit string variables."},
            "tolerance": {"type": "number", "minimum": 0, "maximum": 255, "default": 0,
                          "description": "color: per-channel distance that still matches."},
            "swatches": {"type": "boolean", "default": True, "description": "color: also edit swatch values."},
            "fit": {"type": "string", "enum": ["keep-box", "stretch"], "default": "keep-box",
                    "description": "asset: keep-box fits the new image inside the old box; stretch fills it."}}},
            "description": "Rules applied in order; each has one of text, color, font or asset, and with."},
        "dry_run": {"type": "boolean", "default": True, "description": "List the matches without saving (default true)."},
        "suites": {"type": ["boolean", "array"], "items": STR, "description": "true runs each document's attached "
                   "suites, or name them; a document whose suites fail is left untouched (needs_review)."},
        **SELECTION,
        "journal": {"type": "string", "default": "replace-across", "description": "Name to recover a glob run "
                    "under with group-recover (a group run uses the group's name)."},
    },
    "repair-layout": {
        "checks": {"type": "array", "items": STR, "description": "Design checks to satisfy (default: vixl_check's "
                   "default set). With composition (in the default set) its review findings are repaired too, "
                   "after the failures; leftovers are listed under reviews_remaining."},
        "suites": {**COMMON["suites"], "description": "Attached suites that must not get worse; their text-fit, "
                   "contrast and spacing rules are repaired too."},
        "protected": {"type": "array", "items": STR, "description": "Layers (IDs or names) no candidate may change; "
                      "a protected group protects its contents."},
        "minimum_size": {"type": "number", "minimum": 1, "maximum": 1000,
                         "description": "No candidate may set text below this size (px)."},
        "max_candidates": {"type": "integer", "minimum": 1, "maximum": 200, "default": 24,
                           "description": "Candidates evaluated in all."},
        "max_iterations": {"type": "integer", "minimum": 1, "maximum": 20, "default": 4,
                           "description": "Failures tried, one after another."},
        "time_budget": {"type": "number", "exclusiveMinimum": 0, "maximum": 300, "default": 20,
                        "description": "Seconds before the search stops."},
        "dry_run": {"type": "boolean", "default": True, "description": "Plan without saving (default true)."},
    },
    "protected-edit": {
        "operations": {**COMMON["operations"], "description": "The edit, applied to a candidate first."},
        "protect": {"type": "array", "items": STR, "description": "Layers (IDs or names) whose structure and "
                    "covered pixels must not change; a group protects its contents."},
        "regions": {"type": "array", "items": REGION, "description": "Canvas regions whose pixels must not change."},
        "tolerance": {"type": "integer", "minimum": 0, "maximum": 255, "default": 0,
                      "description": "Largest RGBA channel change a protected pixel may have."},
        "structural": {"type": "boolean", "default": True, "description": "Check protected layers' fields."},
        "pixels": {"type": "boolean", "default": True, "description": "Check protected pixels in the render."},
        "dry_run": {"type": "boolean", "default": False, "description": "Verify without saving."},
    },
    "reproduce": {
        "reference": {**PATH, "description": "Approved reference image the fresh render must match."},
        "tolerance": {"type": "integer", "minimum": 0, "maximum": 254, "default": 0,
                      "description": "Channel change a pixel may have and still match the reference."},
        "max_fraction": {"type": "number", "minimum": 0, "maximum": 1, "default": 0,
                         "description": "Fraction of pixels allowed to differ from the reference."},
        "lock": {**PATH, "description": "Render lockfile (.json) to verify: reports located drift."},
        "write_lock": {**PATH, "description": "Write a render lockfile (.json) for the document as it renders now."},
        "overwrite": {"type": "boolean", "default": False, "description": "Replace an existing write_lock file."},
    },
    "plugin-install": {"manifest": MANIFEST, "replace": {"type": "boolean", "default": False,
                                                          "description": "Upgrade an installed pack."}},
    "plugin-remove": {"name": {"type": "string", "description": "Plugin pack to remove."}},
    "work": {"workers": {**COMMON["workers"], "description": "Workers to run in the foreground."}},
    "start": {"workers": {**COMMON["workers"], "description": "Worker threads of the one background worker process."}},
}


def properties(action, fields):
    """``{field: schema}`` for ``fields`` of ``action``: the action's own entry, else the shared one.
    A field with no entry is left out so a test can find it."""
    from .emoji_workflows import ACTIONS as EMOJI_ACTIONS, fields as emoji_fields
    own = emoji_fields(action) if action in EMOJI_ACTIONS else ACTION_FIELDS.get(action, {})
    return {field: deepcopy(own.get(field) or COMMON[field]) for field in sorted(fields)
            if field in own or field in COMMON}


# One line per action: what it does and what it returns.
SUMMARIES = {
    "guide-check": "Check explicit lighting, anatomy, perspective and illustration measurements against advisory rules.",
    "perspective-guides": "Plan vanishing-point guides and scale-by-depth object sizes.",
    "figure-plan": "Plan an editable blocking figure from head units with a named part map (object-plan with kind "
                   "person and template figure-plan).",
    "object-plan": "Scaffold an object of a kind as named placeholder parts, placed and proportioned from its build "
                   "block and grouped, declared and named; returns the batch and per-part next steps, or applies it "
                   "as one undo step.",
    "pattern-list": "List built-in and document-defined repeatable textures and patterns.",
    "pattern-check": "Measure edge discontinuity in a pattern tile before repeating it.",
    "check": "Run an attached, inherited or inline check suite (or every one) against the document, optionally over "
             "every artboard, page and comp; returns passed/failed/needs_review per rule (not_applicable for a rule "
             "about a layer on another page, or one limited to other pages).",
    "act": "Apply operations to a candidate, run suites, and commit only when every suite passes.",
    "capture": "Turn the open document into a portable recipe document with typed inputs; writes a new .vixl.",
    "plan": "Expand a production spec into its full variant list without rendering.",
    "run": "Render every variant of a production spec into a folder, checking suites and resuming if rerun. Each "
           "result's checks is {suites, design, placeholders}; withheld and message explain outputs held for review.",
    "preview": "Write a draft (640 px) or final PNG of the document, optionally at a timeline time.",
    "library-save": "Save the open document as a reusable component in a library folder.",
    "library-search": "List library components matching a query.",
    "library-open": "Write a library component out as a new editable .vixl document.",
    "library-place": "Place a library component into the open document as a group layer.",
    "submit": "Queue a durable background job (production, film, video, generate, lyric-video, form-fill). A queue "
              "takes 64 unfinished jobs and 4096 MB (limit_exceeded past that); finished jobs are deleted after 7 days.",
    "status": "Report a background job's state and progress.",
    "cancel": "Cooperatively cancel a background job.",
    "resume": "Resume an interrupted or failed background job.",
    "work": "Run queued jobs in the foreground until the queue is empty.",
    "start": "Start the queue's background worker (one process per queue; already_running when one is alive).",
    "film-preview": "Preview a film frame, shot or interval with camera and transitions applied.",
    "video-sample": "Sample labelled video frames as a contact sheet or individual images.",
    "audio-analyze": "Measure loudness, peaks, clipping, silence and onset timing; optionally write a spectrogram.",
    "film-plan": "Validate a film spec and report its frames, duration and shots without rendering.",
    "film-export": "Render a shot sequence with captions and audio to a video or animation file.",
    "organic-catalog": "List organic generators, rules and presets with their parameters.",
    "lyric-video-plan": "Validate a lyric-video request and report timed lines, sections and warnings; writes nothing.",
    "lyric-video-build": "Write the keyframed lyric-video document from a song, LRC file and template.",
    "lyric-video-export": "Build the lyric-video document and render it to MP4 or WebM with the song.",
    "form-fill": "Fill the open form with one set of values or a CSV of rows into PDFs or images.",
    "links": "List the open document's linked documents with their revision, whether each is stale or missing, and its size.",
    "merge-impose": "Merge a template and CSV rows onto print sheets (grid, gutters, bleed, crop marks) as a vector PDF or sheet document.",
    "proof": "Write one self-contained offline HTML proof page: thumbnails, format/size/colour metadata, check "
             "findings, optional before/after and approve/reject decisions downloaded as JSON.",
    "logo-package": "Build a logo delivery folder: full-colour, mono and on-light/dark variants, optional mark/"
                    "horizontal/stacked lockups, strict SVG, RGB/CMYK PDF, PNG 1x-3x, icons and favicon, social "
                    "images, a usage sheet and an optional zip. No EPS.",
    "brand-board": "Draw the workspace brand.json (or a preset) as a brand guidelines document: cover, palette with "
                   "contrast pairs, the text-stage ladder, logos with clear space and do/don't rules; .pdf, .pptx, "
                   ".html or an editable .vixl.",
    "drawing-report": "Measure a hand-drawing layer: strokes, closures, straightness and cleanup suggestions.",
    "deck-from-markdown": "Build a checked slide deck from a Markdown file: a page per heading with a fitting layout, "
                          "rich text, tables, charts, images and speaker notes; re-running rebuilds only changed slides.",
    "drawing-compare": "Write a before/after comparison PNG of a drawing layer; the result reports fidelity (IoU, pixel mismatch).",
    "resource-list": "List built-in and user resources of one category.",
    "resource-get": "Read one named resource.",
    "resource-save": "Save a custom resource in the workspace library.",
    "shape-save": "Save a shape or path layer as a reusable shape resource.",
    "suite-use": "Copy a saved suite into the open document, or attach it by reference (one undo step).",
    "suite-infer": "Propose a tolerant starter suite from the approved open document (or a group's members), each rule "
                   "explained by what was measured; apply saves it as a library suite.",
    "effect-run": "Run a saved effect workflow on the open document.",
    "palette-check": "Measure how much of the rendered document stays inside a palette.",
    "branch-list": "List branches forked from documents in this workspace.",
    "branch-fork": "Fork the open document into a named branch copy with a merge base.",
    "branch-status": "Compare a branch with the open document: what changed and any conflicts.",
    "branch-merge": "Merge a branch into the open document (dry run by default).",
    "group-list": "List project groups.",
    "group-define": "Define a group of documents with shared variables, swatches and inherited library suites.",
    "group-show": "Show a project group's members and shared parameters.",
    "group-apply": "Apply shared parameters or operations to every group member with suite checks (dry run by default; "
                   "review writes a before/after page, accept/reject/decisions pick the members to publish).",
    "group-check": "Compare a group's members (or a glob) with each other: logo placement, type, swatches, shared "
                   "layers and declared copy facts; reports the members that differ from the majority or a reference.",
    "check-all": "Check many documents (globs, a group, or those changed since a git revision) in parallel into one "
                 "report: status per document, counts, top findings, group checks, history and since-last changes; "
                 "writes JSON, Markdown, JUnit, SARIF, GitHub annotations or a proof page.",
    "replace-across": "Find and replace text, colors, fonts and images across a group or glob: a dry run lists every "
                      "match, apply publishes through the group journal (group-recover undoes an interrupted run).",
    "group-recover": "Roll back an interrupted group edit from its journal.",
    "adapt-sizes": "Adapt the open document to several sizes (a campaign: square, story, banner, print): each size is a "
                   "saved copy re-composed by adapt-layout, checked by the document's suites and optionally exported; "
                   "the source is not changed.",
    "repair-layout": "Bounded layout repair: try several candidates per overflow, overlap, spacing, contrast or "
                     "safe-area failure, then per composition finding (drift, rhythm, crowding, dead band, clumped "
                     "tile), prefer the smallest residual dead band then least disruption without new findings; infeasible leaves "
                     "the document unchanged. Dry runs report outcome proposed/would_pass with review required.",
    "protected-edit": "Apply operations only if protected layers keep their structure and pixels and protected "
                      "regions keep their pixels; otherwise roll back and report located differences.",
    "reproduce": "Render and report renderable, environment-matched (lockfile) or reference-verified (reference "
                 "image or locked render hash), with located drift; can write a lockfile.",
    "plugin-list": "List installed plugin packs.",
    "plugin-install": "Install a pack of namespaced palettes, templates, suites and other resources.",
    "plugin-remove": "Remove an installed plugin pack and its resources.",
}


def summary(action):
    from .variations import SUMMARY as VARIATIONS_SUMMARY
    from .emoji_workflows import SUMMARIES as EMOJI_SUMMARIES
    from .plugins import workflow_actions, workflow_summary

    if action in workflow_actions() and workflow_summary(action):
        return workflow_summary(action)
    if action == "variations":
        return VARIATIONS_SUMMARY
    return EMOJI_SUMMARIES.get(action, SUMMARIES.get(action, ""))


# ----------------------------------------------------------------------------------- scoped responses (#615)

# The shared objects a workflow response publishes under ``definitions``; a response includes only the ones its
# selected actions reach (``scoped``).
DEFINITIONS = {"suite": SUITE, "job": JOB, "recipe": RECIPE, "production_spec": PRODUCTION_SPEC,
               "film_spec": FILM_SPEC, "manifest": MANIFEST}


def _children(node):
    """The schema nodes directly inside ``node``."""
    if not isinstance(node, dict):
        return []
    found = []
    for key in ("properties", "$defs", "definitions"):
        if isinstance(node.get(key), dict):
            found += list(node[key].values())
    for key in ("items", "additionalProperties", "not"):
        if isinstance(node.get(key), dict):
            found.append(node[key])
    for key in ("anyOf", "oneOf", "allOf", "prefixItems"):
        if isinstance(node.get(key), list):
            found += [item for item in node[key] if isinstance(item, dict)]
    return found


def _fold(node, definitions):
    """``node`` with every embedded definition (a node equal to one, or a ``$ref`` to one) folded into a
    ``$ref``; returns the folded node and the names it reaches directly."""
    if not isinstance(node, dict):
        return node, set()
    ref = node.get("$ref", "")
    for name, schema in definitions.items():
        if ref.rsplit("/", 1)[-1] == name or node == schema:
            folded = {"$ref": f"#/definitions/{name}"}
            if "description" in node and node != schema:  # a ref node's own description is kept
                folded["description"] = node["description"]
            return folded, {name}
    reached = set()
    folded = {}
    for key, value in node.items():
        if key in ("properties", "$defs", "definitions") and isinstance(value, dict):
            folded[key] = {}
            for child_name, child in value.items():
                folded[key][child_name], names = _fold(child, definitions)
                reached |= names
        elif key in ("items", "additionalProperties", "not") and isinstance(value, dict):
            folded[key], names = _fold(value, definitions)
            reached |= names
        elif key in ("anyOf", "oneOf", "allOf", "prefixItems") and isinstance(value, list):
            folded[key] = []
            for item in value:
                item, names = _fold(item, definitions)
                folded[key].append(item)
                reached |= names
        else:
            folded[key] = value
    return folded, reached


def reachable_definitions(schemas, definitions=None):
    """The names of the ``definitions`` reachable from ``schemas`` (a list of schema nodes), transitively through
    the definitions themselves."""
    definitions = DEFINITIONS if definitions is None else definitions
    pending, reached = list(schemas), set()
    while pending:
        _, names = _fold(pending.pop(), definitions)
        for name in names - reached:
            reached.add(name)
            pending.append(definitions[name])
    return reached


def scoped(actions, definitions=None):
    """``actions`` (``{name: entry}`` as ``workflows.describe`` builds them) with each embedded shared object
    folded into a ``$ref``, plus only the ``definitions`` those actions reach (each folded the same way, so a
    definition inside another is a ``$ref`` too)."""
    definitions = DEFINITIONS if definitions is None else definitions
    folded_actions, reached = {}, set()
    for name, entry in actions.items():
        folded = dict(entry)
        if isinstance(entry.get("properties"), dict):
            folded["properties"], names = _fold({"properties": entry["properties"]}, definitions)
            folded["properties"] = folded["properties"]["properties"]
            reached |= names
        folded_actions[name] = folded
    pending = list(reached)
    while pending:
        name = pending.pop()
        _, names = _fold(definitions[name], {k: v for k, v in definitions.items() if k != name})
        for extra in names - reached:
            reached.add(extra)
            pending.append(extra)
    folded_definitions = {}
    for name in sorted(reached):
        folded_definitions[name], _ = _fold(definitions[name], {k: v for k, v in definitions.items() if k != name})
    return {"actions": folded_actions, "definitions": folded_definitions}

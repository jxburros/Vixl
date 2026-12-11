"""What to make, and with which tools: a map from a brief to operations, layouts, looks and styles.

Layouts are text compositions, so "make ten cool things" drifts toward ten posters. This module is
the other half: for each kind of brief (icon, character, scene, pattern, mandala, logo, diagram,
social card, slides …) it names the approach, the operations that build it, the layouts, looks and
styles that suit it, the checks to run, and a small working example. ``guide`` answers a kind name, a
guidance name (``guidance.py``: natural-motion, imperfection …) or a free-text brief; with no argument it
returns the start-here recipe, every kind and every guidance name.
"""

import re

from .errors import VixlError
from .house_style import finishing_pass

def _finishing_step():
    """The finishing pass, sized to the purpose's tier (house-style ``finishing_pass``): the full pass for print
    and brand work, just the checks for social and quick web."""
    from .house_style import finishing_passes

    tiers = finishing_passes()
    return (
        "Finishing pass after tests pass (vixl_reference('finishing')), sized to the purpose: for print and brand work "
        f"({', '.join(tiers['full'])}; finishing_pass 'full' in vixl_reference(kind)) vixl_check and the suites clean (fix "
        "the 'fix' findings, glance at 'review'), then vixl_check(checks=[\"composition\"]) for dead bands, margin drift, "
        "uneven rhythm and crowding (vixl_apply(workflow='repair-layout') repairs most), a short critique against the "
        "craft checklist, one fix batch with check=true and preview=true (it returns real-size crops of the two weakest "
        "regions), a real-size look at two regions (those crops, or vixl_render(region=[x, y, w, h], max_width=w, "
        f"max_height=h)), then vixl_export. For social and quick web ({', '.join(tiers['check'])}; finishing_pass "
        "'check') the pass is only the first step: vixl_check and the suites clean, a glance at the preview, then "
        "vixl_export."
    )


START_HERE = [
    "New piece with a text frame: one call. vixl_apply(create={path: 'piece.vixl', purpose: 'social' (or size: a name "
    "from vixl_reference('sizes')), layout: {name: 'hero-statement', title: …, subtitle: …, cta: …}, look: {look: "
    "'grain'}, suites: 'composition'}, preview=true) creates the document, installs the rolled font pairing, lays out "
    "the copy (layout-apply, every slot filled), applies the look, runs check and the suite and returns a preview, all "
    "or nothing. vixl_reference('layouts') lists the layouts and their slots; vixl_reference(brief) names the kind's "
    "layouts, looks and starter suite.",
    "Sparse briefs use fresh seeds and curated safe choices. Keep the returned seed to reproduce a direction, "
    "pass explicit palette/font/style choices to lock them, or set .vixl/variety.json to {variety: fixed, seed: 0}.",
    "Step by step only for edits (vixl_document(action='inspect'), then vixl_apply batches) and for art without a text "
    "frame (icons, characters, scenes, patterns): vixl_reference(brief) for the kind, vixl_document(action='create', "
    "size=… or purpose=…), then build from shape, pen, pathfinder, organic and radial-repeat.",
    "Type: vixl_reference('fonts') then font-pair, or name a font installed on this machine "
    "(vixl_reference('fonts', view='installed')); the bundled font is a proofing fallback.",
    "Finish: apply a look (glow, soft-shadow, hard-shadow, gradient, grain, paper …) so flat shapes read as finished; "
    "tag a style (vixl_reference('styles')) when the brief names a look. A look is part of building, not the finishing pass below.",
    "Tests: write the brief's requirements as a check suite (suites in create, or suite-set; the kind's 'tests' lists a "
    "starter suite and rules to adapt; vixl_reference('testing') explains why and how) and run it with every batch: "
    "vixl_apply(check=true, suites=true) reports findings and failing rules; fix them as you go.",
    _finishing_step(),
]
# guide(kind) points here instead of repeating the recipe (about 1.9 KB) with every kind.
START_HERE_POINTER = "vixl_reference() (no topic) gives the start-here steps: one vixl_apply(create=…) call for a new piece"
# Other names an agent may ask vixl_reference for the finishing pass by.
GUIDANCE_ALIASES = {"craft": "finishing", "craft-checklist": "finishing", "critique": "finishing",
                    "finishing-pass": "finishing", "polish": "finishing"}
# Art without a text frame: a rolled direction (palette, layout-apply steps) would steer these toward a poster.
NO_DIRECTION = {"character", "scene", "pattern", "mandala", "animation", "pixel-art", "hand-drawing"}

KINDS = {
    "document": {
        "title": "Report or multi-page document",
        "keywords": ["document", "report", "multi-page", "qa", "findings", "executive summary"],
        "summary": "A paged report with flowing prose, findings, charts and a consistent master.",
        "approach": ["Create an A4 or letter document and add pages with page.",
                     "Use a master for repeated headers and page numbers; text-flow for long prose and rich-text for short sections.",
                     "Add chart groups for evidence, then run flow and print checks before exporting PDF."],
        "operations": ["page", "master", "text-flow", "rich-text", "chart"],
        "layouts": ["editorial-grid"], "looks": [], "styles": ["editorial"], "sizes": ["a4", "letter"],
        "guidance": ["typography", "print", "finishing"], "example": [{"type": "page", "action": "add", "name": "Findings"}],
    },
    "comic": {
        "title": "Comic page or sequential panels",
        "keywords": ["comic", "manga", "panels", "storytelling", "speech bubble"],
        "summary": "A panel grid with editable captions and speech bubbles; each panel can hold an image or scene.",
        "approach": ["Create the page size and a comic-layout panel grid.",
                     "Place scene art in panels, then add speech-bubble and caption elements in reading order."],
        "operations": ["comic-layout", "speech-bubble", "caption", "page", "image-slot"],
        "layouts": [], "looks": ["outline", "subtle-grain"], "styles": ["line-art"], "sizes": ["a4", "instagram-portrait"],
        "example": [{"type": "comic-layout", "panels": [{"caption": "An idea begins."}, {"caption": "Then it grows."}], "columns": 2}],
    },
    "poster": {
        "title": "Poster, flyer or cover",
        "keywords": ["poster", "flyer", "cover", "event", "announcement", "headline", "typographic", "print"],
        "summary": "A message-first composition: one focal headline, supporting copy and a clear action.",
        "approach": ["Create the document from a print or poster size.", "layout-apply a text layout, fill every slot, then refine.",
                     "Pair fonts, set a palette, and roll a few seeds to compare previews."],
        "operations": ["layout-apply", "palette-apply", "text", "look", "layer-style"],
        "layouts": ["hero-statement", "typographic-poster", "event-poster", "big-number", "diagonal-band"],
        "looks": ["grain", "paper", "hard-shadow"], "styles": ["swiss", "brutalist", "editorial", "risograph"],
        "sizes": ["poster-18x24", "a3", "instagram-portrait"],
        "guidance": ["typography", "layout", "finishing"],
        "example": [{"type": "layout-apply", "name": "hero-statement", "title": "Make it simple", "subtitle": "One idea, said well.",
                     "label": "Open call", "cta": "Join in", "palette": "midnight", "seed": 7}],
    },
    "social-card": {
        "title": "Social post, story or thumbnail",
        "keywords": ["social", "instagram", "post", "story", "thumbnail", "youtube", "tiktok", "reel", "carousel", "card"],
        "summary": "A small, fast-read graphic: legible at thumbnail size, with safe zones for platform UI.",
        "approach": ["Start from the platform size.", "Use a layout built for the format (story-vertical, thumbnail-bold, quote-card).",
                     "Check thumbnail legibility and safe areas."],
        "operations": ["layout-apply", "text-layout", "look", "page"],
        "layouts": ["story-vertical", "thumbnail-bold", "quote-card", "big-number", "product-card"],
        "looks": ["soft-shadow", "outline", "glow"], "styles": ["neo-brutalist", "minimalist", "y2k"],
        "sizes": ["instagram-post", "story", "youtube-thumbnail", "linkedin-post"],
        "guidance": ["finishing"],
        "example": [{"type": "layout-apply", "name": "quote-card", "title": "Design is how it works.", "subtitle": "Someone Wise",
                     "palette": "sunset", "seed": 3}],
    },
    "banner-ad": {
        "title": "Banner, ad or header",
        "keywords": ["banner", "ad", "advert", "header", "hero", "leaderboard", "cta", "web"],
        "summary": "A wide strip with a headline on one side and a call to action on the other.",
        "approach": ["Pick the exact ad or header size.", "layout-apply banner or z-pattern with a call to action.",
                     "Keep copy short and contrast high."],
        "operations": ["layout-apply", "gradient", "shape", "look"],
        "layouts": ["banner", "z-pattern", "split-screen"], "looks": ["gradient", "soft-shadow"],
        "styles": ["corporate-flat", "material"], "sizes": ["leaderboard", "web-banner", "linkedin-banner", "email-header"],
        "guidance": ["finishing"],
        "example": [{"type": "layout-apply", "name": "banner", "title": "Your offer in one line", "subtitle": "A short detail",
                     "cta": "Get started", "palette": "ocean", "seed": 2}],
    },
    "meme": {
        "title": "Meme or reaction image",
        "keywords": ["meme", "memes", "reaction", "caption", "top text", "bottom text", "four panel", "gif"],
        "summary": "A picture with a few huge stroked words, or labelled panels; text fits its box and reads on any image.",
        "approach": ["Create a social size (instagram-post, story).",
                     "layout-apply a meme layout with image or images set to assets you may use, and short captions.",
                     "Install an OFL Impact-style face (Anton) for the captions; check, preview small, export."],
        "operations": ["layout-apply", "fit-text", "text-set", "animate-preset", "motion"],
        "layouts": ["meme-top-bottom", "meme-caption-above", "meme-comparison", "meme-labelled", "meme-reaction",
                    "meme-four-panel"],
        "looks": ["outline"], "styles": [], "sizes": ["instagram-post", "story", "x-post"],
        "guidance": ["meme"],
        "example": [{"type": "layout-apply", "name": "meme-top-bottom", "title": "When the build passes",
                     "caption": "On the first try", "seed": 1}],
    },
    "logo": {
        "title": "Logo, wordmark or monogram",
        "keywords": ["logo", "wordmark", "monogram", "brand", "identity", "emblem", "badge", "mark", "lockup"],
        "summary": "A simple, scalable mark with clear space; judged small and in one color.",
        "approach": ["Start from a logo size.", "layout-apply a logo layout for the lockup, or draw a mark with shape/pathfinder and set a wordmark.",
                     "Test at small sizes and in one color; export SVG."],
        "operations": ["layout-apply", "shape", "pathfinder", "text", "pen", "layer-style", "radial-repeat"],
        "layouts": ["logo-horizontal", "logo-stacked", "monogram", "emblem", "minimal-mark"],
        "looks": ["outline", "gradient"], "styles": ["minimalist", "line-art", "bauhaus", "art-deco"],
        "sizes": ["logo", "logo-horizontal", "logo-stacked", "logo-badge"],
        "guidance": ["logo"],
        "example": [{"type": "layout-apply", "name": "monogram", "title": "Northwind Studio", "palette": "midnight", "seed": 4}],
    },
    "app-icon": {
        "title": "App icon or favicon",
        "keywords": ["icon", "app icon", "favicon", "glyph", "ios", "android", "pictogram", "symbol"],
        "summary": "One recognizable glyph on a rounded tile, designed for 16-1024 px.",
        "approach": ["Create the icon size.", "layout-apply app-icon for a keyline-correct tile, or build the glyph from shapes and pathfinder.",
                     "Preview small, then vixl_export(kind='icons') for the full set."],
        "operations": ["layout-apply", "shape", "pathfinder", "gradient", "layer-style", "look", "pixel-art"],
        "layouts": ["app-icon", "monogram", "minimal-mark"], "looks": ["gradient", "soft-shadow", "glow"],
        "styles": ["minimalist", "material", "glassmorphism", "pixel-art"], "sizes": ["app-icon", "favicon", "ios-app-icon"],
        "guidance": ["icon"],
        "example": [{"type": "layout-apply", "name": "app-icon", "title": "Notes", "palette": "ocean", "seed": 5}],
    },
    "character": {
        "title": "Character or mascot",
        "keywords": ["character", "mascot", "creature", "animal", "robot", "monster", "face", "cartoon", "avatar", "sticker", "teddy"],
        "summary": "A figure built from named, grouped parts with pivots at its joints, so it reads as one silhouette and can move.",
        "approach": ["Square or sticker canvas; decide the silhouette and the one gesture it makes.",
                     "character makes a standard rig (torso, head, eyes, mouth, segmented limbs with pivots) to restyle; or draw "
                     "parts with shape, organic and pen, merging outlines with pathfinder.",
                     "Group parts into joints (the head with its features, an arm with its hand) and set a pivot at each joint.",
                     "Give it character: irregular strength subtle on the body parts (not the eyes), texture with drawn-texture "
                     "or cut-paper, then a look.",
                     "character-save keeps a reusable rig; to animate it, vixl_reference('animation')."],
        "operations": ["character", "character-rig", "character-pose", "character-save", "character-load", "shape", "organic",
                       "pen", "pathfinder", "group", "pivot", "irregular", "drawn-texture", "cut-paper", "look", "layer-style"],
        "layouts": ["emblem", "centered-axis"], "looks": ["outline", "soft-shadow", "hard-shadow"],
        "styles": ["kawaii", "neo-brutalist", "hand-drawn", "line-art"], "sizes": ["sticker", "profile-picture", "discord-emoji"],
        "guidance": ["multi-part-objects", "character-rigging", "anatomy-proportions", "imperfection"],
        "example": [
            {"type": "shape", "shape": "ellipse", "name": "body", "x": 290, "y": 270, "width": 220, "height": 240, "fill": "#c8925a"},
            {"type": "shape", "shape": "ellipse", "name": "ear-left", "x": 300, "y": 90, "width": 64, "height": 64, "fill": "#b07a48"},
            {"type": "shape", "shape": "ellipse", "name": "ear-right", "x": 436, "y": 90, "width": 64, "height": 64, "fill": "#b07a48"},
            {"type": "shape", "shape": "ellipse", "name": "head", "x": 300, "y": 100, "width": 200, "height": 190, "fill": "#c8925a"},
            {"type": "shape", "shape": "ellipse", "name": "muzzle", "x": 370, "y": 205, "width": 60, "height": 44, "fill": "#f1d2a8"},
            {"type": "shape", "shape": "ellipse", "name": "eye-left", "x": 355, "y": 165, "width": 24, "height": 30, "fill": "#2b1d14"},
            {"type": "shape", "shape": "ellipse", "name": "eye-right", "x": 421, "y": 165, "width": 24, "height": 30, "fill": "#2b1d14"},
            {"type": "shape", "shape": "rounded-rectangle", "name": "arm", "x": 480, "y": 290, "width": 54, "height": 140,
             "fill": "#b07a48"},
            {"type": "pivot", "target": "arm", "value": "top"},
            {"type": "group", "name": "head-group", "targets": ["ear-left", "ear-right", "head", "muzzle", "eye-left", "eye-right"]},
            {"type": "group", "name": "mascot", "targets": ["arm", "body", "head-group"]},
            {"type": "irregular", "targets": ["body", "head", "ear-left", "ear-right", "arm"], "seed": 7, "strength": "subtle"},
            {"type": "look", "target": "mascot", "look": "soft-shadow"},
        ],
    },
    "scene": {
        "title": "Scene or illustration",
        "keywords": ["scene", "illustration", "landscape", "sunset", "mountains", "forest", "sky", "city", "poster art", "background", "nature",
                     "seascape", "skyline", "lighthouse", "coast", "headland", "harbor", "harbour", "beach", "ocean",
                     "dusk", "dawn", "night sky"],
        "summary": "Depth from layered flat shapes: sky gradient, sun, hills and foreground, with organic forms for plants.",
        "approach": ["Fill the canvas with a sky gradient.", "Stack hills and buildings back to front, darker toward the foreground.",
                     "Add a sun or moon with a glow; plant organic trees, flowers or ferns.",
                     "Water is filled layered bands (organic preset water), not stroked wave lines; draw the specific motif "
                     "the brief names (the result's motifs lists them) and finish the atmosphere with single operations: "
                     "haze behind lights (form fog for mist between hills), star-field (clear of the copy), string-lights along a sag, bokeh, and reflection "
                     "below the waterline.",
                     "For an illustrated rather than computed feel, irregular (subtle) the drawn shapes and tear any paper; keep "
                     "the sky and frame clean.", "Finish with grain; check the preview."],
        "operations": ["gradient", "shape", "pen", "organic", "organic-shape", "irregular", "tear", "look", "layer-style", "paint",
                       "radial-repeat", "haze", "star-field", "string-lights", "bokeh", "reflection"],
        "layouts": ["photo-caption", "rule-of-thirds"], "looks": ["glow", "grain", "paper", "watercolor", "gradient"],
        "styles": ["retro-futurism", "mid-century-modern", "hand-drawn", "risograph"], "sizes": ["instagram-post", "web-hero", "poster-18x24"],
        "guidance": ["natural-color-light", "illustration-perspective", "imperfection", "motifs", "finishing"],
        "example": [
            {"type": "gradient", "name": "sky", "direction": "vertical", "start": "#1e3a8a", "end": "#fdba74"},
            {"type": "shape", "shape": "ellipse", "name": "sun", "x": 520, "y": 220, "width": 160, "height": 160, "fill": "#fde68a"},
            {"type": "look", "target": "sun", "look": "glow", "color": "#fde68a"},
            {"type": "shape", "shape": "ellipse", "name": "hill", "x": -200, "y": 460, "width": 1000, "height": 500, "fill": "#14532d"},
            {"type": "layer-intent", "target": "hill", "allow_crop": True},
            {"type": "organic", "preset": "pine", "name": "tree", "x": 120, "y": 300, "width": 140, "height": 260},
        ],
    },
    "pattern": {
        "title": "Pattern, texture or background",
        "keywords": ["pattern", "texture", "tile", "wallpaper", "seamless", "repeat", "grid", "dots", "stripes", "background", "gradient",
                     "scatter", "confetti", "terrazzo"],
        "summary": "Motifs scattered irregularly (an even grid reads as a table, not a pattern), or a textured field.",
        "approach": ["Draw one or two motifs (shape, pen, or organic leaf, petal, blob) off to the side.",
                     "Seamless tile: pattern-scatter {source: [motifs], width, height, count or spacing, seed, "
                     "rotation_jitter, scale_jitter, background, pattern: NAME} scatters them with wrap-around "
                     "Poisson-disc spacing; motifs crossing an edge get wrapped copies on the opposite edge, so the "
                     "tile has no seam. The result reports a seam score; pattern-fill a layer with the saved pattern "
                     "(tile_variation varies each repeat). After editing a motif, pattern-scatter {target: TILE} rebuilds it.",
                     "Scatter over a shape instead: scatter {target: SHAPE, source: [motifs], count, seed, merge: true} "
                     "(merge draws a thousand marks as one path per tone); exclude keeps areas clear. To vary a set of "
                     "drawn copies by hand, use irregular with only [placement, color].",
                     "Use repeat or arrange-grid only when the brief asks for a grid (stripes, checks, polka dots).",
                     "Or fill with gradient layers and apply grain, paper or halftone looks."],
        "operations": ["pattern-scatter", "scatter", "organic", "shape", "irregular", "group", "pattern-define",
                       "pattern-fill", "repeat", "arrange-grid", "gradient", "look"],
        "layouts": [], "looks": ["grain", "paper", "halftone", "duotone"], "styles": ["memphis", "risograph", "minimalist"],
        "sizes": ["web-hero", "photo-square", "phone-wallpaper"],
        "guidance": ["imperfection", "drawn-textures", "scatter"],
        "example": [
            {"type": "shape", "shape": "ellipse", "name": "dot", "x": 0, "y": 0, "width": 26, "height": 26, "fill": "#f97316"},
            {"type": "organic", "preset": "leaf", "name": "leaf", "x": 0, "y": 0, "width": 34, "height": 56, "fill": "#3f7d4e"},
            {"type": "pattern-scatter", "source": ["dot", "leaf"], "width": 200, "height": 200, "count": 14, "seed": 11,
             "rotation_jitter": 180, "scale_jitter": 0.3, "background": "#fff7ed", "pattern": "leaves", "name": "tile"},
            {"type": "hide", "target": "tile"},
            {"type": "solid", "name": "ground", "color": "#fff7ed"},
            {"type": "pattern-fill", "target": "ground", "pattern": "leaves", "tile_variation": 0.3, "name": "wallpaper"},
        ],
    },
    "mandala": {
        "title": "Mandala, rosette or sunburst",
        "keywords": ["mandala", "rosette", "sunburst", "symmetry", "radial", "kaleidoscope", "flower", "snowflake", "ornament", "circular"],
        "summary": "One petal or ray repeated around a center, with optional mirroring for kaleidoscope symmetry.",
        "approach": ["Draw one petal (ellipse, leaf or star) off-center.", "radial-repeat it N times around the canvas center; mirror for dihedral symmetry.",
                     "Repeat the idea at smaller radius with a different shape, then add a center disc."],
        "operations": ["shape", "organic-shape", "radial-repeat", "group", "look", "pathfinder"],
        "layouts": ["emblem", "centered-axis"], "looks": ["glow", "gradient", "outline"],
        "styles": ["art-deco", "art-nouveau", "line-art", "vaporwave"], "sizes": ["photo-square", "instagram-post"],
        "example": [
            {"type": "shape", "shape": "ellipse", "name": "petal", "x": 380, "y": 120, "width": 40, "height": 150, "fill": "#7c3aed"},
            {"type": "radial-repeat", "target": "petal", "count": 12, "cx": "50%", "cy": "50%", "name": "outer-ring"},
            {"type": "look", "target": "outer-ring", "look": "glow", "color": "#c4b5fd"},
        ],
    },
    "diagram": {
        "title": "Diagram, infographic or data card",
        "keywords": ["diagram", "infographic", "chart", "data", "statistic", "flow", "process", "timeline", "graph", "stats", "dashboard", "number"],
        "summary": "Information first: shapes, connectors and labels on a grid, with a single highlight color.",
        "approach": ["Use big-number or bento-grid for headline figures.", "Build custom diagrams from shapes on a guide or grid (guide kind circle + place for radial layouts).",
                     "Align and distribute; keep text above 12 px; check alignment."],
        "operations": ["layout-apply", "shape", "text", "guide", "grid", "place", "distribute", "align", "arrange-grid"],
        "layouts": ["big-number", "bento-grid", "f-pattern", "slide-content"], "looks": ["soft-shadow"],
        "styles": ["data-viz", "corporate-flat", "swiss"], "sizes": ["instagram-post", "slide", "a4"],
        "guidance": ["finishing"],
        "example": [{"type": "layout-apply", "name": "big-number", "label": "Customer satisfaction", "title": "94%",
                     "subtitle": "would recommend us.", "body": "Survey of 2,000 customers.", "palette": "accessible-blue", "seed": 1}],
    },
    "slides": {
        "title": "Slide deck or carousel",
        "keywords": ["slide", "slides", "deck", "presentation", "keynote", "pitch", "carousel", "powerpoint", "pages"],
        "summary": "Pages of one document sharing a master: title, content and closing slides.",
        "approach": ["Start from slide size and add pages.", "layout-apply slide-title then slide-content per page.",
                     "Use a master for repeated footers; check with the deck checks; export PDF or PPTX."],
        "operations": ["page", "master", "layout-apply", "rich-text", "text-layout"],
        "layouts": ["slide-title", "slide-content", "f-pattern", "split-screen"], "looks": [],
        "styles": ["corporate-flat", "editorial", "minimalist"], "sizes": ["slide", "slide-4x3", "instagram-portrait"],
        "guidance": ["finishing"],
        "example": [{"type": "layout-apply", "name": "slide-title", "title": "Quarterly review", "subtitle": "Q3 results",
                     "caption": "Company · 2026", "palette": "midnight", "seed": 2}],
    },
    "stationery": {
        "title": "Business card, letterhead or stationery",
        "keywords": ["business card", "letterhead", "stationery", "envelope", "invoice", "menu", "price list", "certificate", "invitation"],
        "summary": "Print documents with trim, bleed and safe areas, and small, precise type.",
        "approach": ["Use a print size (bleed and safe guides come with it).", "layout-apply business-card, letterhead, framed or price-list.",
                     "Run print checks and export CMYK PDF."],
        "operations": ["layout-apply", "canvas", "text", "shape"],
        "layouts": ["business-card", "letterhead", "framed", "price-list", "centered-axis"], "looks": ["paper"],
        "styles": ["vintage-letterpress", "minimalist", "art-deco"], "sizes": ["business-card", "letterhead", "certificate", "menu"],
        "guidance": ["print", "typography", "finishing"],
        "example": [{"type": "layout-apply", "name": "business-card", "title": "Alex Morgan", "subtitle": "Creative Director",
                     "body": "alex@example.com | +1 555 0100", "palette": "slate", "seed": 6}],
    },
    "form": {
        "title": "Form or fillable document",
        "keywords": ["form", "fillable", "registration", "application", "survey", "checkbox", "field", "pdf form"],
        "summary": "Field layers with keys and labels that export as fillable PDF fields and fill in batches.",
        "approach": ["Lay out labels with text; add field layers with keys.", "Run the form checks; export fillable PDF; fill rows from CSV."],
        "operations": ["field", "field-set", "form", "text", "shape", "align", "distribute"],
        "layouts": ["letterhead"], "looks": [], "styles": ["corporate-flat"], "sizes": ["letter", "a4"],
        "example": [{"type": "text", "text": "Full name", "name": "name-label", "size": 24, "color": "#111111", "x": 80, "y": 80},
                    {"type": "field", "kind": "text", "key": "full_name", "label": "Full name", "x": 80, "y": 120, "width": 400, "height": 44}],
    },
    "animation": {
        "title": "Animation, GIF or video",
        "keywords": ["animation", "animate", "animated", "gif", "motion", "video", "loop", "looping", "lyric", "kinetic", "sprite",
                     "timeline", "bounce", "pulse", "stagger", "typing", "idle", "wave", "e-card"],
        "summary": "Motion recipes, character cycles and keyframes on a finished still, checked frame by frame, exported as GIF, MP4 or WebM.",
        "approach": ["Build the still first and keep the whole message readable at frame 0; keep moving layers off the text.",
                     "Decide the one gesture and design the loop first: every track returns to its frame-0 value, so the duration "
                     "is a whole number of periods.",
                     "Group parts into joints and set a pivot at each joint before rotating anything.",
                     "Loops and staggered motion are one motion operation (hover, breathing, blink, wiggle, orbit, bounce) with "
                     "period, several targets and stagger; character-cycle for walk/idle/react on a rig; keyframes for custom "
                     "moves; animate-preset for entrances.",
                     "Check: vixl_check(checks=[motion, character]), vixl_render(action='timeline') at the first, middle and last frames "
                     "(the last should flow into the first), vixl_render(action='timeline-inspect') for the tracks; then vixl_export(kind='timeline')."],
        "operations": ["timeline-set", "motion", "character-cycle", "pivot", "group", "keyframes", "keyframe", "animate-preset",
                       "animate", "marker", "character", "character-rig"],
        "layouts": [], "looks": ["glow"], "styles": ["pixel-art", "retro-futurism"], "sizes": ["video-1080p", "video-square", "story"],
        "guidance": ["looping-motion", "natural-motion", "character-rigging", "motion"],
        "example": [
            {"type": "timeline-set", "duration": 2000, "fps": 24, "loop": 0},
            {"type": "shape", "shape": "ellipse", "name": "body", "x": 320, "y": 230, "width": 160, "height": 180, "fill": "#c8925a"},
            {"type": "shape", "shape": "rounded-rectangle", "name": "arm", "x": 460, "y": 250, "width": 40, "height": 110,
             "fill": "#b07a48"},
            {"type": "pivot", "target": "arm", "value": "top"},
            {"type": "motion", "recipe": "wiggle", "targets": ["arm"], "amount": 25, "frequency": 1, "duration": 2000},
            {"type": "motion", "recipe": "breathing", "targets": ["body"], "amount": 3, "period": 1000, "duration": 2000},
            {"type": "shape", "shape": "ellipse", "name": "dot-1", "x": 340, "y": 450, "width": 24, "height": 24, "fill": "#111827"},
            {"type": "shape", "shape": "ellipse", "name": "dot-2", "x": 388, "y": 450, "width": 24, "height": 24, "fill": "#111827"},
            {"type": "shape", "shape": "ellipse", "name": "dot-3", "x": 436, "y": 450, "width": 24, "height": 24, "fill": "#111827"},
            # Typing dots: phase (in cycles) offsets each dot inside the loop; stagger instead delays each start.
            *({"type": "motion", "recipe": "hover", "targets": [f"dot-{n}"], "amount": 8, "period": 1000, "duration": 2000,
               "phase": -0.15 * (n - 1)} for n in (1, 2, 3)),
        ],
    },
    "pixel-art": {
        "title": "Pixel art or sprite",
        "keywords": ["pixel", "sprite", "8-bit", "16-bit", "retro game", "tile", "bitmap"],
        "summary": "A small grid of hand-placed colors with a fixed palette, scaled by whole numbers.",
        "approach": ["Use a sprite size or small canvas.", "pixel-art from character rows and a palette; pixel-draw to edit.",
                     "frame-save per animation frame; export with sampling nearest."],
        "operations": ["pixel-art", "pixel-draw", "pixel-palette", "frame-save", "animation-set"],
        "layouts": [], "looks": [], "styles": ["pixel-art"], "sizes": ["sprite-32", "sprite-64", "icon-64"],
        "guidance": ["pixel-art"],
        "example": [{"type": "pixel-art", "name": "heart", "x": 260, "y": 160, "palette": {".": "transparent", "#": "#e11d48"},
                     "rows": [".##.##.", "#######", "#######", ".#####.", "..###..", "...#..."]},
                    {"type": "resize", "target": "heart", "width": 280}],
    },
    "hand-drawing": {
        "title": "Hand drawing or sketch cleanup",
        "keywords": ["sketch", "hand drawn", "drawing", "scan", "trace", "vectorize", "ink", "doodle", "line drawing"],
        "summary": "Import a scan, clean and vectorize it, straighten, then fill and restyle: all editable.",
        "approach": ["drawing import, clean, vectorize.", "straighten or smooth strokes; fill regions with color points.",
                     "Drawn from scratch? pen or paint, then irregular (subtle) so vector lines waver like ink.", "Run check drawing."],
        "operations": ["drawing", "paint-layer", "paint", "pen", "organic", "irregular", "drawn-texture"],
        "layouts": [], "looks": ["sketch", "watercolor", "paper"], "styles": ["hand-drawn", "line-art"], "sizes": ["a4", "photo-square"],
        "guidance": ["drawn-textures", "brush", "imperfection"],
        "example": [{"type": "paint-layer", "name": "ink"},
                    {"type": "paint", "brush": "ink", "size": 8, "color": "#111111",
                     "points": [[200, 300], [260, 220], [340, 200], [420, 240], [440, 320], [380, 380], [300, 380]]}],
    },
    "photo-composition": {
        "title": "Photo with caption or overlay",
        "keywords": ["photo", "image", "picture", "caption", "overlay", "cover", "portrait", "product", "magazine"],
        "summary": "A photograph as the hero, with a scrim or panel keeping text legible.",
        "approach": ["import-image for the photo.", "layout-apply photo-caption, split-screen or product-card with image=<asset>.",
                     "Adjust with effects (duotone, contrast); check contrast over the image."],
        "operations": ["layout-apply", "replace-contents", "frame", "effect", "mask", "clip"],
        "layouts": ["photo-caption", "split-screen", "product-card", "rule-of-thirds", "editorial-grid"],
        "looks": ["duotone", "film", "grain"], "styles": ["editorial", "scandinavian"], "sizes": ["instagram-post", "photo-5x7", "blog-featured"],
        "example": [{"type": "layout-apply", "name": "photo-caption", "label": "Travel", "title": "A caption headline",
                     "subtitle": "Keep text on the scrim.", "palette": "forest", "seed": 2}],
    },
}

OPERATION_GROUPS = {
    "Create layers": ["add", "solid", "gradient", "text", "shape", "pen", "organic", "organic-shape", "paint-layer", "paint", "pixel-art",
                      "rich-text", "frame", "symbol", "symbol-instance", "field", "drawing", "adjustment"],
    "Arrange and transform": ["move", "resize", "scale", "rotate", "pivot", "flip", "crop", "align", "distribute", "constrain", "unconstrain",
                              "reorder", "raise", "lower", "top", "bottom", "group", "ungroup", "clip", "duplicate", "rename", "remove",
                              "hide", "show", "select-layer", "arrange-grid", "adapt-layout", "fit-text", "text-layout"],
    "Repeat and symmetry": ["repeat", "repeat-blend", "radial-repeat", "scatter", "pattern-scatter", "place", "snap", "guide", "grid", "pathfinder", "path-fit"],
    "Finish and style": ["look", "layer-style", "effect", "style-set", "style-define", "style-apply", "type-scale", "swatch", "palette-apply",
                         "palette-generate", "palette-define", "opacity", "blend", "mask", "lookup", "lut"],
    "Scene and atmosphere": ["haze", "star-field", "string-lights", "bokeh", "reflection", "particles", "lighting",
                             "layer-depth", "camera"],
    "Compose from layouts": ["layout-apply", "template-apply", "container-place", "container-swap", "container-reflow", "container-variant", "container-fill", "image-slot", "shape-place"],
    "Time and pages": ["timeline-set", "keyframe", "animate", "animate-preset", "marker", "page", "master", "frame-save", "frame-apply",
                       "animation-set"],
    "Document and checks": ["canvas", "variable", "artboard", "guidance", "font-register", "font-fallbacks", "layer-intent", "suite-set",
                            "suite-capture", "recipe-set", "action-define", "action-apply", "comp-save", "comp-apply"],
    "Make a font": ["font-design", "font-grid", "font-glyph", "font-build"],
}


# What an agent guesses wrong first (#798): the kind of a shape is a field, not an operation type.
SHAPES_FIRST = {
    "rule": "Every shape is {type: shape, shape: KIND}: the kind is a field, not an operation type. fill, stroke and "
            "stroke_width are fields of it too. With target the same operation edits an existing shape.",
    "examples": [
        {"type": "shape", "shape": "rectangle", "name": "ground", "x": 0, "y": 800, "width": 1080, "height": 280,
         "fill": "#7cb518"},
        {"type": "shape", "shape": "ellipse", "name": "wheel", "x": 240, "y": 620, "width": 200, "height": 200,
         "fill": "transparent", "stroke": "#1b1b1b", "stroke_width": 12},
        {"type": "shape", "shape": "line", "name": "spoke", "x": 340, "y": 620, "width": 1, "height": 200,
         "stroke": "#1b1b1b", "stroke_width": 4},
        {"type": "shape", "shape": "path", "name": "frame", "path": "M 340 720 L 520 560 L 700 720 Z",
         "fill": "transparent", "stroke": "#d62828", "stroke_width": 10},
        {"type": "pen", "name": "body", "points": [[430, 520], [520, 400], [640, 430], [610, 560]], "closed": True,
         "fill": "#f8f9fa"},
        {"type": "solid", "name": "sky", "color": "#bde0fe"},
    ],
    "path": "shape: path takes SVG path data in local pixels: point (px, py) draws at (x + px, y + py), and x and y "
            "default to 0, so data written in canvas coordinates needs no x, y, width or height (the box then "
            "reaches the path's farthest point).",
    "pen_or_path": "pen takes canvas points ([[x, y] …] smoothed, or Bezier nodes) and fits the box to them: use it "
                   "for outlines placed point by point (bodies, beaks, hills). Use shape: path when you already have "
                   "SVG path data.",
    "kinds": "vixl_reference('operations', name='shape.shape') lists every kind",
}


def operations_index():
    """Operations grouped by what they are for, each with its one-line summary; anything not grouped is listed under 'other'."""
    from .constants import EFFECTS
    from .schema import operation_schema
    from .operations import OPERATION_TYPES

    summaries = {v["properties"]["type"]["const"]: v.get("description", "")
                 for v in operation_schema()["properties"]["operations"]["items"]["oneOf"]}

    grouped = {name for names in OPERATION_GROUPS.values() for name in names}
    rest = sorted(set(OPERATION_TYPES) - grouped - set(EFFECTS))
    groups = {**OPERATION_GROUPS, **({"Other": rest} if rest else {})}
    return {title: {name: summaries.get(name, "") for name in names if name in OPERATION_TYPES}
            for title, names in groups.items()} | {"Effects (also {type: <name>})": sorted(EFFECTS)}


def _words(text):
    return {w for w in re.findall(r"[a-z0-9]+", text.lower()) if len(w) > 1}


def match(text):
    """Kinds ranked by how well ``text`` fits their keywords (best first), with scores."""
    wanted = _words(text)
    lowered = text.lower()
    scored = []
    for kind, entry in KINDS.items():
        score = 0
        for keyword in entry["keywords"]:
            # Whole words (plurals too): "ad" must not match "headland", nor "icon" "iconic"; "icons" still counts.
            if re.search(rf"(?<![a-z0-9]){re.escape(keyword)}(?:s|es)?(?![a-z0-9])", lowered):
                score += 3 if " " in keyword or keyword == kind else 2
            elif _words(keyword) & wanted:
                score += 1
        if kind.replace("-", " ") in lowered:
            score += 3
        if score:
            scored.append((score, kind))
    return [kind for score, kind in sorted(scored, key=lambda s: (-s[0], s[1]))]


# Per kind: the starter suite to attach (workflow suite-use) and requirement rules to adapt to the brief's
# layer names. vixl_reference('testing') is the full method.
TESTS = {
    "document": ("print-ready", [{"id": "body-readable", "kind": "contrast", "target": "body", "minimum": 4.5}]),
    "comic": ("composition", [{"id": "panels", "kind": "count", "target": "panel-*", "minimum": 2},
                              {"id": "bubbles-apart", "kind": "relation", "target": "bubble-1", "to": "bubble-2",
                               "position": "apart"}]),
    "poster": ("composition", [{"id": "headline-dominates", "kind": "hierarchy", "targets": ["title", "subtitle", "body"],
                                "ratio": 1.25},
                               {"id": "title-contrast", "kind": "contrast", "target": "title", "minimum": 4.5}]),
    "social-card": ("social-card", [{"id": "title-reads", "kind": "contrast", "target": "title", "minimum": 4.5},
                                    {"id": "logo-margin", "kind": "relation", "target": "logo", "to": "canvas",
                                     "position": "inside", "minimum": 32}]),
    "banner-ad": ("social-card", [{"id": "cta-apart", "kind": "relation", "target": "cta", "to": "headline",
                                   "position": "apart", "minimum": 12},
                                  {"id": "cta-contrast", "kind": "contrast", "target": "cta-label", "minimum": 4.5}]),
    "meme": ("social-card", [{"id": "caption-contrast", "kind": "contrast", "target": "top-caption", "minimum": 4.5}]),
    "logo": ("logo", [{"id": "wordmark-under-mark", "kind": "relation", "target": "wordmark", "to": "mark",
                       "position": "below", "align": ["center-x"]},
                      {"id": "brand-color", "kind": "color", "region": [0, 0, 64, 64], "expected": "@brand",
                       "tolerance": 16, "severity": "warning"}]),
    "app-icon": ("logo", [{"id": "centred", "kind": "balance", "tolerance": 0.05},
                          {"id": "no-text", "kind": "count", "target": "*", "layer_type": "text", "maximum": 0}]),
    "character": ("character", [{"id": "head-above-body", "kind": "relation", "target": "head", "to": "body",
                                 "position": "above", "maximum": 0},
                                {"id": "centred", "kind": "balance", "tolerance": 0.15, "severity": "warning"}]),
    "scene": ("composition", [{"id": "subject-on-thirds", "kind": "focal", "target": "subject", "grid": "thirds"},
                              {"id": "sky-quiet", "kind": "ink", "region": [0, 0, 400, 120], "maximum": 0.2,
                               "severity": "warning"}]),
    "pattern": ("palette", [{"id": "covered", "kind": "ink", "minimum": 0.3}]),
    "mandala": ("composition", [{"id": "centred", "kind": "balance", "tolerance": 0.02}]),
    "diagram": ("diagram", [{"id": "steps-even", "kind": "spacing", "targets": ["step-1", "step-2", "step-3"],
                             "axis": "horizontal"}]),
    "slides": ("slide-deck", [{"id": "title-over-body", "kind": "hierarchy", "targets": ["title", "body"],
                               "ratio": 1.5}]),
    "stationery": ("print-ready", [{"id": "name-over-details", "kind": "hierarchy", "targets": ["name", "details"],
                                    "ratio": 1.3},
                                   {"id": "logo-margin", "kind": "relation", "target": "logo", "to": "canvas",
                                    "position": "inside", "minimum": 24}]),
    "form": ("fillable-form", [{"id": "labels-aligned", "kind": "relation", "target": "label-name",
                                "to": "label-email", "align": ["left"]}]),
    "animation": ("motion-loop", [{"id": "title-stays-inside", "kind": "relation", "target": "title", "to": "canvas",
                                   "position": "inside", "minimum": 16}]),
    "pixel-art": ("palette", [{"id": "sprite-transparent", "kind": "alpha", "minimum": 0.1}]),
    "hand-drawing": ("composition", [{"id": "drawing-kept", "kind": "design", "options": {"checks": ["drawing"]}}]),
    "photo-composition": ("composition", [{"id": "caption-contrast", "kind": "contrast", "target": "caption",
                                           "minimum": 4.5},
                                          {"id": "caption-below", "kind": "relation", "target": "caption",
                                           "to": "photo", "position": "below", "align": ["left"]}]),
}


def tests(kind):
    """The test plan vixl_reference returns with a kind: why, the starter suite and rules to adapt (rename their
    targets to the document's layers before attaching them)."""
    starter, rules = TESTS[kind]
    return {"why": "Tests measure what a small preview hides and keep holding as edits pile up; write them from the "
                   "brief before building, run them with every batch and before every preview.",
            "starter_suite": starter,
            "attach": {"workflow": "suite-use", "request": {"name": starter}},
            "rules_to_adapt": rules,
            "add_with": {"type": "suite-set", "name": "brief", "suite": {"rules": rules}},
            "run": "vixl_apply(check=true, suites=true, preview=true) while building; vixl_apply(workflow='check', "
                   "request={suite: NAME}) before vixl_render",
            "read": "vixl_reference('testing')"}


def entry(kind):
    from .layouts import LAYOUTS

    item = KINDS[kind]
    result = {"kind": kind, **{k: v for k, v in item.items() if k != "keywords"},
              "layouts": [{"name": name, "description": LAYOUTS[name]["description"]} for name in item["layouts"]]}
    if kind in item.get("guidance", []):
        # Guidance named like the kind (logo, pixel-art) cannot be asked for by name here, so it comes inline.
        from .guidance import GUIDANCE

        result["principles"] = GUIDANCE[kind]
    if item.get("guidance"):
        result["read_guidance"] = "vixl_reference(NAME) returns each guidance text"
    result["tests"] = tests(kind)
    return result


def brief_moods(brief, implied=None):
    """What a free-text brief says about mood, for a roll: ``{moods, words, motif}``, or None when nothing matches.
    ``moods`` are the moods of the motif themes it names (``implied``, else ``guidance.motifs(brief)``) and every
    mood of the house style's keyword table whose name or keywords it contains; ``words`` the brief words that
    implied them; ``motif`` the best theme's first element (what to draw), a suggestion that adds no layers."""
    from .guidance import motifs, phrases
    from .house_style import mood_keywords

    implied = motifs(brief) if implied is None else implied
    moods = [mood for theme in implied for mood in theme.get("moods", [])]
    words = [word for theme in implied for word in theme["matched"]]
    for mood, keywords in mood_keywords().items():
        hits = phrases(brief, [mood, *keywords])
        if hits:
            moods.append(mood)
            words.extend(hits)
    if not moods:
        return None
    motif = None
    if implied:
        first = implied[0]["elements"][0]
        motif = {"theme": implied[0]["theme"], "element": first["element"], "draw": first["draw"],
                 **{key: first[key] for key in ("shapes", "organic_presets", "object", "operations") if key in first}}
    return {"moods": sorted(set(moods)), "words": list(dict.fromkeys(words)), "motif": motif}


# Container resources (vixl_reference('templates') lists them; container-place places one) that suit each kind of
# work; guide() names them with the kind's layouts and a create= starting point (#615 item 07).
CONTAINERS_FOR = {
    "document": ["section-header", "key-value-list", "callout", "stat", "list-block", "labelled-rule"],
    "poster": ["cta", "band", "section-header", "badge", "ribbon"],
    "social-card": ["stat", "testimonial", "product-card", "quote-left", "badge", "photo-caption"],
    "banner-ad": ["cta", "headline-left", "feature-left", "product-card", "band"],
    "slides": ["stat", "key-value-list", "section-header", "list-block", "timeline-step", "callout", "feature-icon",
               "pricing-tier", "profile"],
    "stationery": ["labelled-rule", "section-header", "band"],
    "form": ["section-header", "key-value-list", "labelled-rule", "callout"],
    "diagram": ["callout", "labelled-rule", "list-block"],
    "logo": ["badge-mark", "geometric-mark", "organic-mark"],
    "app-icon": ["badge-mark", "geometric-mark", "organic-mark"],
    "photo-composition": ["photo-caption", "band", "ribbon"],
    "meme": ["band", "ribbon"],
}


FIRST_BUILD_OPERATIONS = 6  # operations whose fields a guide carries; the rest are named
FIRST_BUILD_CRAFT = 3  # guidance texts a guide quotes
CRAFT_TEXT = 500  # characters of each
# What a kind's first export usually is; the extension picks the format.
EXPORT_SUFFIX = {"document": "pdf", "stationery": "pdf", "form": "pdf", "slides": "pptx", "logo": "svg", "animation": "gif"}


def _cut(text, limit):
    """``text`` up to its last whole sentence within ``limit`` characters."""
    return text if len(text) <= limit else text[:limit].rsplit(". ", 1)[0] + "."


def layout_fields(name):
    """What a layout needs filled: each slot that shows as a blank when left out, with its hint; the slots it
    places only when given (``optional``; some replace another slot, so fill ``slots`` first); the optional
    slots it also reads and the options a sparse apply rolls (``vixl_reference('layouts', name=NAME)`` adds
    principles, examples and sizes)."""
    from .layouts import DIRECTION_OPTIONS, describe

    item = describe(name)
    optional = {slot: spec["hint"] for slot, spec in item["slots"].items() if not spec["blank_if_unfilled"]}
    return {"name": name,
            "slots": {slot: spec["hint"] for slot, spec in item["slots"].items() if slot not in optional},
            **({"optional": optional} if optional else {}),
            **({"also_accepts": item["also_accepts"]} if item.get("also_accepts") else {}),
            "rolled_unless_given": ["seed", *DIRECTION_OPTIONS]}


def first_build(kind, create, workspace=None):
    """What a first build of ``kind`` needs beyond the names, so one guide replaces the lookups that used to follow
    it: the calls of the loop, the canvas of the create object, the first layout's slots, the fields of the
    kind's main operations, the opening of its craft guidance, the checks that run and the export call. Composed
    from the layout, size, schema, guidance and check registries; nothing here is a second copy."""
    from .checks import CHECKS
    from .resources import catalog
    from .schema_docs import operation_variant, schema_signature

    item = KINDS[kind]
    layout = (create.get("layout") or {}).get("name")
    path = f"{kind}.{EXPORT_SUFFIX.get(kind, 'png')}"
    result = {"loop": [
        "vixl_apply(create=<create>, operations=[…], preview=true): one atomic call creates the document"
        + (", lays out the copy (put every slot of first_build.layout in create.layout)" if layout else "")
        + ", runs the operations and the checks and returns a preview; create also takes look, style, suites and "
          "font_pairing.",
        "Then one call per round: vixl_apply(operations=[…], check=true, preview=true) edits, checks and shows the "
        "result; fix what the 'fix' findings name until none remain.",
        f"vixl_export(path={path!r}); the extension picks the format (png, pdf, svg, pptx, psd …).",
    ]}
    if create.get("size"):
        from .sizes import resolve

        size = resolve(create["size"])
        result["canvas"] = {key: size[key] for key in ("width", "height", "safe", "dpi") if size.get(key)}
    if layout:
        result["layout"] = layout_fields(layout)
    names = item["operations"]
    fields = {}
    for name in names[:FIRST_BUILD_OPERATIONS]:
        variant = operation_variant(name)
        if variant is not None:
            fields[name] = schema_signature(variant)
    result["operations"] = fields
    result["more"] = ("vixl_reference('operations', name=[…]) has descriptions, constraints and examples"
                      + (f", and the fields of {', '.join(names[FIRST_BUILD_OPERATIONS:])}"
                         if names[FIRST_BUILD_OPERATIONS:] else ""))
    texts = catalog("guidance", workspace=workspace)
    # Guidance named like the kind is already inline as ``principles``.
    quoted = [name for name in item.get("guidance", []) if name != kind and name in texts][:FIRST_BUILD_CRAFT]
    if quoted:
        result["craft"] = {name: _cut(texts[name], CRAFT_TEXT) for name in quoted}
    result["checks"] = {"run_by_check": list(CHECKS), "suite": TESTS[kind][0],
                        "read": "check.by_action in the result: repair what 'fix' lists; 'review' is a judgement call"}
    return result


OTHER_LAYOUTS = 4  # alternatives a new document's starting layout names


def starting_layout(defaults, canvas):
    """The layout a document created for a purpose starts from, so nothing is looked up between create and the
    first batch: the rolled layout with the slots to fill, the choices a sparse layout-apply inherits from the
    document, the margin and safe area in pixels, a few other layouts the purpose prefers and the next call.
    None without a purpose (given, or implied by a named size) or without a rolled layout (house_style off)."""
    from .house_style import profile
    from .layouts import LAYOUTS

    purpose = (defaults or {}).get("purpose")
    direction = (defaults or {}).get("direction") or {}
    name = direction.get("layout")
    if not purpose or name not in LAYOUTS:
        return None
    fields = layout_fields(name)
    item = profile(purpose)
    preferred = item.get("layouts", {}).get("prefer", [])
    kind = purpose if purpose in KINDS else next((kind for kind in item.get("kinds", []) if kind in KINDS), purpose)
    block = {"layout": name, **{key: fields[key] for key in ("slots", "optional", "also_accepts") if key in fields}}
    block["rolled"] = {key: direction[key] for key in ("palette", "mode", "type_scale", "density", "align")
                       if direction.get(key) is not None}
    if isinstance(direction.get("margin"), (int, float)):
        block["margin"] = round(min(canvas["width"], canvas["height"]) * direction["margin"])
    if canvas.get("safe"):
        block["safe_area"] = canvas["safe"]
    others = [other for other in preferred if other != name and other in LAYOUTS][:OTHER_LAYOUTS]
    if others:
        block["other_layouts"] = others
    block["next"] = (f"vixl_apply(operations=[{{type: 'layout-apply', name: {name!r}, <slot>: …}}], check=true, "
                     "preview=true) lays out the copy with the rolled choices, checks and previews; "
                     f"vixl_reference({kind!r}) has operation fields and craft notes")
    return block


def starting_points(kind, workspace=None):
    """What a guide names so the first call needs no further lookup: the containers that suit ``kind``, a
    ``create=`` object for vixl_apply (path, the first recommended size, the purpose and the first layout) and
    ``first_build``, the loop with the layout slots, operation fields, craft notes, checks and export call."""
    from .house_style import purpose_for

    item = KINDS[kind]
    create = {"path": f"{kind}.vixl"}
    if item.get("sizes"):
        create["size"] = item["sizes"][0]
    purpose = purpose_for(kind)
    if purpose:
        create["purpose"] = purpose
    if item.get("layouts"):
        create["layout"] = {"name": item["layouts"][0]}
    return {
        "containers": list(CONTAINERS_FOR.get(kind, [])),
        "containers_with": "{type: container-place, name, resource: NAME, variables: {slot: value}}",
        "create": create,
        "first_build": first_build(kind, create, workspace),
    }


def _directed(result, kind, seed, variety, workspace, moods=None):
    """Attach a rolled direction drawn with the kind's recommendations, and say which choices are in them.

    The roll favours the kind's layouts, looks and styles where the variety level allows their tier
    (at ``low`` only safe entries roll), so a recommendation outside the roll is an opt-in alternative,
    and ``recommendations`` says so for each list instead of leaving two directions to reconcile. ``moods``
    (``brief_moods``) weights the palettes toward the brief's moods."""
    if kind not in NO_DIRECTION:
        from .house_style import tier_of
        from .typefaces import roll_document

        item = KINDS[kind]
        recommend = {"layouts": item["layouts"], "looks": item["looks"], "styles": item["styles"]}
        direction = roll_document(workspace=workspace, seed=seed, variety=variety, kind=kind, recommend=recommend,
                                  brief_moods=moods)
        result["direction"] = direction
        chosen = direction["direction"]
        purpose = direction.get("purpose")
        notes = {}
        for key, kind_name in (("layouts", "layout"), ("looks", "look"), ("styles", "style")):
            pick = chosen.get(kind_name)
            notes[key] = {
                "rolled": pick,
                "in_recommendations": pick in recommend[key],
                "alternatives": [{"name": name, "tier": tier_of(key, name, purpose)}
                                 for name in recommend[key] if name != pick],
            }
        result["recommendations"] = {
            "note": "The direction is one seeded roll from the house style for this purpose and variety level, "
                    "favouring the recommended layouts, looks and styles where the level allows their tier. "
                    "The other recommendations are opt-in alternatives: lock one (locks={layout: NAME}) or raise "
                    "the variety level to roll bolder tiers.",
            **notes,
        }
    result.update(starting_points(kind, workspace))
    return result


def guidance(name, *, workspace=None):
    """One named guidance text (built in or user-added) and the kinds of work that point at it, or None."""
    from .resources import catalog

    texts = catalog("guidance", workspace=workspace)
    if name not in texts:
        return None
    result = {"guidance": name, "text": texts[name]}
    if name == "motifs":
        from .guidance import motif_registry

        result["themes"] = motif_registry()
    kinds = [kind for kind, item in KINDS.items() if name in item.get("guidance", [])]
    if kinds:
        result["kinds"] = kinds
    return result


QUICK_TEXT = 400  # characters of a guidance text a quick start keeps


def quick_start(result, brief=None):
    """The first-step summary of a ``guide`` result (``vixl guide --brief``, ``detail='brief'``): what the piece
    is, the first thing to do, the operations to reach for and how to get the rest; a few hundred characters
    instead of the whole guide (#797)."""
    full = f"vixl guide {brief}" if brief else "vixl guide"
    more = f"{full} (vixl_reference({brief!r})) has the whole guide" if brief else \
        "vixl guide KIND or BRIEF (vixl_reference(KIND or BRIEF)) has one kind's approach"
    if "text" in result and "guidance" in result:  # one guidance text
        text = result["text"]
        cut = text[:QUICK_TEXT].rsplit(". ", 1)[0] + "." if len(text) > QUICK_TEXT else text
        return {"guidance": result["guidance"], "text": cut, **({"more": more} if len(text) > QUICK_TEXT else {})}
    if "kinds" in result and isinstance(result.get("start_here"), list):  # no brief: the start-here recipe
        return {"first_step": result["start_here"][0], "kinds": sorted(result["kinds"]), "more": more}
    short = {key: result[key] for key in ("kind", "title", "summary") if key in result}
    thing = result.get("object")
    if isinstance(thing, dict):
        short["object"] = {key: thing[key] for key in ("kind", "name", "parts") if key in thing} or thing
    approach = result.get("approach") or []
    if approach:
        short["first_step"] = approach[0]
        if len(approach) > 1:
            short["steps"] = len(approach)
    for key in ("create", "operations", "sizes", "finishing_pass"):
        if result.get(key):
            short[key] = result[key][:6] if isinstance(result[key], list) else result[key]
    short["more"] = more
    return short


def guide(brief=None, *, seed=None, variety=None, workspace=None):
    """The start-here recipe and kinds (no ``brief``), one kind, one guidance text, or the best match for a free-text brief."""
    if not brief or not brief.strip():
        from .resources import catalog

        return {"start_here": START_HERE,
                "kinds": {kind: {"title": e["title"], "summary": e["summary"]} for kind, e in KINDS.items()},
                "guidance": sorted(catalog("guidance", workspace=workspace)),
                "also": "vixl_reference(<kind or guidance name>) returns it; vixl_reference('capabilities', name=TOPIC) returns task-specific "
                        "fields and gotchas; vixl_reference('operations') lists every operation by purpose; vixl_reference('styles') lists "
                        "design styles; vixl_reference('layouts') lists text layouts. A brief such as 'a mascot for a coffee brand' picks "
                        "the closest kind.",
                "tip": "Open-ended brief with no text frame (icon, character, scene, pattern)? Start from shape, organic and radial-repeat, "
                       "then look: do not default to a poster layout."}
    key = re.sub(r"[\s_]+", "-", brief.strip().lower())
    if key in ("safe-pools", "safe", "variety"):
        from .safe_catalog import catalog

        return catalog()
    if key in ("operations", "ops", "operation", "operations-index"):
        return {"shapes": SHAPES_FIRST, "operations": operations_index(),
                "next": "vixl_reference('operations', name=[…]) gives each operation's fields, a summary and examples"}
    if key in ("start-here", "start", "recipe"):
        return {"start_here": START_HERE}
    if key == "looks":
        from .looks import catalog

        return {"looks": catalog(), "apply": "{type: look, target: LAYER, look: NAME [, color, amount 0-1, remove: true]}; "
                "amount moves a look between subtle (0) and strong (1); looks are ordinary styles and effects, so they export "
                "to PNG and SVG like hand-added ones (svg: native = SVG filters, raster = embedded raster fallback)"}
    if key == "styles":
        from .styles import listing

        return listing()
    if key in KINDS:
        return _directed({**entry(key), "finishing_pass": finishing_pass(key), "start_here": START_HERE_POINTER},
                         key, seed, variety, workspace)
    found = guidance(key, workspace=workspace) or (key in GUIDANCE_ALIASES
                                                   and guidance(GUIDANCE_ALIASES[key], workspace=workspace))
    if found:
        return found
    from .objects import find as find_kind, kind_in_text, registry

    from .guidance import motifs

    kinds = registry(workspace)
    ranked = match(brief)
    implied = motifs(brief)
    subject = find_kind(brief, kinds) or kind_in_text(brief, kinds)
    if not ranked and subject and not implied:
        return object_guide(subject, workspace)
    if not ranked and implied:
        # A brief that names a setting but no kind of work ("a lighthouse at dusk") is a scene.
        ranked = ["scene"]
    if not ranked:
        raise VixlError("no_match", f"No kind of work matches {brief!r}; kinds: {', '.join(KINDS)}. Call vixl_reference() for the start-here "
                                    "recipe and the guidance names.", field="brief", suggestions=list(KINDS)[:6], allowed=list(KINDS))
    best = ranked[0]
    result = _directed({"matched": best, **entry(best), "alternatives": ranked[1:4],
                        "finishing_pass": finishing_pass(best), "start_here": START_HERE_POINTER},
                       best, seed, variety, workspace, brief_moods(brief, implied))
    if subject:
        result["object"] = object_summary(subject, workspace)
    if implied:
        result["motifs"] = implied
    return result


SUMMARY_BUILD = ("approach", "operations", "organic", "shapes", "palette", "placements")


def object_summary(kind, workspace=None):
    """What a brief's subject is made of, from the object taxonomy, and how to declare it."""
    from .objects import describe

    item = describe(kind, workspace)
    # What drawing the subject needs inside a larger piece; research, looks and the example stay one call away.
    build = {key: value for key, value in item.get("build", {}).items() if key in SUMMARY_BUILD}
    return {"kind": item["kind"], "path": item["path"], "parts": [p["name"] for p in item["parts"]],
            "required_parts": item["required_parts"], "connections": item["connections"],
            "layering": item["layering"],
            **({"build": build} if build else {}),
            "declare": {"type": "object", "target": "GROUP", "kind": item["kind"]},
            "more": f"vixl_reference('objects', name={item['kind']!r}) adds research notes"
                    + (" and a working example batch" if item.get("build", {}).get("example") else "")}


# The declare-and-review loop every object shares; a kind's build block adds how to draw it.
OBJECT_LOOP = [
    "Group the parts and declare the object: {type: object, target: GROUP, kind: KIND}; name each part with "
    "{type: object, action: part, target: LAYER, part: NAME, side: left|right} (depth: far|near in a side view).",
    "Read vixl_document(action='inspect', object=GROUP): it lists the parts and the required parts still missing; "
    "paths such as GROUP/head work wherever a layer name does.",
    "Test, then look: vixl_check(checks=['object']) reports missing parts, gaps between parts that must touch, "
    "proportions, symmetry and layering; vixl_render(isolate=[GROUP], views=['parts'], exploded=true) shows each "
    "part alone.",
    "Reuse and hand off: object-save / object-place, vixl_export(isolate=[GROUP]) to SVG, PNG, PDF, PSD or "
    "a portable .vixl object.",
]


def object_guide(kind, workspace=None):
    """vixl_reference for a subject (dog, guitar, cactus …): the object's parts, its kind's build block (approach,
    placements, operations, research and a working example) and the declare-and-review loop. A kind without a
    build block gets the generic drawing step."""
    from .objects import describe

    item = describe(kind, workspace)
    build = item.pop("build", {})
    presets = item["organic_presets"]
    loop = [step.replace("KIND", repr(item["kind"])) for step in OBJECT_LOOP]
    draw = build.get("approach") or [
        "Draw each part as its own layer (shape, pen, organic"
        + (f" with preset {presets[0]!r}" if presets else "") + ", pathfinder) in the group's coordinates, "
        "back to front as layering says; parts that meet overlap by a few pixels."]
    return {
        "object": item,
        **({"build": build} if build else {}),
        "approach": [*draw, *loop],
        "operations": build.get("operations") or ["object", "group", "shape", "pen", "organic", "pathfinder",
                                                  "reparent", "object-save", "object-place"],
        "guidance": build.get("guidance") or ["multi-part-objects", "anatomy-proportions", "imperfection"],
        "read_guidance": "vixl_reference(NAME) returns each guidance text",
        "start_here": START_HERE_POINTER,
    }

"""Headless CLI and interactive shell. Project changes autosave after every successful command."""

import argparse
from copy import deepcopy
import glob
import json
import os
from pathlib import Path
import re
import shlex
import sys
import tempfile

from .io_policy import read_json  # noqa: F401 - moved to io_policy; importable from here for one release
from .fileio import file_lock

from . import __version__
from .assets import read_bounded
from .cli_summary import command_of, human_output, wants_json
from .commands import TOP_LEVEL_COMMANDS, Parser, compile_command, compile_script, dimensions, normalize, pairs
from .errors import VixlError, for_surface, friendly, require
from .model import Limits

DETAILED_HELP = """Vixl — a headless design engine for AI agents. Ideas become editable.

Usage: vixl [--project FILE] [--json] COMMAND ...
       vixl                         Interactive editing shell

Documents: pack SOURCE_FOLDER OUTPUT.vixl, unpack PROJECT.vixl SOURCE_FOLDER,
           new SIZE|NAME [-o FILE] [--background COLOR] [--dpi N] [--landscape] [--bleed],
           open FILE, save [FILE]   (NAME: letter, a4, business-card, instagram-portrait, favicon …)
           convert OLD.vixl [-o NEW.vixl] [--look preserve|current] [--dry-run] [--report R.json] | DIR --out OUTDIR,
           convert-batch OLD-CALLS.json [-o NEW.json]   (documents and tool calls from earlier releases)
Inspect:   status, inspect [LAYER], describe, layers, effects [LAYER], manifest,
           dependencies, reproduce --check, schema [OPERATION…] (one operation's fields, e.g. schema particles)
Layers:    add FILE --name NAME, solid --color COLOR, gradient --start A --end B,
           text add TEXT --name NAME --size N, text NAME --text TEXT,
           remove, rename, duplicate, hide, show, raise, lower, top, bottom, reorder
Objects:   objects [QUERY] | objects show KIND | objects tree (taxonomy), object GROUP --kind dog [--label L],
           object part LAYER --part leg [--side left], object unset GROUP, inspect --object NAME|PATH|*,
           object plan KIND [--height N] [--apply] (placeholder parts), object outline GROUP [--outline parts],
           object-save GROUP --name N, object-place N [--x X --y Y --scale S] [--source obj.vixl],
           export dog.svg --isolate dog [--padding 8], export dog.vixl --isolate dog (portable object)
Access:    accessibility --lang en-GB [--title T] [--page-alt TEXT] [--reading-order A B], layer-intent LAYER --alt TEXT
           | --decorative, check --checks accessibility
Organic:   organics (presets, generators, rules), organic PRESET [--set petals=8] [--color petals=#fff] [--seed N],
           organic --parts JSON, organic --target NAME --seed N (regrow)
Imperfect: irregular TARGET --seed N [--strength subtle|natural|rough] (wobble, stroke weight, color drift, micro placement),
           tear TARGET --seed N [--edges bottom] (torn edge as a mask; --as path for layers), --remove undoes either
Charts:    chart bar|stacked-bar|percent-bar|horizontal-bar|line|area|pie|donut --name N (--csv FILE | --categories JSON --series JSON)
           [--title T] [--legend bottom] [--value-labels true] [--number-format '#,##0'], chart line --target N (restyle, resize, change kind),
           chart-data --target N --set DEC=3330 | --append 'JAN=1,2' | --remove-category C | --reload; exports to .pptx as a native chart,
           chart-emphasis DEC --target N [--series S] [--mute fade|desaturate] [--annotate 'Best: ${value}'] | --clear (highlight, mute the rest)
Tables:    table --name N (--table JSON | --csv FILE) [--align left,decimal] [--width W] [--zebra] [--borders all],
           table-data --target N --set ROW:COLUMN=VALUE | --append JSON | --remove-row R | --reload; exports to .pptx as a native table
Design:    pen, shape, shape-place, container-place, container-swap, container-reflow, group, ungroup, reparent LAYER… --into GROUP|page, clip, layer-style, distribute, style-define,
           style-apply, swatch, artboard, frame, replace-contents, repeat, repeat-blend,
           adjustment, lut, lookup, comp-save, comp-apply, text-layout, pathfinder, symbol, symbol-instance,
           stack GROUP [--direction vertical|horizontal] [--gap N|2u] [--align A] [--justify J] [--hide-if-empty] (auto-layout)
Guides:    guide NAME x|y POS | guide NAME --kind line|ray|segment|point|circle|path …, guides,
           grid NAME [--kind columns|baseline|thirds|golden|armature|golden-spiral|polar|isometric|triangular|hex|oblique|perspective],
           place LAYER… --guide NAME [--at F | --start F --end F | --spacing PX | --with GUIDE] [--orient tangent],
           snap LAYER… [--tolerance 8], check --checks guides alignment, render --out F --show-guides | --show-rulers [STEP] | --show-bounds [LAYER…]
           guide NAME --rect X Y W H --role safe|keep-out|fold|trim|bleed (a printer's rules: check safe_area enforces them),
           guides-import TEMPLATE.png|.psd [--color HEX=ROLE …] [--layer NAME=ROLE …] [--ruler-guides fold] [--save SET]
           (no --color: list the template's line colours), guide-set SET [--fit scale|stretch|none] [--replace],
           guide-set-save SET [--guides NAME …]
Pages:     page add NAME [--master M] [--after P] [--duplicate P] [--notes TEXT], page select|remove P, page move P --index N,
           page set P [--rename N] [--notes TEXT] [--hidden] [--transition fade], master add NAME [--from P], pages,
           render --page 2 | --page all (contact sheet), export deck.pdf|deck.pptx [--pages 1-3,5] [--pdf-content raster],
           export deck.html [--presenter-theme dark|light|auto] [--slide-images svg|png] [--start-slide N] [--no-notes],
           check --checks deck [--min-font 18] [--max-words 60]; any operation accepts "page": P
Diagrams:  diagram-from-text "A -> B -> C" --name NAME [--layout layered|tree|radial|mindmap|grid] [--direction TB|LR] [--routing orthogonal|curved|straight],
           diagram NAME --nodes JSON --edges JSON, diagram-set NAME [--text TEXT] [--nodes JSON] [--remove-nodes ID…] [--delete], check --checks diagram
Text flow: text-flow create NAME --text TEXT --x N --y N --width N --height N [--columns 2 --gutter 24] [--keep-together --orphans 2 --widows 2],
           text-flow add-frame|link|unlink|reflow|set|style|delete NAME …, check --checks flow
Forms:     field add KEY --kind text|multiline|number|date|checkbox|radio|dropdown|signature --label TEXT [--required] …,
           field set LAYER …, field list, form settings [--tab-order reading|explicit] [--title T] [--lang en-US],
           check --checks form [--sample worst|rows.csv], render --out F --show-fields [--set KEY=VALUE],
           export form.pdf --fillable, form fill --set KEY=VALUE --out filled.pdf | --data rows.csv (--out DIR | --combine all.pdf)
Drawings:  drawing import sketch.jpg --name house [--settings '{"ink": "original"}'], drawing clean|vectorize|straighten|smooth house,
           drawing fill house --points '[[x, y, "#fc0"]]', drawing stroke house --points '[[x, y], …]', drawing restyle house,
           drawing report house, drawing compare house --out c.png, check --checks drawing, ai drawing-color house --prompt TEXT
Linked:    link FILE.vixl [--name N] [--width W] [--fit fill|fit|stretch] [--position top-left] [--crop X,Y,W,H] [--artboard A] [--page P]
           [--set NAME=VALUE], link-set LAYER … (changes a link), link-refresh [LAYER], link-embed LAYER, links-relink FROM TO, links (each link: ok, stale or missing)
           links impact SOURCE.vixl [--group NAME | --glob GLOB …] [--apply] (check every document that links to SOURCE)
Merge:    merge [TEMPLATE.vixl] --data rows.csv --out sheets.pdf [--sheet-document sheets.vixl] [--size letter] [--cols 2 --rows 3]
           [--gutter 0.125] [--margin 0.5] [--bleed template|0.125] [--no-crop-marks] [--registration] [--slug TEXT] [--copies N]
           [--dry-run] [--skip-invalid] [--unknown warn|error|ignore] [--replace], merge --rerun sheets.vixl [--data new.csv]
Booklet:   booklet [SOURCE.vixl] --out booklet.pdf [--sheet-document sheets.vixl] [--pages 1-8] [--creep 0.03] [--flip short|long]
           [--blanks end|before-last] [--no-fold-marks] [--size tabloid] [--margin 0.5] [--bleed template|0.125] [--no-crop-marks]
           [--registration] [--slug TEXT] [--dry-run] [--replace] (saddle stitch: reader pages onto printer spreads)
Measure:   info, sample X Y, histogram [--region X Y W H], info --target TEXT,
           spacing --targets A B C --axis vertical [--expected N] [--tolerance N] [--check],
           spacing --around BODY --before HEADER --after FOOTER,
           check [--safe-area 5%] [--avoid X Y W H] [--thumbnail-width 320] [--strict] [--profile final]
           check --checks print color_vision [--ink-limit 300] [--min-ppi 200]
           check --all [GLOB …] | --group NAME [--profile final] [--fail-on error|warning|fix|review|never] [--no-waivers]
           [--changed-since REF] [--base REF] [--since-last] [--format markdown|json|junit|sarif|github] [--write sarif=vixl.sarif] (many documents, one report)
           approve [--group NAME] [--clear] [--author WHO] (record the approved look; later checks flag changes)
Pixels:   pixel-art, pixel-draw, pixel-palette, pixel-transform, sprite-sheet, pixels [LAYER],
           frame-save NAME [--duration MS], frame-apply NAME, frame-delete NAME,
           animation, animation-set --loop N --order FRAME FRAME,
           animation-set --name walk --order FRAME FRAME [--duration MS | --durations MS MS] [--loop N] | --name walk --delete,
           frames-edit --operations JSON [--animation NAME | --frames FRAME FRAME] [--scene],
           export-animation --out FILE --format gif|apng|webp|mp4|webm|sheet [--animation NAME] [--scale N]
                            [--sampling nearest|smooth] [--colors N] [--quality N]
Editing:   move, resize, scale, rotate, pivot, flip, crop, opacity, blend, align,
           select-layer, select wand|lasso|path|rect|ellipse|color, mask, filter, effect, rasterize,
           merge-layers LAYER LAYER… [--name N], flatten [--keep-hidden] [--name N]
Effects:   brightness, contrast, saturation, hue, exposure, gamma, temperature,
           tint, white-balance, shadows, highlights, blur, sharpen, denoise, grayscale, invert,
           posterize, threshold, noise, grain, vignette, auto-tone, auto-color, auto-contrast;
           effect disable|enable|remove|set|move LAYER EFFECT, lookup LAYER LUT
Layout:    canvas resize SIZE, canvas size NAME [--landscape] [--bleed], canvas dpi N, constrain, unconstrain,
           variable set NAME VALUE
History:   undo [N], redo [N], history, checkpoint NAME, branch NAME,
           checkout REF, branches, compare REF REF --out FILE [--isolate LAYER…], diff A B [--out D.png] (two documents or images)
Automate:  apply FILE|- [--dry-run] [--check [CHECK…]] [--preview PNG [--isolate LAYER…]], run SCRIPT, batch GLOB --run SCRIPT --out DIR,
           workflow ACTION --request FILE [--workspace DIR] (workflow schema lists actions; proof, logo-package, brand-board …),
           package (--production out/production.json | --files GLOB…) --out delivery.zip [--source DOC.vixl]
           [--name TEMPLATE] [--layout by-format|by-artboard] [--lock FILE] [--dry-run] (outputs, manifest, report, proof),
           pipeline run NAME [--dry-run|--execute] [--run ID] (a saved pipeline), watch [--config .vixl/watch.json]
           [--once|--ticks N] (re-check, run pipelines or re-sync on save, source, brand and data changes and schedules),
           compose --request FILE [--preview P.png] (create → layout → look → operations → check → exports, atomic),
           each layer --name PATTERN -- COMMAND, preset save|apply|show NAME,
           transaction begin|commit|rollback, assert RULE, validate [PROFILE]
Lyrics:    lyrics align AUDIO LYRICS -o TIMING [--provider NAME], timing-edit TIMING --edits JSON -o TIMING,
           timing-export TIMING -o LRC, preview BUILD --cue N -o FILE, review BUILD --approve|--changes-requested
Emoji:     emoji list|get|template|settings|replace|install|reset|artwork|destinations|requirements|export (emoji --help)
Resources: commands, shapes, sizes [--category print], palette list|show|add|apply,
           template list|show|add|new|apply, layout list|show|apply NAME [--seed N|random] [--set title=…],
           guidance list|show|add|apply|import|remove, providers, models,
           catalog export [--out FILE [--overwrite]] [--section NAME] (versioned JSON bundle of the catalogs), catalog schema
Type:      fonts [--category serif] [--mood M], font show FAMILY, font pairings [--mood M] [--for poster],
           font pairing NAME, font principles, font install FAMILY [--weight 700] [--role heading|body], font pair NAME|random,
           font use NAME --role heading|body, font list|import, --scope workspace [--workspace DIR] (install/pair: brand.json
           default for new documents; install's role defaults to heading),
           font cover [--text T] [--script Thai] (install Noto fallbacks for CJK, Devanagari, Thai ... text),
           font system [QUERY] [--styles] [--limit N] (fonts installed on this machine; text font takes their names)
Finish:   look LAYER NAME [--color C] [--amount 0-1] [--remove]  (clean-flat, subtle-grain, light-paper, glow, neon,
           soft-shadow, hard-shadow, outline, gradient, soft-halo, grain, paper, film, duotone, risograph, sketch,
           watercolor, halftone, hand-made, plush), looks (catalog),
           radial-repeat LAYER --count N [--cx 50%] [--cy 50%] [--sweep 360] [--start-angle D] [--mirror] [--name N]
           [--rotation-step D] [--scale-step F] [--opacity-step F] [--rotation-jitter D] [--seed N] [--merge],
           scatter LAYER --source MOTIF… | --preset fur [--count N|--spacing PX] [--placement inside|along] [--merge],
           pattern-scatter --source MOTIF… --width W --height H [--count N] [--seed N] [--pattern NAME],
           guide [BRIEF|GUIDANCE] (what to make: icons, characters, scenes, patterns … with the operations, layouts and looks that
           suit it; or a guidance text such as natural-motion), capabilities [TOPIC] (fields, gotchas and guidance per topic)
Styles:    styles [list [QUERY] | show NAME | apply NAME [--palette] | check [NAME]], style-set NAME… [--options JSON],
           check --checks style [--style NAME…] (premade rules for swiss, brutalist, minimalist, art-deco …)
Dice:      roll [--apply] [--set title=…] [--for poster] [--mood M] [--size NAME] [--seed N|random] [--lock palette=sage]
           [--variety low|medium|high] [--unfilled omit|blank], house [show PURPOSE] (the house style)
Brand:     brand validate [--preset NAME] (missing roles, fonts, logos), brand show [--preset NAME]; workflow brand-board;
           brand init [--palette P] [--pairing P] [--font ROLE=FILE], brand pack OUT.vixlbrand, brand install FILE
           [--preset-only], brand element NAME --from FILE.vixl [--object GROUP]
Color:     color [info] COLOR…, color convert COLOR --to oklch|cmyk|…, color harmony COLOR --scheme triadic,
           color scale COLOR | A B [--count N], color mix A B, color contrast FG BG, color names QUERY,
           palette-generate NAME COLOR [--scheme scale|triadic|…], type-scale --base 16 --ratio golden
Paint:     brushes, paint-layer [--name N], paint [LAYER] --brush ink --points JSON | --path SVG
           [--size N] [--color C] [--erase], paint-clear [LAYER] [--last N], brush-define NAME --base B
Motion:    timeline, timeline set --duration 3s --fps 30 [--loop N] [--loop-mode seamless|off] [--close],
           keyframe LAYER PROP TIME VALUE,
           animate LAYER PROP --to V [--from V] [--start T] [--duration T] [--easing E] [--intent entrance|exit|loop|emphasis],
           animate-preset LAYER PRESET [--start T] [--duration T], marker NAME TIME, easings,
           text-animate TEXT PRESET [--unit char|word|line] [--stagger T] [--direction D] [--mode in|out|in-out],
           export-timeline --out FILE.gif|.webp|.png|.zip|.mp4 [--fps N] [--scale N] [--colors N],
           timeline-sheet --out FILE [--count 8], render --time 1.5s --out FILE
Output:    export FILE [--quality N] [--title T] [--max-bytes N] [--scale 2x] [--profile NAME] [--dpi N]
           [--cmyk [--icc PROFILE.icc] [--ink-limit 300]] [--proof] [--simulate deuteranopia],
           export FILE.html | FILE.pdf | FILE.ico [--icon-sizes 16 32 48], export-icons --out DIR [--set web|apple|android|all],
           render [PROJECT] --out FILE [--set NAME=VALUE] [--artboard NAME] [--comp NAME],
           render --data rows.csv --out DIR, export-screens --out DIR --scales 1 2,
           convert --grayscale
AI:        ask PROMPT [--apply], generate --prompt TEXT --provider NAME,
           detect objects|faces, ocr, ai describe|info|regenerate|background-remove|upscale|extend,
           select object LABEL --provider NAME, ai remove|content-aware-fill|select-subject
Updates:   update [--check | --rollback], updates [on | off | status]
Cache:     cache info | cache clear (the disk render cache; VIXL_RENDER_CACHE=off, VIXL_CACHE_MAX_MB=256)
Services:  serve | view [--host 127.0.0.1] [--port 8765], notes list|add|resolve
           mcp [--workspace DIR] [--http] [--tools default|ai] [--planner] [--require-document]
           start [--workspace DIR] [--port 8766] [--no-browser] (launcher page: choose the workspace folder in a
           folder dialog, start its MCP server), start --shortcut (add Vixl to the applications or Start menu)
           host --root DIR [--port 8767] [--token-env VIXL_HOST_TOKEN | --token-file FILE] [--offline] [--bind ADDR]
           per-call limits (serve, view, mcp, host): [--call-timeout S] [--max-megapixels N] [--max-pages N] [--max-concurrent N]
Import:    import FILE.svg [--svg-mode editable|appearance|auto] | FILE.pdf [--page 1] [--dpi 144] [--font-map SRC=NAME]
           import PHOTO.jpg | https://HOST/photo.jpg [--name N] [--credit TEXT] [--license TEXT]
           import FIGMA_URL_OR_KEY --format figma [--node 1:2] [--rasterize-unsupported]

Options: --project/-p FILE, --json, --allow-linked, --plugins, --max-pixels N, --detail brief|compact|full, --version
Use vixl commands --json for a complete inventory; vixl COMMAND --help works without a document. See docs/reference/commands.md.
"""


HELP = """Vixl — a headless design engine for AI agents.

Usage: vixl [--project FILE] [--json] COMMAND ...
       vixl                         Interactive editing shell

Documents: new, open, save, pack, unpack, convert (older documents and tool calls)
Inspect:   status, inspect, layers, manifest, schema [OPERATION…], dependencies
Create:    add, shape, text, gradient, organic, diagram, chart, table
Edit:      move, resize, rotate, group, ungroup, mask, effect
Design:    compose, layout, template, roll, brand, palette, font, look
Objects:   objects, object, object-save, object-place
Pages:     page, master, pages, text-flow, field, form
Motion:    timeline, keyframe, animate, export-timeline, export-animation
Checks:    check, validate, assert, reproduce, diff, compare
History:   undo, redo, history, checkpoint, branch, checkout
Automate:  apply, run, batch, workflow, each, transaction
Output:    render, export, export-icons, export-screens, catalog export, package
Resources: guide, capabilities, commands, shapes, sizes, styles, emoji
AI:        ask, generate, detect, ocr, ai, providers, models
Services:  serve, view, mcp, host, start (launcher page; no terminal needed after start --shortcut)
Manage:    update, updates, cache

Use --out FILE (or -o FILE) for output destinations.
Use vixl COMMAND --help for options, vixl commands --json for the inventory,
or vixl help --full for the detailed command reference.
Global options: --project/-p FILE, --json, --allow-linked, --plugins,
                --max-pixels N, --detail brief|compact|full, --version
"""


# Geometry that can run to thousands of numbers; `layers` abbreviates it (inspect LAYER and `layers --full` keep it).
BULKY = ("path", "path_view", "path_nodes", "points", "nodes", "strokes", "pixels", "mesh")


def listing_layer(layer):
    """A layer for the `layers` listing: long path data and point lists become a short note."""
    result = {}
    for key, value in layer.items():
        if key in BULKY and not isinstance(value, (int, float)) and len(json.dumps(value, default=str)) > 160:
            size = f"{len(value):,} characters" if isinstance(value, str) else f"{len(json.dumps(value, default=str)):,} bytes"
            value = f"<{size}; vixl inspect {layer['name']} shows it>"
        result[key] = value
    return result


def emit(value, machine=False, command=None, human=False):
    """Print a result: a short summary when ``human`` (a terminal without --json), otherwise the JSON."""
    if value is None:
        return
    if human and isinstance(value, (dict, list)):
        from .cli_summary import summarize

        print(summarize(value, command))
    elif machine or isinstance(value, (dict, list)):
        # ASCII JSON is also valid UTF-8 and survives redirected legacy Windows
        # streams. Never turn a successfully saved edit into an encoding error.
        print(json.dumps(value, indent=2, ensure_ascii=True, allow_nan=False))
    else:
        print(value)


def error_line(payload, human):
    """The one-line error; in a terminal it ends with the suggestions the JSON error carries."""
    line = f"ERROR: {payload['message']}"
    hints = [str(item) for item in payload.get("suggestions") or [] if isinstance(item, (str, int))][:4]
    if human and hints and not any(hint in payload["message"] for hint in hints):
        line += f" (try: {', '.join(hints)})"
    return line


def session_path():
    return Path.cwd() / ".vixl-session.json"


def remember(path):
    fd, temporary = tempfile.mkstemp(dir=Path.cwd())
    try:
        with os.fdopen(fd, "w") as stream:
            json.dump({"project": str(Path(path).resolve())}, stream)
        os.replace(temporary, session_path())
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def current_path(explicit=None):
    if explicit:
        return Path(explicit).resolve()
    try:
        return Path(json.loads(session_path().read_text())["project"])
    except (OSError, ValueError, KeyError):
        raise VixlError("no_project", "No current project. Use vixl new SIZE -o FILE or vixl open FILE.")


def ambient_note(explicit, path, human):
    """Once per remembered document, tell a person in a terminal which file a command without -p edits."""
    if explicit or not human:
        return
    try:
        record = json.loads(session_path().read_text())
        if record.get("noted"):
            return
        session_path().write_text(json.dumps({**record, "noted": True}))
    except (OSError, ValueError, AttributeError):
        return
    print(f"note: editing {Path(path).name} (the current document; -p FILE chooses another)", file=sys.stderr)


def typo_hint(cmd):
    """A did-you-mean for a command word that is no command or operation, or None."""
    from .commands import close_matches
    from .operations import OPERATION_TYPES
    from .constants import EFFECTS

    if cmd in TOP_LEVEL_COMMANDS or cmd in OPERATION_TYPES or cmd in EFFECTS:
        return None
    return close_matches(cmd, [*TOP_LEVEL_COMMANDS, *OPERATION_TYPES]) or None


def has_document(explicit=None):
    """Whether a command has a document to read: ``-p`` or a session's existing current file."""
    try:
        return current_path(explicit).is_file()
    except VixlError:
        return False


GUIDE_OPTIONS = {"--kind", "--x", "--y", "--angle", "--radius", "--points", "--d", "--delete", "--rect", "--role"}


def guide_operation(args):
    """`vixl guide` is both the craft guide (free text) and the guide operation. The operation is
    `guide NAME x|y POSITION` or `guide NAME` with a guide option such as --kind or --delete."""
    if any(arg.split("=", 1)[0] in GUIDE_OPTIONS for arg in args):
        return True
    return len(args) == 3 and args[1] in ("x", "y") and re.fullmatch(r"-?\d+(\.\d+)?", args[2]) is not None


def output_options(args, command):
    p = Parser(prog=f"vixl {command}")
    p.add_argument("path", nargs="?")
    p.add_argument("--out", "--preview", dest="out")
    p.add_argument("--overwrite", action="store_true", help="Replace existing export files")
    p.add_argument("--strict", action="store_true", help="Refuse output when design checks fail")
    p.add_argument("--no-check-status", dest="check_status", action="store_false", default=None)
    p.add_argument("--dry-run", action="store_true", help="Quote export units without writing")
    p.add_argument("--quality", type=int, default=None)
    p.add_argument("--title", help="PDF document title (default: the page's title layer, then the file name)")
    p.add_argument("--max-bytes", type=int, help="Size budget: warn when a raster export is larger")
    p.add_argument("--scale", default="1")
    p.add_argument("--profile")
    p.add_argument("--format", choices=["PNG", "JPEG", "WEBP", "TIFF", "AVIF", "SVG", "JPG", "PDF", "ICO", "HTML", "PPTX", "PSD",
                                                "TTF", "OTF", "WOFF", "WOFF2"])
    p.add_argument("--background", default="white")
    p.add_argument("--set", action="append")
    p.add_argument("--artboard")
    p.add_argument("--comp")
    p.add_argument("--data")
    p.add_argument("--no-check", action="store_true", help="skip the per-row design check with --data")
    p.add_argument("--sampling", choices=["smooth", "nearest"], default="smooth")
    p.add_argument("--svg-policy", choices=["appearance", "strict"], default="appearance")
    p.add_argument("--color-space", "--colorspace", choices=["rgb", "cmyk"], default="rgb")
    p.add_argument("--cmyk", dest="color_space", action="store_const", const="cmyk")
    p.add_argument("--icc", "--icc-profile", dest="icc", help="CMYK ICC profile for separation or proofing")
    p.add_argument("--intent", choices=["perceptual", "relative", "saturation", "absolute"], default="relative")
    p.add_argument("--black-generation", type=float, default=1.0)
    p.add_argument("--ink-limit", type=float, help="Total area coverage limit in percent, e.g. 300")
    p.add_argument("--proof", action="store_true", help="Soft-proof the CMYK separation as RGB")
    p.add_argument("--simulate", choices=["protanopia", "deuteranopia", "tritanopia", "achromatopsia"])
    p.add_argument("--dpi", type=float)
    p.add_argument("--icon-sizes", type=int, nargs="+")
    p.add_argument("--time", help="Render a timeline frame: ms, 1.5s, 50%% or a marker")
    p.add_argument("--show-guides", action="store_true", help="Draw the document's guides over a raster render")
    p.add_argument("--show-rulers", nargs="?", const=True, type=float, metavar="STEP",
                   help="Draw a coordinate grid labelled in document pixels over a raster render (STEP: grid step)")
    p.add_argument("--show-bounds", nargs="*", metavar="LAYER",
                   help="Outline layers with 'name x,y WxH' labels over a raster render (none named: every top-level layer)")
    p.add_argument("--page", help="Page name or number of a multi-page document; 'all' renders a contact sheet")
    p.add_argument("--pages", help="PDF/PowerPoint pages: numbers, ranges and names, e.g. 1-3,5,intro")
    p.add_argument("--pdf-content", choices=["vector", "raster"], help="PDF pages as vector text and shapes (default, also CMYK) or one image per page")
    p.add_argument("--presenter", action="store_true", default=None,
                   help="HTML: a self-contained slide presentation (the default for multi-page documents)")
    p.add_argument("--no-presenter", dest="presenter", action="store_false", help="HTML: one static image, not a presentation")
    p.add_argument("--presenter-theme", choices=["dark", "light", "auto"], help="Presentation surround and controls")
    p.add_argument("--slide-images", choices=["svg", "png"], help="Presentation slides as inline vectors (default) or PNGs")
    p.add_argument("--start-slide", help="Presentation: slide number or page name shown first")
    p.add_argument("--no-notes", action="store_true", help="Presentation: leave the speaker notes out of the file")
    p.add_argument("--columns", type=int, help="Contact sheet columns with --page all")
    p.add_argument("--fillable", action="store_true", help="PDF with fillable form fields")
    p.add_argument("--tagged", action="store_true",
                   help="PDF with a structure tree (headings, paragraphs and figures in reading order) for screen readers")
    p.add_argument("--dielines", choices=["include", "exclude", "only"],
                   help="Dieline layers (cut, fold, perf) in PDF, SVG and image exports: include (default), exclude "
                        "(artwork alone) or only (the die drawing alone)")
    p.add_argument("--psd-text", choices=["editable", "pixels"], help="PSD: text as pixel layers only (default), "
                   "or plain text also as editable type layers")
    p.add_argument("--fill-mode", choices=["flatten", "editable"], default="flatten",
                   help="With field values in --set: draw them into the artwork, or prefill a fillable PDF")
    p.add_argument("--show-fields", action="store_true", help="Outline form fields with their keys and tab order")
    p.add_argument("--alpha", choices=["auto", "keep", "flatten"], default="auto",
                   help="PNG/WEBP/TIFF/AVIF: RGB when opaque (auto), always RGBA (keep), or RGB on --background (flatten)")
    p.add_argument("--isolate", nargs="+", metavar="LAYER",
                   help="export only these layers or objects (dog, person/guitar, object:KIND), cropped to their ink; "
                        "a .vixl output writes a portable object document")
    p.add_argument("--padding", type=float, help="pixels around the ink with --isolate (default 0)")
    return p.parse_args(args)


def presenter_options(a):
    """``--presenter``/``--no-presenter`` and the presenter flags as the export's ``presenter`` option."""
    options = {"theme": a.presenter_theme, "slide_images": a.slide_images,
               "start": int(a.start_slide) if a.start_slide and a.start_slide.isdigit() else a.start_slide,
               "notes": False if a.no_notes else None}
    options = {key: value for key, value in options.items() if value is not None}
    return a.presenter if options == {} or a.presenter is False else options


def print_options(a, limits):
    """Shared CMYK/proof/vision/dpi export arguments from parsed output options."""
    return {
        "color_space": a.color_space,
        "icc_profile": read_bounded(a.icc, limits.max_asset_bytes) if a.icc else None,
        "intent": a.intent,
        "black_generation": a.black_generation,
        "ink_limit": a.ink_limit,
        "proof": a.proof,
        "simulate": a.simulate,
        "dpi": a.dpi,
        "icon_sizes": a.icon_sizes,
        "time": (float(a.time) if a.time.replace(".", "", 1).isdigit() else a.time) if a.time else None,
    }


def dispatch(argv):
    from .normalize import CLI_NOTES

    notes = []
    token = CLI_NOTES.set(notes)
    try:
        result, machine = _dispatch(argv)
        if notes:
            records = result if isinstance(result, list) else [result]
            for record in records:
                if isinstance(record, dict):
                    record.setdefault("normalized", []).extend(notes)
        return result, machine
    finally:
        CLI_NOTES.reset(token)


def mcp_parser():
    """The `vixl mcp` argument parser; shipped launch configurations are tested against it."""
    p = Parser(prog="vixl mcp")
    p.add_argument("--workspace", help="Directory containing documents, imports and exports")
    p.add_argument("--allow-screen-capture", action="store_true", default=None,
                   help="Allow MCP tools to capture the local desktop; also VIXL_ALLOW_SCREEN_CAPTURE=1")
    p.add_argument("--planner", action="store_true", help="With --tools ai: expose the vixl_ai_plan tool")
    p.add_argument("--tools", choices=["default", "ai"], default="default",
                   help="default: the design tools; ai: the provider-backed tools (run as a second server)")
    p.add_argument(
        "--require-document",
        action="store_true",
        default=None,
        help="Every document tool call must pass document= (no shared active document); "
        "also VIXL_REQUIRE_DOCUMENT=1",
    )
    p.add_argument("--http", action="store_true", help="Serve Streamable HTTP at /mcp")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8766)
    p.add_argument("--token-env", default="VIXL_API_TOKEN")
    service_arguments(p)
    from .call_limits import add_arguments

    add_arguments(p)
    return p


def service_arguments(parser):
    """Flags shared by ``vixl mcp``, ``serve`` and ``view``: no-network mode and direct TLS."""
    parser.add_argument("--offline", action="store_true",
                        help="Turn off every network access (URL imports, font downloads, providers); "
                        "also VIXL_OFFLINE=1")
    parser.add_argument("--tls-cert", help="Serve HTTPS with this PEM certificate (with --tls-key)")
    parser.add_argument("--tls-key", help="The PEM private key for --tls-cert")


def service_setup(args):
    """Apply ``--offline`` for the whole process; return the ``tls`` pair (or None)."""
    if args.offline:
        from .plugins import external

        # --plugins is a global option, so it ran before --offline was seen.
        require(not external.enabled(), "--plugins cannot be combined with --offline: third-party plugin code is not "
                "bound by offline mode", "network_disabled", field="plugins")
        os.environ["VIXL_OFFLINE"] = "1"
    return (args.tls_cert, args.tls_key) if args.tls_cert or args.tls_key else None


def _dispatch(argv):
    global_parser = Parser(add_help=False, allow_abbrev=False)
    global_parser.add_argument("--project", "-p")
    global_parser.add_argument("--json", action="store_true")
    global_parser.add_argument("--allow-linked", action="store_true")
    global_parser.add_argument("--plugins", action="store_true")
    global_parser.add_argument("--max-pixels", type=int, default=40_000_000)
    global_parser.add_argument("--detail", choices=["brief", "compact", "full"], default="compact")
    global_parser.add_argument("--version", action="store_true")
    global_parser.add_argument("--runtime-info", action="store_true")
    options, tokens = global_parser.parse_known_args(argv)
    if options.runtime_info:
        return {"version": __version__, "python": sys.executable, "module": __file__,
                "managed_root": os.environ.get("VIXL_MANAGED_ROOT")}, options.json
    if options.version:
        return __version__, options.json
    if not tokens:
        from .plugins import hooks as plugin_hooks

        for opened in plugin_hooks("cli-open"):
            result = opened(options, Limits(max_pixels=options.max_pixels))
            if result is not None:
                return result, options.json and isinstance(result, dict)
        shell(options)
        return None, options.json
    if tokens[0] in ("--help", "-h", "help"):
        return DETAILED_HELP if "--full" in tokens else HELP, options.json
    from . import Project

    if options.plugins:
        from .plugins import enable_plugins

        enable_plugins()
    require(options.max_pixels > 0, "Pixel limit must be positive")
    limits = Limits(max_pixels=options.max_pixels)
    tokens = normalize(tokens) if tokens[0] != "text" else tokens
    cmd, args = tokens[0], tokens[1:]
    from .plugins import hooks as plugin_hooks

    for plugin_command in plugin_hooks("cli-command"):
        result = plugin_command(cmd, args, options, limits)
        if result is not None:
            return result, options.json and isinstance(result, dict)
    if cmd == "adapt-layout" and "--sizes" in args:
        from .adapt import adapt_copies
        from .interfaces import Session
        from .io_policy import export_file

        p = Parser(prog="vixl adapt-layout")
        p.add_argument("--sizes", nargs="+", required=True)
        p.add_argument("--directory", default=".")
        p.add_argument("--name", default="{name}-{size}")
        p.add_argument("--formats", nargs="+")
        p.add_argument("--options", help="Inline JSON, file, or - for stdin")
        p.add_argument("--overwrite", action="store_true")
        p.add_argument("--no-suites", dest="suites", action="store_false",
                       help="do not run the document's check suites on each copy")
        a = p.parse_args(args)
        session = Session(current_path(options.project), limits, workspace=Path.cwd())
        return adapt_copies(session, export_file, a.sizes, a.directory, a.name,
                            read_json(a.options) if a.options else None,
                            overwrite=a.overwrite, formats=a.formats, suites=a.suites), options.json
    if cmd in ("pack", "unpack"):
        from .project_folder import pack, unpack
        parser = Parser(prog="vixl " + cmd)
        parser.add_argument("source")
        parser.add_argument("output", nargs="?")
        parser.add_argument("--out")
        if cmd == "pack":
            parser.add_argument("--overwrite", action="store_true")
        args = parser.parse_args(args)
        require(not (args.output and args.out), "Choose a positional output or --out, not both", "usage_error")
        args.output = args.out or args.output
        require(args.output, "Provide --out FILE", "usage_error")
        return (pack(args.source, args.output, limits=limits, overwrite=args.overwrite) if cmd == "pack"
                else unpack(args.source, args.output, limits=limits)), options.json
    if cmd == "emoji":
        from .emoji_workflows import cli as emoji_cli
        return emoji_cli(args, options, limits), options.json
    if cmd == "workflow":
        from .workflows import cli
        return cli(args, options, limits), options.json
    if cmd == "check":
        from .plugins.workspace_qa.workspace_checks import cli as check_all_cli, wants_cli

        if wants_cli(args):
            report = check_all_cli(args, options, limits)
            return report, options.json and isinstance(report, dict)
    if cmd == "merge":
        from .plugins.imposition.imposition import cli as merge_cli
        return merge_cli(args, options, limits), options.json
    if cmd == "booklet":
        from .plugins.imposition.imposition import booklet_cli
        return booklet_cli(args, options, limits), options.json
    if cmd == "package":
        from .plugins.workspace_qa.package import cli as package_cli
        return package_cli(args, options, limits), options.json
    if cmd == "diff":
        from .image_diff import cli as diff_cli
        return diff_cli(args, limits), options.json
    if cmd == "check-file":
        from .feature_cli import check_file as check_file_cli
        return check_file_cli(args, limits), options.json
    if cmd == "compose":
        from .compose import cli as compose_cli
        return compose_cli(args, options, limits), options.json
    if cmd == "catalog":
        from .catalog import cli as catalog_cli
        return catalog_cli(args), options.json
    if cmd in ("open", "schema") and any(arg in ("--help", "-h") for arg in args):
        return command_help(cmd, args), options.json
    if cmd in ("commands", "shapes"):
        from .operations import OPERATION_TYPES
        from .design_schema import SHAPES
        from .constants import EFFECTS

        return (
            {"shapes": list(SHAPES)}
            if cmd == "shapes"
            else {
                "commands": sorted(
                    (
                        set(OPERATION_TYPES)
                        - {
                            "palette-apply",
                            "template-apply",
                            "font-register",
                            "effect-set",
                            "effect-disable",
                            "effect-enable",
                            "effect-remove",
                            "effect-move",
                            "preset-save",
                            "preset-apply",
                        }
                    )
                    | set(EFFECTS)
                    | {"filter"}
                    | {"workflow"}
                    | set(TOP_LEVEL_COMMANDS)
                )
            }
        ), options.json
    if "--help" not in args and "-h" not in args and (
        (cmd == "guide" and not guide_operation(args)) or cmd in ("looks", "capabilities", "house")
        or (cmd == "styles" and not (args and args[0] in ("apply", "check")))
    ):
        from .finishing_cli import standalone as finishing_standalone

        return finishing_standalone(cmd, args), options.json
    if cmd == "brand" and args and args[0] in ("import", "export"):
        from .workflows import brand_profile_cli

        return brand_profile_cli(args), options.json
    if cmd == "brand" and "--help" not in args and "-h" not in args:
        from .brand import cli as brand_cli

        return brand_cli(args), options.json
    # A roll preview reads the document --apply would use (its canvas and brand), so both pick
    # the same direction; without a document it rolls standalone.
    standalone_roll = cmd == "roll" and "--apply" not in args and not has_document(options.project)
    if cmd == "fonts" or standalone_roll or (cmd == "font" and args and args[0] in ("show", "pairings", "pairing", "principles", "system")):
        from .resource_cli import font_standalone

        return font_standalone(cmd, args), options.json
    if cmd == "objects":
        from .objects import catalog_command

        return catalog_command(args, workspace=Path.cwd()), options.json
    if (cmd == "object" and args[:1] == ["plan"] and not has_document(options.project)
            and "--help" not in args and "-h" not in args):
        return object_plan_command(None, args[1:])[0], options.json
    if cmd in ("color", "colors", "sizes", "layouts", "brushes", "easings", "organics") or (
        cmd == "layout" and (not args or args[0] in ("list", "show"))
    ):
        from .feature_cli import standalone as feature_standalone

        if cmd == "layout":
            from .layouts import catalog

            items = catalog()
            if len(args) == 2:
                require(args[1] in items["layouts"], f"Unknown layout {args[1]!r}; see vixl layout list")
                from .layouts import describe

                return {"name": args[1], **describe(args[1]), "options": items["options"]}, options.json
            return items, options.json
        return feature_standalone(cmd, args), options.json
    from .resource_cli import workspace_scope

    if workspace_scope(cmd, args) and "--help" not in args and "-h" not in args:
        from .resource_cli import project_command as resource_command

        return resource_command(None, cmd, args)[0], options.json
    if cmd in ("palette", "template", "guidance"):
        from .resource_cli import standalone

        result, needs_project = standalone(cmd, args, limits)
        if not needs_project:
            return result, options.json
    if cmd in ("providers", "models"):
        from .plugins.ai.models import discovery_command

        return discovery_command(cmd, args), options.json
    if cmd == "cache":
        from . import render_cache

        p = Parser(prog="vixl cache")
        p.add_argument("action", nargs="?", choices=["info", "clear"], default="info")
        a = p.parse_args(args)
        return (render_cache.clear() if a.action == "clear" else render_cache.info()), options.json
    if cmd in ("update", "updates"):
        from . import updater

        p = Parser(prog=f"vixl {cmd}")
        if cmd == "update":
            flags = p.add_mutually_exclusive_group()
            flags.add_argument("--check", action="store_true")
            flags.add_argument("--rollback", action="store_true")
        else:
            p.add_argument("action", nargs="?", choices=["on", "off", "status"], default="status")
        a = p.parse_args(args)
        try:
            root = updater.root_path()
            if cmd == "updates":
                return (
                    updater.status(root)
                    if a.action == "status"
                    else updater.preference(root, a.action == "on")
                ), options.json
            return (
                updater.rollback(root) if a.rollback else updater.update(root, check_only=a.check)
            ), options.json
        except updater.UpdateError as exc:
            raise VixlError("update_error", str(exc)) from exc
    if cmd == "new":
        p = Parser(prog="vixl new", description="SIZE is WIDTHxHEIGHT or a named size (vixl sizes). Without it the "
                   "purpose's size applies, else 1080x1080")
        p.add_argument("size", nargs="?")
        p.add_argument("--purpose", help="What the piece is for: social, poster, slides, print, logo, icon, favicon … "
                       "(picks the size when none is given, keeps marks transparent, weights the rolled defaults)")
        p.add_argument("--overwrite", action="store_true", help="Replace an existing document explicitly")
        p.add_argument("--background", help="Canvas colour (default: the rolled palette background; transparent "
                       "for logos, icons and favicons)")
        p.add_argument("--out", "-o", default=options.project,
                       help="The document to create (required; -p FILE also names it)")
        p.add_argument("--dpi", type=float)
        p.add_argument("--seed", type=int, help="Reproduce the design defaults of an earlier roll")
        p.add_argument("--variety", choices=["low", "medium", "high", "fixed"])
        p.add_argument("--house-style", choices=["on", "off"],
                       help="on (default) rolls a house-style direction; off rolls nothing: a white canvas "
                       "(transparent for marks), the workspace fonts else the bundled font, neutral layout defaults. "
                       "Default: house_style in .vixl/variety.json, else on")
        orientation = p.add_mutually_exclusive_group()
        orientation.add_argument("--landscape", dest="orientation", action="store_const", const="landscape")
        orientation.add_argument("--portrait", dest="orientation", action="store_const", const="portrait")
        p.add_argument("--bleed", nargs="?", const=True, type=float, help="Add standard bleed, or an amount in the size's unit")
        p.add_argument("--no-fonts", "--no-workspace-fonts", dest="workspace_fonts", action="store_false",
                       help="Embed no fonts at creation: neither the workspace default fonts (brand.json beside the "
                       "document) nor the rolled pairing")
        negative = next((arg for arg in args if re.fullmatch(r"-\d+(\.\d+)?[xX×]-?\d+(\.\d+)?", arg)), None)
        require(negative is None, f"Dimensions must be 1–16384 pixels; got {negative}", "resource_limit", field="size")
        a = p.parse_args(args)
        require(a.out, "Name the document to create: vixl new SIZE -o FILE.vixl", "usage_error", field="out")
        require(not Path(a.out).exists() or a.overwrite, "Project already exists; use --overwrite to replace it")
        require(not Path(a.out).is_dir(), "Output must be a file")
        named_size = a.size is not None and not re.fullmatch(r"\d+[xX×]\d+", a.size.strip())
        require(named_size or not (a.orientation or a.bleed), "orientation and bleed need a named size")
        width, height = dimensions(a.size) if a.size is not None and not named_size else (None, None)
        from .creation import create

        report = {}
        project = create(width, height, a.background, size=a.size if named_size else None, purpose=a.purpose,
                         dpi=a.dpi, orientation=a.orientation, bleed=a.bleed or False, seed=a.seed, variety=a.variety,
                         workspace=Path(a.out).resolve().parent, remember=True, workspace_fonts=a.workspace_fonts,
                         limits=limits, report=report, house_style=a.house_style)
        project.save(a.out, overwrite=a.overwrite)
        remember(a.out)
        return (
            project.inspect()
            if options.detail == "full"
            else {
                "path": str(project.path),
                "canvas": project.state["canvas"],
                "layers": len(project.state["layers"]),
                "head": project.head,
                "design_defaults": project.state["design_defaults"],
                **report,
            }
        ), options.json
    if cmd == "open":
        require(len(args) == 1, "Use open FILE")
        project = Project.load(args[0], limits=limits, allow_linked=options.allow_linked)
        remember(args[0])
        return (
            project.inspect()
            if options.detail == "full"
            else {
                "path": str(project.path),
                "canvas": project.state["canvas"],
                "layers": len(project.state["layers"]),
                "head": project.head,
            }
        ), options.json
    if cmd == "schema":
        from .schema import operation_schema
        if args == ["document"]:
            from .document_schema import document_schema
            return document_schema(), options.json
        if args == ["--all"]:
            return operation_schema(), options.json
        if not args:
            return schema_listing(), options.json
        schema = operation_schema()
        from .commands import close_matches
        from .normalize import _canonical_type

        variants = {v["properties"]["type"]["const"]: v
                    for v in schema["properties"]["operations"]["items"]["oneOf"]}
        names = [_canonical_type(name, set(variants)) for name in args]
        unknown = [name for name in names if name not in variants]
        if unknown:
            close = close_matches(unknown[0], variants)
            raise VixlError("invalid_operation", f"Unknown operation type {unknown[0]!r}"
                            + (f"; did you mean {' or '.join(close)}?" if close else "")
                            + " vixl schema lists every operation", field="type",
                            **({"suggestions": close} if close else {}))
        return {name: variants[name] for name in names}, options.json
    if cmd == "batch":
        return batch(args, limits, options.allow_linked), options.json
    if cmd == "convert-batch" or cmd == "convert" and args and not {"--grayscale", "--format"} & set(args):
        # Documents and saved tool calls from earlier releases (the conversion kit); `convert --grayscale` below
        # is the stdin image filter.
        from .convert.cli import convert as convert_documents, convert_batch

        return (convert_batch if cmd == "convert-batch" else convert_documents)(args), options.json
    if cmd == "convert":
        p = Parser(prog="vixl convert")
        p.add_argument("--grayscale", action="store_true")
        p.add_argument("--format", default="PNG")
        a = p.parse_args(args)
        from .assets import add_image, decode

        project = Project(1, 1, limits=limits)
        image = decode(sys.stdin.buffer.read(limits.max_asset_bytes + 1), limits)
        asset = add_image(project, image)
        project.apply(
            [
                {"type": "canvas", "width": image.width, "height": image.height},
                {"type": "add", "asset": asset},
            ]
        )
        if a.grayscale:
            project.apply({"type": "grayscale"})
        sys.stdout.buffer.write(project.export(format=a.format))
        return None, options.json
    if cmd == "render" and args and args[0].endswith(".vixl"):
        options.project = args.pop(0)
    if cmd == "validate" and args and args[0].endswith(".vixl"):
        options.project = args.pop(0)
    if cmd == "mcp":
        from .interfaces import mcp_server

        from .call_limits import from_arguments

        a = mcp_parser().parse_args(args)
        tls = service_setup(a)
        # Explicit workspaces can start empty. Existing --project configurations still work.
        path = current_path(options.project) if options.project or not a.workspace else None
        if not a.workspace and not options.project:
            from .interfaces import refuse_broad_workspace

            refuse_broad_workspace(Path(path).parent)  # the remembered document's folder, which nobody chose here
        workspace_shown = Path(a.workspace or Path(path).parent).resolve()
        print(f"vixl mcp: workspace {workspace_shown}", file=sys.stderr)
        server = mcp_server(path, limits, workspace=a.workspace, planner=a.planner, tools=a.tools,
                            require_document=a.require_document,
                            call_limits=from_arguments(a, network="mcp" if a.http else None),
                            allow_screen_capture=a.allow_screen_capture, local=not a.http)
        if a.http:
            from .interfaces import serve_mcp
            serve_mcp(server, a.host, a.port, os.environ.get(a.token_env), tls=tls)
        else:
            server.run()
        return None, options.json
    if cmd == "host":
        from .host import cli as host_cli

        return host_cli(args, limits), options.json
    if "--help" in args or "-h" in args:
        return command_help(cmd, args), options.json
    try:
        path = current_path(options.project)
    except VixlError as exc:
        close = typo_hint(cmd)
        if close:
            raise VixlError("unknown_command", f"Unknown command: {cmd}. Did you mean {' or '.join(close)}? "
                            "Run vixl --help.", suggestions=close) from exc
        raise
    if cmd in ("serve", "view"):
        from .interfaces import LOOPBACK, serve

        p = Parser(prog="vixl serve")
        p.add_argument("--host", default="127.0.0.1")
        p.add_argument("--port", type=int, default=8765)
        p.add_argument("--token-env", default="VIXL_API_TOKEN")
        service_arguments(p)
        from .call_limits import add_arguments, from_arguments

        add_arguments(p)
        a = p.parse_args(args)
        serve(path, a.host, a.port, os.environ.get(a.token_env), limits, open_browser=cmd == "view",
              call_limits=from_arguments(a, network=None if a.host in LOOPBACK else "rest"), tls=service_setup(a))
        return None, options.json
    with file_lock(str(path)):
        project = Project.load(path, limits=limits, allow_linked=options.allow_linked)
        project._workspace = Path.cwd()
        if cmd == "session":
            require(not args, "Use session --project FILE; send NDJSON requests on stdin")
            from .session import run
            run(project, detail=options.detail)
            return None, options.json
        result, changed = project_command(project, cmd, args, detail=options.detail)
        if changed:
            project.save()
    if isinstance(result, dict) and (changed or cmd in ("check", "render", "export")):
        result.setdefault("path", str(path))  # the document the command read or edited
    ambient_note(options.project, path, human_output(argv, sys.stderr))
    return result, options.json


class LocaleReport(str):
    """The Markdown text of ``vixl check --locales`` that still carries whether every locale passed (the exit code)."""

    passed = True


def locale_check(project, locales, strings, key_column, fmt, options, strict):
    """``vixl check --locales``: the report of the plugin that owns the locale axis (hook ``check-variants``)."""
    from .plugins import first

    request = {"locales": locales, **({"checks": options["checks"]} if options.get("checks") else {}),
               **({"format": "markdown"} if fmt == "markdown" else {})}
    if strings:
        request.update(strings=strings, key_column=key_column)
    report = first("check-variants", project, request)
    require(report is not None, "No plugin checks locales; the localization plugin is not available", field="locales")
    if strict and not report["passed"]:
        raise VixlError("design_check_failed", f"{sum(r['failing'] for r in report['results'].values())} locale "
                        f"finding(s) reach fail_on {report['fail_on']}", report=report)
    if fmt != "markdown" or "markdown" not in report:
        return report
    text = LocaleReport(report["markdown"].rstrip("\n"))
    text.passed = report["passed"]
    return text


def schema_listing():
    """``vixl schema`` without arguments: every operation by purpose with a one-line summary (the full JSON Schema
    is ``vixl schema --all``, about 900 KB)."""
    from .briefs import operations_index

    def line(summary):
        text = re.split(r"(?<=[.;:])\s|\s\(", summary, maxsplit=1)[0].rstrip(".;:")
        return text if len(text) <= 64 else text[:63].rsplit(" ", 1)[0] + "…"

    groups = {title: {name: line(text) for name, text in names.items()} if isinstance(names, dict) else names
              for title, names in operations_index().items()}
    return {"groups": groups, "count": sum(len(names) for names in groups.values()),
            "next": "vixl schema OPERATION… for fields, types and examples; vixl schema --all for the whole JSON "
                    "Schema; vixl schema document for the .vixl file format"}


def command_help(cmd, args):
    from . import Project

    manual = {
        "open": "open FILE",
        "schema": "schema [OPERATION…] | schema --all | schema document  (no argument: every operation by purpose "
                  "with a one-line summary; schema particles pivot: just those operations' fields, types and "
                  "descriptions, aliases accepted; --all: the whole operation-batch JSON Schema; "
                  "schema document: the JSON Schema of a .vixl file's project.json)",
        "canvas": "canvas resize WxH | size NAME [--landscape] [--bleed] | preset NAME | dpi N | background COLOR",
        "save": "save [FILE] [--prune-fonts]",
        "inspect": "inspect [LAYER] | inspect --object NAME|PATH|*",
        "status": "status",
        "session": "session --project FILE (NDJSON operations or command argv requests on stdin)",
        "describe": "describe [image]",
        "layers": "layers [--full] (list layers; long path data is abbreviated unless --full)",
        "effects": "effects [LAYER]",
        "manifest": "manifest",
        "dependencies": "dependencies",
        "reproduce": "reproduce [--reference PNG --tolerance N --max-fraction F] [--lock FILE] [--write-lock FILE] "
                     "[--export [FORMAT[:OPTION=VALUE,...] …]] [--frames N | --times T …] [--export-tolerance N] "
                     "[--export-visual] [--report]",
        "pixels": "pixels [LAYER]",
        "animation": "animation",
        "undo": "undo [COUNT]",
        "redo": "redo [COUNT]",
        "checkpoint": "checkpoint NAME",
        "branch": "branch NAME",
        "checkout": "checkout REF",
        "branches": "branches",
        "history": "history",
        "compact": "compact [--dry-run] [--keep-fonts] (drop undo history and embedded files the design does not use)",
        "transaction": "transaction begin|commit|rollback",
        "assert": "assert RULE",
        "each": "each layer [--name PATTERN] [--type TYPE] -- COMMAND",
        "serve": "serve [--host HOST] [--port PORT] [--token-env ENV] [--call-timeout S] [--max-megapixels N] "
                 "[--max-pages N] [--max-concurrent N]",
        "preset": "preset save|apply|show NAME [--set KEY=VALUE]",
        "fonts": "fonts [--category serif] [--role heading] [--mood elegant] [--query TEXT]",
        "view": "view [--host HOST] [--port PORT] [--token-env ENV] (serve and open live review)",
        "roll": "roll [--apply] [--set title=TEXT] [--for poster] [--mood playful] [--size NAME|WxH] [--seed N|random] [--variety low|medium|high|fixed] [--lock palette=sage] [--unfilled omit|blank]",
        "layout": "layout list | show NAME | preview NAME | apply NAME [--seed N|random] [--set title=TEXT] [--unfilled blank|omit] [--palette NAME] "
        "[--mode inherit|light|dark] [--predictable] [--type-scale golden] [--density airy|balanced|dense] [--align left|center|right] "
        "[--accent rule|bar|dot|block|outline|none] [--gap N|2u] [--prefix P] [--replace]",
        "timeline": "timeline (inspect) | timeline set [--duration 3s] [--fps 30] [--loop N] [--loop-mode seamless|off] [--close] [--clear]",
        "pages": "pages (list pages and masters of a multi-page document)",
        "styles": "styles [list [QUERY] | show NAME] | styles apply NAME [--palette] | styles check [NAME…]",
        "guide": "guide [--brief] [BRIEF|GUIDANCE]  (e.g. guide a mascot for a coffee brand; guide operations; guide "
                 "natural-motion; --brief prints only the first step, the operations and how to get the rest); "
                 "guide NAME x|y POSITION or guide NAME --kind KIND … adds a guide line",
        "capabilities": "capabilities [TOPIC]  (e.g. capabilities animation: operations with fields, workflows, gotchas, guidance)",
        "looks": "looks  (the finishing looks; apply with look LAYER NAME)",
        "house": "house [show [PURPOSE]]  (the house style: craft rules, tiered pools, variety levels; or one purpose's profile)",
        "brand": "brand validate|show [--preset NAME]  (check the workspace brand.json: missing roles, fonts and logos; or "
                 "summarize it) | brand init [--name N] [--palette P] [--pairing P] [--font ROLE=FILE] | brand pack "
                 "OUT.vixlbrand | brand install FILE.vixlbrand [--preset-only [--as NAME]] [--overwrite] | brand element "
                 "NAME --from FILE.vixl [--object GROUP] | brand import|export --design-profile FILE.json [--overwrite]",
        "guides": "guides (list guides and grids)",
        "links": "links (list the linked documents and their state: ok, stale, missing, cycle) | links impact "
                 "SOURCE.vixl [--group NAME | --glob GLOB …] [--apply] (check the documents that link to SOURCE)",
    }
    if cmd in manual:
        return "Usage: vixl " + manual[cmd]
    # Parsers handle --help before validation or execution, using a disposable document.
    return project_command(Project(1, 1), cmd, args)[0]


def object_plan_command(project, args):
    """``vixl object plan KIND [--height N] [--x X --y Y | --box X Y W H] [--name N] [--with KIND …] [--seed N]
    [--apply]``: the object-plan workflow (``object_plan.command``); ``(result, changed)``."""
    from .object_plan import VIEWS, command

    p = Parser(prog="vixl object plan", description="Scaffold an object of a kind as named placeholder parts "
               "(object-plan): prints the batch, or applies it to the document with --apply.")
    p.add_argument("kind")
    p.add_argument("--name")
    p.add_argument("--height", type=float)
    p.add_argument("--x", type=float)
    p.add_argument("--y", type=float)
    p.add_argument("--box", type=float, nargs=4, metavar=("X", "Y", "W", "H"))
    p.add_argument("--view", choices=list(VIEWS))
    p.add_argument("--with", dest="with_", action="append", metavar="KIND", help="nest a sub-object (repeatable)")
    p.add_argument("--seed", type=int)
    p.add_argument("--head-units", type=float)
    p.add_argument("--width-ratio", type=float)
    p.add_argument("--color")
    p.add_argument("--template", choices=["figure-plan"])
    p.add_argument("--illustration", choices=["house", "plain"],
                   help="plain leaves the bare scaffold (default: the house illustration finish in a house-style document)")
    p.add_argument("--apply", action="store_true", help="apply the batch to the document as one undo step")
    request = {key.rstrip("_"): value for key, value in vars(p.parse_args(args)).items()
               if value is not None and value is not False}
    return command(project, request)


def project_command(project, cmd, args, *, detail="compact"):
    from .validation import assert_rule, dependencies, validate

    if cmd == "object" and args[:1] == ["plan"]:
        return object_plan_command(project, args[1:])
    if cmd == "styles":
        from .finishing_cli import bound as styles_bound

        return styles_bound(project, args)
    if cmd == "roll":
        from .resource_cli import font_standalone
        return font_standalone(cmd, args, project), "--apply" in args
    if cmd == "import":
        from .imports import import_document
        p = Parser(prog="vixl import")
        p.add_argument("path", help="an .svg, .pdf or layered .psd document, an image file, or an https:// image URL")
        p.add_argument("--name")
        p.add_argument("--svg-mode", choices=["editable", "appearance", "auto"], default="editable")
        p.add_argument("--page", type=int, default=1)
        p.add_argument("--dpi", type=int, default=144)
        p.add_argument("--credit", help="attribution kept with an image, e.g. 'Photo: Ana Ruiz / Unsplash'")
        p.add_argument("--license", help="license or usage terms of an image, e.g. 'CC BY 4.0'")
        p.add_argument("--scale", type=float, help="image: place it at this multiple of its size")
        p.add_argument("--sampling", choices=["smooth", "nearest"], help="image: nearest keeps pixel art crisp "
                       "when enlarged (stored on the layer)")
        p.add_argument("--format", choices=["figma"], help="figma: PATH is a Figma file URL or key (or exported file "
                       "JSON); reads FIGMA_TOKEN, see docs/guides/images/figma.md")
        p.add_argument("--node", help="figma: import this node id (1:2) instead of the first page")
        p.add_argument("--rasterize-unsupported", action="store_true", help="figma: import a PNG render of nodes "
                       "that have no editable equivalent")
        p.add_argument("--font-map", action="append", metavar="SRC=NAME", help="pdf: use registered font NAME for the "
                       "PDF font family SRC ('Literata Bold=literata-700' for a style); repeatable")
        p.add_argument("--install-fonts", action=argparse.BooleanOptionalAction, default=None,
                       help="allow downloading from Google Fonts a font that neither the document nor the font cache "
                       "has (default: on for Vixl's own SVG, off for PDF)")
        a = p.parse_args(args)
        if a.format == "figma" or re.match(r"(?i)https://(www\.)?figma\.com/", a.path):
            source = Path(a.path).read_bytes() if Path(a.path).is_file() else a.path.encode()
            return import_document(project, source, "figma", a.name or "import", a.page, a.dpi, a.svg_mode,
                                   node_id=a.node, rasterize_unsupported=a.rasterize_unsupported), True
        is_url = re.match(r"(?i)[a-z][a-z0-9+.-]*://", a.path)
        if is_url or Path(a.path).suffix.lower() not in (".svg", ".pdf", ".psd"):
            from .image_import import import_image_from

            return import_image_from(project, url=a.path if is_url else None, path=None if is_url else a.path,
                                     name=a.name or "image", credit=a.credit, license=a.license, scale=a.scale,
                                     sampling=a.sampling), True
        require(a.credit is None and a.license is None, "--credit and --license apply to image imports",
                field="credit")
        # The command line is the user's own machine: Vixl's own SVG may fetch the fonts it names. Service callers
        # (REST, MCP, Host) and Python get no font download unless they ask.
        install = Path(a.path).suffix.lower() == ".svg" if a.install_fonts is None else a.install_fonts
        options = {"install_fonts": install}
        if a.font_map:
            mapped = [item.partition("=") for item in a.font_map]
            require(all(sep and key.strip() and value.strip() for key, sep, value in mapped),
                    "Use --font-map SRC=NAME, e.g. --font-map Literata=literata-400", field="font_map")
            options["font_map"] = {key.strip(): value.strip() for key, _, value in mapped}
        return import_document(project, read_bounded(a.path, project.limits.max_asset_bytes),
                               Path(a.path).suffix.lstrip(".").lower(), a.name or "import", a.page, a.dpi, a.svg_mode,
                               **options), True
    if cmd == "notes":
        from .review import notes
        p = Parser(prog="vixl notes")
        p.add_argument("action", choices=["list", "add", "resolve"], default="list", nargs="?")
        p.add_argument("value", nargs="?")
        a = p.parse_args(args)
        return notes(project.path, a.action, text=a.value, note_id=a.value), False
    if cmd in ("palette", "template", "guidance", "font"):
        from .resource_cli import project_command as resource_command

        return resource_command(project, cmd, args)
    from .feature_cli import project_feature

    feature = project_feature(project, cmd, args)
    if feature is not None:
        return feature
    if cmd in ("inspect", "status", "describe"):
        if cmd == "describe" and args == ["image"]:
            from .plugins.ai.ai import ai_command

            return ai_command(project, "ai", ["describe"])
        if args[:1] == ["--target"] or (args and args[0].startswith("--target=")):
            args = args[1:] if args[0] == "--target" else [args[0].split("=", 1)[1]]  # MCP spelling
        if cmd == "inspect" and (args[:1] == ["--object"] or (args and args[0].startswith("--object="))):
            from .objects import tree

            ref = args[1] if args[0] == "--object" and len(args) > 1 else args[0].split("=", 1)[-1]
            require(ref and ref != "--object", "Usage: vixl inspect --object NAME|PATH|*")
            return tree(project, ref), False
        require(len(args) <= 1, f"Usage: vixl {cmd} [LAYER] (or --target LAYER, or --object NAME)")
        return project.inspect(args[0] if args else None), False
    if cmd == "layers":
        require(args in ([], ["--full"]), "Use layers [--full]")
        layers = project.inspect()["layers"]
        return layers if args else [listing_layer(layer) for layer in layers], False
    if cmd == "effects":
        return deepcopy(project.layer(args[0] if args else None)["effects"]), False
    if cmd == "manifest":
        from .objects import tree

        objects = tree(project, "*")["objects"]
        return {
            "version": __version__,
            "canvas": project.state["canvas"],
            "layers": len(project.state["layers"]),
            "history_entries": len(project.nodes),
            "dependencies": dependencies(project),
            **({"objects": objects} if objects else {}),
        }, False
    if cmd in ("dependencies", "reproduce"):
        result = dependencies(project)
        if cmd == "reproduce":
            from .plugins.workspace_qa.reproduce import alias_notes, covers, read_lock, reproduce, write_lock

            p = Parser(prog="vixl reproduce", description="Render and report the reproduction level reached: "
                       "renderable, environment-matched (--lock) or reference-verified (--reference or --lock)")
            p.add_argument("--check", action="store_true", help="Render and report (the default)")
            p.add_argument("--reference", help="Approved reference image (PNG, ...) the render must match")
            p.add_argument("--tolerance", type=int, default=0, help="Channel change (0-254) a pixel may have and still match")
            p.add_argument("--max-fraction", type=float, default=0.0, help="Fraction of pixels allowed to differ (0-1)")
            p.add_argument("--lock", help="Verify against this render lockfile (.json): reports located drift")
            p.add_argument("--write-lock", help="Write a render lockfile (.json) for the document as it renders now")
            p.add_argument("--export", nargs="*", action="extend", metavar="FORMAT[:OPTION=VALUE,...]",
                           help="With --write-lock: record these exports (png, jpg:quality=80, mp4:fps=24) with their "
                           "byte and pixel hashes. With --lock: encode the locked exports again and compare them "
                           "(bytes for PNG, SVG and PDF, pixels within --export-tolerance for JPEG, WebP, GIF and video); "
                           "give formats to compare with those settings instead of the locked ones")
            p.add_argument("--frames", type=int, help="With --write-lock: timeline frames to lock (default 3 for an "
                           "animated document)")
            p.add_argument("--times", nargs="+", metavar="TIME", help="With --write-lock: timeline times to lock "
                           "(milliseconds, 1.5s, 50%% or a marker)")
            p.add_argument("--export-tolerance", type=int, help="How far a block average of a lossy export may move "
                           "(0-254, default 8) and still be visually equivalent")
            p.add_argument("--export-visual", action="store_true", help="Judge every export by its pixels, even those "
                           "of formats whose bytes should match")
            p.add_argument("--report", action="store_true", help="Print the compact manifest-ready summary")
            p.add_argument("--overwrite", action="store_true")
            a = p.parse_args(args)
            require(a.export is None or a.write_lock or a.lock, "--export records exports with --write-lock or "
                    "verifies them with --lock", "usage_error")
            require(not (a.export == [] and a.write_lock and not a.lock), "--write-lock --export needs the formats to "
                    "record, e.g. --export png jpg:quality=80", "usage_error")
            require((a.frames is None and a.times is None) or a.write_lock, "--frames and --times choose what "
                    "--write-lock records", "usage_error")
            if a.write_lock:
                written = write_lock(project, a.write_lock, overwrite=a.overwrite, exports=a.export or None,
                                     frames=a.frames, times=a.times, limits=project.limits)
                result["lock_written"] = a.write_lock
                result["lock_covers"] = covers(written)
            result.update(reproduce(project, reference=a.reference, tolerance=a.tolerance, max_fraction=a.max_fraction,
                                    locked=read_lock(a.lock) if a.lock else None, limits=project.limits,
                                    exports=a.export or None if a.lock else None,
                                    verify_exports=a.export is not None and bool(a.lock),
                                    export_tolerance=a.export_tolerance, export_visual=a.export_visual,
                                    report=a.report))
            if notes := alias_notes(a.export):
                result["normalized"] = notes
            result["note"] = (result.get("note", "") + " Remote model replay is not guaranteed.").strip()
            if not result["reproducible"]:
                raise VixlError("reproduction_failed", "; ".join(result["outcome"]["review_reasons"]), report=result)
        return result, False
    if cmd == "save":
        parser = Parser(prog="vixl save")
        parser.add_argument("path", nargs="?")
        parser.add_argument("--out")
        parser.add_argument("--prune-fonts", action="store_true",
                            help="Unregister fonts no revision draws and leave their files out (undo is kept)")
        a = parser.parse_args(args)
        require(not (a.path and a.out), "Choose a positional output or --out, not both", "usage_error")
        destination = a.out or a.path
        pruned = project.prune_fonts(dry_run=True) if a.prune_fonts else None
        if destination:
            require(
                not Path(destination).exists() or Path(destination).resolve() == project.path,
                "Destination already exists",
            )
            project.save(destination, prune_fonts=a.prune_fonts)
            remember(destination)
        else:
            project.save(prune_fonts=a.prune_fonts)
        if pruned is not None:
            pruned.pop("dry_run")
            return {"saved": str(project.path), "pruned": pruned}, False
        return {"saved": str(project.path)}, False
    if cmd == "export" and args and Path(next((x for x in args if not x.startswith("-")), "")).suffix.lower() in (
            ".gif", ".apng", ".mp4", ".webm"):
        # A motion format: the timeline (or the saved frames when there is no timeline), as vixl_export does.
        out = next(x for x in args if not x.startswith("-"))
        rest = [x for x in args if x != out]
        frames = (project.state.get("animation") or {}).get("frames")
        target = "export-animation" if frames and not project.state.get("timeline") else "export-timeline"
        return project_command(project, target, ["--out", out, *rest], detail=detail)
    if cmd in ("render", "export"):
        a = output_options(args, cmd)
        if a.dry_run:
            return project.export(a.out or a.path, dry_run=True, format=a.format,
                                  scale=float(a.scale.rstrip("x")), pages=a.pages, page=a.page,
                                  pdf_content=a.pdf_content), False
        strict = a.strict
        if a.strict:
            from .check_results import delivery

            delivery(project, {}, strict=True, check_status=a.check_status)
            a.strict = False
        if project.path is not None and getattr(project, "_disk_cache", None) is None:
            # A saved document's next export, in a new process, reads unchanged layers and frames back.
            from .render_cache import enable, user_cache_dir

            enable(project, user_cache_dir())
        destination = a.out or a.path
        require(not (cmd == "export" and a.out and a.path),
                "Choose a positional output or --out, not both", "usage_error")
        require(destination, "Provide output filename or --out FILE")
        require(destination == "-" or Path(destination).parent.is_dir(),
                f"Folder does not exist: {Path(destination).parent}", "not_found", field="path")
        require(destination == "-" or a.data or a.overwrite or not Path(destination).exists(),
                "Export output already exists; use --overwrite to replace it", "output_exists")
        require(
            destination == "-" or Path(destination).resolve() != project.path,
            "Cannot export over the project",
        )
        if destination != "-" and Path(destination).suffix.lower() == ".vixl":
            require(a.isolate, "A .vixl export writes a portable object document: pass --isolate OBJECT", field="path")
            from .objects import portable_bytes

            report = {}
            page = int(a.page) if a.page and a.page.isdigit() else a.page
            data = portable_bytes(project, {"isolate": a.isolate, "padding": a.padding, "page": page}, report)
            Path(destination).write_bytes(data)
            return {"output": destination, "bytes": len(data), **report}, False
        if destination != "-" and Path(destination).suffix.lower() == ".wav" and not a.data:
            from .audio import export_audio

            return export_audio(project, destination, overwrite=a.overwrite), False
        if a.data:
            require(a.svg_policy == "appearance", "Strict SVG policy requires SVG output")
            from .exports import render_data

            require(destination != "-", "Data rendering requires an output directory")
            require(a.format in (None, "PNG"), "Data rendering exports PNG files")
            return render_data(
                project,
                a.data,
                destination,
                variables=pairs(a.set),
                artboard=a.artboard,
                comp=a.comp,
                sampling=a.sampling,
                scale=float(a.scale.rstrip("x")),
                profile=a.profile,
                check=not a.no_check,
                strict=strict and not a.no_check,
            ), False
        page = int(a.page) if a.page and a.page.isdigit() else a.page
        from .forms import split_values

        values, variables = split_values(project, pairs(a.set))
        if values or a.show_fields:
            from .forms import with_values

            project = (with_values(project, values, complete=False) if values and not (a.fillable or a.fill_mode == "editable")
                       else project)
        placement = a.show_rulers is not None or a.show_bounds is not None
        if a.show_fields or a.show_guides or placement:
            require(destination != "-", "--show-fields, --show-guides, --show-rulers and --show-bounds write a file")
            image = project.render(variables, artboard=a.artboard, comp=a.comp, page=page).convert("RGBA")
            if a.show_guides:
                from .guides import draw_overlay

                draw_overlay(image, project)
            if a.show_fields:
                from .forms import draw_overlay as draw_fields
                from .render import view_page

                draw_fields(image, view_page(project, page))
            found = {}
            if placement:
                from .feedback import draw_coordinates
                from .render import view_page

                image, found = draw_coordinates(image, view_page(project, page), 1.0, (0, 0), a.show_rulers,
                                                None if a.show_bounds is None else (a.show_bounds or True))
            fmt = (a.format or Path(destination).suffix.lstrip(".") or "PNG").upper()
            require(fmt in ("PNG", "JPG", "JPEG", "WEBP"), "Overlays render PNG, JPEG or WebP")
            image.convert("RGB" if fmt in ("JPG", "JPEG") else "RGBA").save(destination, format="JPEG" if fmt == "JPG" else fmt)
            result = {"output": destination, **found}
            if a.show_guides:
                result["guides"] = len(project.state.get("guides", {}))
            if a.show_fields:
                from .forms import all_fields

                result["fields"] = len(all_fields(project))
            return result, False
        if page == "all":
            from .deck import contact_sheet

            require(destination != "-", "--page all writes a file")
            fmt = (a.format or Path(destination).suffix.lstrip(".") or "PNG").upper()
            require(fmt in ("PNG", "JPG", "JPEG", "WEBP"), "--page all renders a PNG, JPEG or WebP contact sheet")
            sheet = contact_sheet(project, width=round(480 * float(a.scale.rstrip("x"))), columns=a.columns)
            sheet.convert("RGB" if fmt in ("JPG", "JPEG") else "RGBA").save(destination, format="JPEG" if fmt == "JPG" else fmt)
            return {"output": destination, "pages": len(project.state["pages"]), "size": list(sheet.size)}, False
        from .pages import parse_pages

        fmt = (a.format or Path(destination).suffix.lstrip(".")).upper()
        if a.pages and fmt not in ("PDF", "PPTX") and not (fmt in ("HTML", "HTM") and a.presenter is not False):
            # Raster and SVG pages export as numbered files: carousel.png → carousel-01.png …
            from .pages import find_page, page_list

            require(destination != "-" and project.state.get("pages"), "--pages with an image format writes one "
                    "numbered file per page of a multi-page document", field="pages")
            records = (page_list(project, include_hidden=False) if a.pages == "all" else
                       [find_page(project.state, ref, "pages") for ref in parse_pages(a.pages)])
            target = Path(destination)
            outputs = []
            for number, record in enumerate(records, 1):
                path = target.with_name(f"{target.stem}-{number:02d}{target.suffix}")
                project.export(path, overwrite=a.overwrite, quality=a.quality, scale=float(a.scale.rstrip("x")), profile=a.profile,
                               variables=variables, format=a.format, background=a.background, sampling=a.sampling,
                               svg_policy=a.svg_policy, page=record["id"], **print_options(a, project.limits))
                outputs.append({"page": record["name"], "output": str(path)})
            return {"outputs": outputs}, False
        report = {}
        data = project.export(
            None if destination == "-" else destination,
            overwrite=a.overwrite,
            quality=a.quality,
            scale=float(a.scale.rstrip("x")),
            profile=a.profile,
            variables=variables,
            format=a.format,
            background=a.background,
            artboard=a.artboard,
            comp=a.comp,
            sampling=a.sampling,
            svg_policy=a.svg_policy,
            page=page,
            fillable=a.fillable,
            fill_mode=a.fill_mode,
            alpha=a.alpha,
            values=values if (a.fillable or a.fill_mode == "editable") else None,
            pages=None if a.pages == "all" else parse_pages(a.pages),
            pdf_content=a.pdf_content,
            tagged=a.tagged,
            psd_text=a.psd_text,
            **({"dielines": a.dielines} if a.dielines else {}),
            presenter=presenter_options(a),
            title=a.title,
            max_bytes=a.max_bytes,
            report=report, strict=a.strict, check_status=a.check_status,
            isolate=a.isolate,
            padding=a.padding,
            **print_options(a, project.limits),
        )
        if destination == "-":
            sys.stdout.buffer.write(data)
            return None, False
        result = {"output": destination, "bytes": len(data), **report}
        if (a.format or Path(destination).suffix.lstrip(".")).upper() == "SVG":
            import xml.etree.ElementTree as ET

            root = ET.fromstring(data)
            metadata = root.find("{*}metadata")
            fallbacks = json.loads(metadata.text)["vixl"].get("raster_fallbacks", []) if metadata is not None else []
            result["svg"] = {"vector_only": not bool(root.findall(".//{*}image")), "raster_fallbacks": fallbacks}
        return result, False
    if cmd == "spacing":
        p = Parser(prog="vixl spacing")
        p.add_argument("--targets", nargs="+")
        p.add_argument("--axis", choices=["horizontal", "vertical"], default="vertical")
        for key in ("around", "before", "after", "artboard", "comp"):
            p.add_argument("--" + key)
        p.add_argument("--expected", type=float)
        p.add_argument("--tolerance", type=float, default=1)
        p.add_argument("--check", action="store_true")
        options = vars(p.parse_args(args))
        check = options.pop("check")
        result = project.measure_spacing(**options)
        if check and not result["passed"]:
            raise VixlError("spacing_mismatch", "Requested spacing is inconsistent", measurement=result)
        return result, False
    if cmd == "check":
        p = Parser(prog="vixl check", epilog="CHECK is one of: " + ", ".join(check_names()))
        p.add_argument("--checks", nargs="+", choices=check_names(), metavar="CHECK",
                       help="run only these checks (listed below)")
        p.add_argument("--connect-tolerance", type=float, default=2,
                       help="connected and object checks: pixels of gap still counted as touching (default 2)")
        p.add_argument("--style", nargs="+", help="style checks: evaluate this style (or styles) instead of the document's tag")
        p.add_argument("--page", help="Check one page of a multi-page document (default: the active page)")
        p.add_argument("--pages", help="the pages to check, e.g. 1-3,5 or all (every page shown on export), each "
                                       "reported separately; with deck checks, the pages the deck review covers")
        p.add_argument("--artboards", nargs="+", metavar="ARTBOARD",
                       help="check each artboard (all, or names) in one report; findings name their artboard")
        p.add_argument("--comps", nargs="+", metavar="COMP", help="check with each layer comp (all, or names)")
        p.add_argument("--min-font", type=float, help="deck checks: smallest projected text in points (default 18)")
        p.add_argument("--max-words", type=int, help="deck checks: most words on one page (default 60)")
        p.add_argument("--include-hidden", action="store_true", help="also check pages hidden from export")
        p.add_argument("--sample", help="form checks: fill the fields with worst-case values (worst) or each row of a CSV")
        p.add_argument("--ink-limit", type=float, default=300)
        p.add_argument("--min-ppi", type=float, default=200)
        p.add_argument("--targets", nargs="+")
        p.add_argument("--safe-area", help="Inset from every edge: pixels or a percentage such as 5%%")
        p.add_argument(
            "--avoid", nargs=4, action="append", metavar=("X", "Y", "W", "H"), help="Reserved zone"
        )
        p.add_argument("--thumbnail-width", default="auto", type=lambda v: v if v == "auto" else None if v in ("off", "none", "null") else int(v),
                       help="judge text at this thumbnail width (default 320; 'off' disables; print sizes judge printed points instead)")
        p.add_argument("--min-thumbnail-text", type=float, default=10)
        p.add_argument("--min-contrast", type=float)
        for key in ("artboard", "comp"):
            p.add_argument("--" + key)
        p.add_argument("--strict", action="store_true", help="Exit with an error when any check fails")
        p.add_argument("--repair", nargs="*", choices=["fit-text", "contrast-ink", "safe-area-nudge"],
                       help="First apply the built-in repair for each fix finding it resolves (all kinds, or the named "
                            "ones), saved as one undoable step")
        p.add_argument("--offset", type=int, default=0, help="First finding to list")
        p.add_argument("--limit", type=int, help="Findings to list (passed and the counts still cover all)")
        p.add_argument("--profile", help="check profile (draft, review, final or one from .vixl-checks.json): its "
                       "checks, suites and fail_on decide passed")
        p.add_argument("--suite", dest="suites", action="append", help="Run a named library suite (repeatable), all or none")
        p.add_argument("--no-waivers", dest="waivers", action="store_false",
                       help="report every finding as if the document had no waivers")
        p.add_argument("--locales", help="check each locale (all, or codes such as de,ja) on a candidate copy and "
                       "report a locale x finding matrix (localization plugin)")
        p.add_argument("--strings", help="with --locales: a strings CSV (a key column and one column per locale)")
        p.add_argument("--key-column", default="key", help="with --strings: the key column (default key)")
        p.add_argument("--format", choices=["json", "markdown"], help="with --locales: print the report as json "
                       "(the default) or a markdown matrix")
        options = vars(p.parse_args(args))
        strict = options.pop("strict")
        locales, strings, key_column, fmt = (options.pop(key) for key in ("locales", "strings", "key_column", "format"))
        if locales is not None:
            return locale_check(project, locales, strings, key_column, fmt, options, strict), False
        require(strings is None and fmt is None, "--strings and --format go with --locales", "usage_error")
        if options["repair"] is not None:
            options["repair"] = options["repair"] or True
        from .deck import DECK_CHECKS
        from .pages import parse_pages

        pages, hidden = options.pop("pages"), options.pop("include_hidden")
        deck_run = bool(set(options["checks"] or ()) & {"deck", *DECK_CHECKS})
        deck = {"pages": parse_pages(pages) if deck_run else None, "min_font": options.pop("min_font"),
                "max_words": options.pop("max_words"), "include_hidden": (hidden or None) if deck_run else None}
        options["deck"] = {k: v for k, v in deck.items() if v is not None} or None
        # Coverage: every listed artboard, page and comp in one report.
        for key in ("artboards", "comps"):
            if options[key] == ["all"]:
                options[key] = "all"
        if pages and not deck_run:
            options["pages"] = "all" if pages == "all" else parse_pages(pages)
            options["include_hidden"] = hidden
        if options["page"] and options["page"].isdigit():
            options["page"] = int(options["page"])

        def number(value):
            return value if value.endswith("%") else float(value)

        if options["safe_area"] is not None:
            options["safe_area"] = number(options["safe_area"])
        options["avoid"] = [[number(v) for v in zone] for zone in options["avoid"] or []]
        if options.get("suites") in (["all"], ["none"]):
            options["suites"] = options["suites"][0]
        result = project.check(**options)
        if strict and not result["passed"]:
            profile = result.get("profile")
            raise VixlError("design_check_failed", f"{len(profile['failing'])} finding(s) fail the {profile['name']} "
                            f"profile (fail_on {profile['fail_on']})" if profile else f"{result['errors']} design error(s)",
                            report=result)
        return result, bool(result.get("repairs", {}).get("operations"))
    if cmd == "pixels":
        require(len(args) <= 1, "Use pixels [LAYER]")
        return project.inspect_pixels(args[0] if args else None), False
    if cmd == "animation":
        require(not args, "Use animation to inspect frames")
        return project.inspect_animation(), False
    if cmd == "export-animation":
        p = Parser(prog="vixl export-animation")
        p.add_argument("--dry-run", action="store_true")
        p.add_argument("--out", required=True)
        p.add_argument("--overwrite", action="store_true")
        p.add_argument("--format", choices=["gif", "apng", "webp", "mp4", "webm", "sheet"])
        p.add_argument("--animation", help="Export this named animation instead of every saved frame")
        p.add_argument("--scale", type=float, default=1.0, help="Integer 1–32 with nearest sampling; 0.05–32 with smooth")
        p.add_argument("--sampling", choices=["nearest", "smooth"], default="nearest")
        p.add_argument("--colors", type=int, default=256, help="GIF palette size 2–256")
        p.add_argument("--dither", choices=["auto", "none", "ordered", "floyd"], default="auto", help="GIF dithering (shared palette)")
        p.add_argument("--max-bytes", type=int, help="Soft size target: warn when the file is larger")
        p.add_argument("--quality", type=int, default=90, help="WebP (smooth) and MP4/WebM quality 1–100")
        p.add_argument("--columns", type=int)
        p.add_argument("--metadata", choices=["neutral", "aseprite"], help="sheet of a document with a sprite-sheet "
                       "grid: the JSON beside the PNG as named clips (default) or Aseprite's frames and frameTags")
        a = p.parse_args(args)
        scale = int(a.scale) if a.scale.is_integer() else a.scale
        return project.export_animation(a.out, dry_run=a.dry_run, format=a.format, scale=scale, columns=a.columns, sampling=a.sampling, colors=a.colors, animation=a.animation, quality=a.quality, overwrite=a.overwrite, dither=a.dither, max_bytes=a.max_bytes, **({"metadata": a.metadata} if a.metadata else {})), False
    if cmd == "export-screens":
        from .exports import export_screens

        p = Parser(prog="vixl export-screens")
        p.add_argument("--out", required=True)
        p.add_argument("--scales", nargs="+", default=["1", "2"])
        p.add_argument("--artboards", nargs="+")
        p.add_argument("--comp")
        p.add_argument("--set", action="append")
        a = p.parse_args(args)
        return export_screens(
            project,
            a.out,
            scales=[float(s.rstrip("x")) for s in a.scales],
            boards=a.artboards,
            comp=a.comp,
            variables=pairs(a.set),
        ), False
    if cmd in ("info", "sample", "histogram"):
        from .measure import measure

        p = Parser(prog=f"vixl {cmd}")
        if cmd == "sample":
            p.add_argument("point", nargs=2, type=int)
        p.add_argument("--region", nargs=4, type=int)
        p.add_argument("--foreground")
        p.add_argument("--target")
        p.add_argument("--artboard")
        p.add_argument("--comp")
        p.add_argument("--background", default="white")
        return measure(project, **vars(p.parse_args(args))), False
    if cmd in ("apply", "run"):
        p = Parser(prog=f"vixl {cmd}")
        p.add_argument("file")
        p.add_argument("--dry-run", action="store_true")
        p.add_argument("--check", nargs="*", metavar="CHECK",
                       help="also check the result (default checks, or these): fix findings and those on touched layers")
        p.add_argument("--preview", metavar="PNG", help="also write a small preview of the result to this PNG file")
        p.add_argument("--preview-width", type=int, default=512)
        p.add_argument("--isolate", nargs="+", metavar="LAYER", help="preview only these layers, zoomed to their ink")
        p.add_argument("--suites", nargs="*", metavar="SUITE",
                       help="also run the attached check suites (all, or these) and report rules that did not pass")
        a = p.parse_args(args)
        ops = read_json(a.file) if cmd == "apply" else compile_script(a.file)
        from .checks import apply_reviewed

        check = None if a.check is None else (a.check or True)
        preview = {"max_width": a.preview_width, **({"isolate": a.isolate} if a.isolate else {})}
        suites = None if a.suites is None else (a.suites or True)
        from .steps import is_step

        batch = ops if isinstance(ops, list) else ops.get("operations", [ops]) if isinstance(ops, dict) else ops
        if isinstance(batch, list) and any(is_step(op) for op in batch):
            # Session steps (font-pair, import-image, roll …) run in the same all-or-nothing batch, as over MCP;
            # their paths are read from the current directory.
            from .interfaces import Session

            result, image = Session(workspace=Path.cwd()).apply_steps_to(
                project, batch, a.dry_run, detail, check=check, preview=preview if a.preview else None, suites=suites)
        else:
            result, image = apply_reviewed(project, ops, dry_run=a.dry_run, detail=detail, check=check,
                                           preview=preview if a.preview else None, suites=suites)
        from .critique import take_previews

        crops = take_previews(result)
        if image is not None:
            Path(a.preview).write_bytes(image)
            result["preview"] = a.preview
            base = Path(a.preview)
            for number, (entry, png) in enumerate(zip(result.get("check", {}).get("regions", []), crops), start=1):
                path = base.with_name(f"{base.stem}-region{number}{base.suffix}")
                path.write_bytes(png)
                entry["preview"] = str(path)
        return result, not a.dry_run
    if cmd == "each":
        import fnmatch

        require("--" in args, "Use each layer [--name PATTERN] [--type TYPE] -- COMMAND")
        split = args.index("--")
        p = Parser(prog="vixl each")
        p.add_argument("kind", choices=["layer"])
        p.add_argument("--name", default="*")
        p.add_argument("--type")
        a = p.parse_args(args[:split])
        base = compile_command(args[split + 1 :])
        ops = [
            {**deepcopy(base), "target": layer["id"]}
            for layer in project.state["layers"]
            if fnmatch.fnmatchcase(layer["name"], a.name)
            and (not a.type or layer["type"] == {"image": "raster"}.get(a.type, a.type))
        ]
        return project.apply(ops, detail=detail) if ops else {"operations": 0}, bool(ops)
    if cmd in ("undo", "redo"):
        require(len(args) <= 1, "Expected optional count")
        require(not args or args[0].isdigit(), f"{cmd} takes a whole number of steps; got {args[0] if args else ''!r}",
                field="count")
        requested = int(args[0]) if args else 1
        done = getattr(project, cmd)(requested)
        result = project.inspect()
        if done < requested:
            result["notes"] = [*result.get("notes", []), f"{cmd} {requested}: only {done} step(s) were available"]
        return {cmd: done, **result}, True
    if cmd in ("checkpoint", "branch", "checkout"):
        require(len(args) == 1, "Expected a history name")
        getattr(project, cmd)(args[0])
        return {"head": project.head, "branch": project.current_branch}, True
    if cmd == "branches":
        return {
            "branches": project.branches,
            "checkpoints": project.checkpoints,
            "current": project.current_branch,
        }, False
    if cmd == "compact":
        p = Parser(prog="vixl compact", description="Drop all undo history, branches and checkpoints, and the embedded "
                   "files the current design does not use. The design itself does not change.")
        p.add_argument("--dry-run", action="store_true", help="Report what would be dropped")
        p.add_argument("--keep-fonts", action="store_true", help="Keep registered fonts no text, role or fallback uses")
        a = p.parse_args(args)
        return project.compact(fonts=not a.keep_fonts, dry_run=a.dry_run), not a.dry_run
    if cmd == "history":
        return [
            {k: v for k, v in node.items() if k not in ("state", "delta")} for node in project.nodes.values()
        ], False
    if cmd == "transaction":
        require(
            len(args) == 1 and args[0] in ("begin", "commit", "rollback"),
            "Use transaction begin|commit|rollback",
        )
        getattr(project, args[0])()
        return {"transaction": args[0], "success": True}, True
    if cmd == "compare":
        from PIL import Image

        p = Parser(prog="vixl compare")
        p.add_argument("left")
        p.add_argument("right")
        p.add_argument("--out", required=True)
        p.add_argument("--isolate", nargs="+", metavar="LAYER", help="compare only these layers, cropped to their ink")
        a = p.parse_args(args)
        left, right = project.clone(), project.clone()
        left.checkout(left.resolve_ref(a.left))
        right.checkout(right.resolve_ref(a.right))
        if a.isolate:
            from .proxy import isolated_pair

            *views, (x, y, w, h) = isolated_pair(left, right, a.isolate)
            li, ri = (view.render().crop((x, y, x + w, y + h)) for view in views)
        else:
            li, ri = left.render(), right.render()
        project.limits.size(li.width + ri.width, max(li.height, ri.height))
        canvas = Image.new("RGBA", (li.width + ri.width, max(li.height, ri.height)))
        canvas.paste(li, (0, 0))
        canvas.paste(ri, (li.width, 0))
        require(Path(a.out).resolve() != project.path, "Cannot overwrite project")
        canvas.save(a.out)
        return {"output": a.out, "left": left.inspect(), "right": right.inspect()}, False
    if cmd == "assert":
        rule = " ".join(args)
        require(assert_rule(project, rule), f"Assertion failed: {rule}", "assertion_failed")
        return {"passed": True, "rule": rule}, False
    if cmd == "validate":
        p = Parser(prog="vixl validate")
        p.add_argument("profile", nargs="?")
        p.add_argument(
            "--rules",
            action="append",
            help="A JSON file holding a list of rules, or one rule such as 'text.title.font-size >= 120' (repeatable)",
        )
        a = p.parse_args(args)
        rules = None
        for value in a.rules or []:
            # A value naming a .json file (or an existing file) is a rules file; anything else is one rule.
            inline = not value.endswith(".json") and not Path(value).is_file()
            loaded = [value] if inline else read_json(value)
            require(isinstance(loaded, list), "A rules file must hold a JSON list of rules")
            rules = (rules or []) + loaded
        result = validate(project, a.profile, rules)
        if not result["valid"]:
            raise VixlError("validation_failed", "Project validation failed", **result)
        return result, False
    if cmd == "preset" and args and args[0] == "show":
        require(len(args) == 2 and args[1] in project.state["presets"], "Preset not found")
        return project.state["presets"][args[1]], False
    if cmd in ("ai", "ask", "generate", "detect", "ocr", "OCR") or (
        cmd == "select" and args and args[0] == "object"
    ):
        from .plugins.ai.ai import ai_command

        return ai_command(project, cmd, args, detail=detail)
    return project.apply(compile_command([cmd, *args]), detail=detail), True


def batch(args, limits, allow_linked):
    from . import Project

    p = Parser(prog="vixl batch")
    p.add_argument("inputs", nargs="+")
    p.add_argument("--run", required=True)
    p.add_argument("--output", required=True)
    p.add_argument("--format", choices=["png", "jpg", "webp", "tiff"], default="png")
    a = p.parse_args(args)
    paths = sorted({str(Path(f).resolve()) for pattern in a.inputs for f in glob.glob(pattern)})
    require(paths, "No batch inputs matched")
    require(len(paths) <= 10000, "Too many batch inputs")
    out = Path(a.output).resolve()
    out.mkdir(parents=True, exist_ok=True)
    destinations = [out / (Path(f).stem + "." + a.format) for f in paths]
    require(len(set(destinations)) == len(paths), "Input names collide in output folder")
    require(not any(d.exists() for d in destinations), "Batch output already exists; choose an empty folder")
    ops = compile_script(a.run)
    results = []
    for path, dest in zip(paths, destinations):
        try:
            from .assets import decode

            image = decode(read_bounded(path, limits.max_asset_bytes), limits)
            project = Project(*image.size, limits=limits)
            project.allow_linked = allow_linked
            project.apply({"type": "add", "path": path})
            project.apply(ops)
            project.export(dest)
            results.append({"input": path, "output": str(dest), "success": True})
        except (VixlError, OSError) as exc:
            results.append({"input": path, "success": False, "error": str(exc)})
    if not all(r["success"] for r in results):
        raise VixlError("batch_failed", "Some batch items failed", results=results)
    return results


def shell(options):
    try:
        import readline  # noqa: F401
    except ImportError:
        pass
    print(f"Vixl {__version__} · type start for the workspace page, help, exit, or a command")
    while True:
        try:
            line = input("vixl > ").strip()
            if line in ("exit", "quit"):
                break
            if not line:
                continue
            if line == "help":
                print(HELP)
                continue
            prefix = ["--project", options.project] if options.project else []
            if options.allow_linked:
                prefix.append("--allow-linked")
            words = [*prefix, *shlex.split(line)]
            result, machine = dispatch(words)
            emit(result, machine, command_of(words), human_output(words, sys.stdout))
        except EOFError:
            break
        except KeyboardInterrupt:
            print()
        except (VixlError, OSError, ValueError) as exc:
            print(f"ERROR: {for_surface(str(friendly(exc)), 'cli')}", file=sys.stderr)


def check_names():
    """Every check the engine runs, from its own registries, so the CLI never falls behind them."""
    from .checks import CHECKS, OPTIONAL_CHECKS
    from .deck import DECK_CHECKS

    return list(dict.fromkeys([*CHECKS, *OPTIONAL_CHECKS, "deck", *DECK_CHECKS]))


def main(argv=None):
    # Frozen Python ignores PYTHONIOENCODING. Configure text output explicitly;
    # this does not change binary PNG/SVG/MCP writes through .buffer.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="backslashreplace")
    argv = list(sys.argv[1:] if argv is None else argv)
    try:
        from . import profiling

        with profiling.profile(force=False) as run:
            result, machine = dispatch(argv)
        if run is not None and not profiling.attach(result, run):
            # A result that is not a JSON object (an image on stdout, plain text) keeps stdout as it was.
            print(json.dumps({"render_profile": run.report()}), file=sys.stderr)
        emit(result, machine, command_of(argv), human_output(argv, sys.stdout))
        if getattr(result, "passed", None) is False:  # a formatted vixl check --all or --locales report
            return 1
        if ("workflow" in argv or "check-file" in argv or ("check" in argv and ("--all" in argv or "--group" in argv)) or "emoji" in argv) and isinstance(result, dict):
            if result.get("passed") is False or result.get("success") is False or result.get("status") in ("failed", "needs_review", "cancelled"):
                return 1
        if "check" in argv and any(a.split("=")[0] == "--locales" for a in argv) and isinstance(result, dict) and result.get("check") == "locales":
            if result.get("passed") is False:
                return 1
        return 0
    except BrokenPipeError:
        # The reader (head, less) closed the pipe: stop quietly, as other command-line tools do.
        try:
            sys.stdout = open(os.devnull, "w")
        except OSError:
            pass
        return 0
    except (VixlError, OSError, ValueError, TimeoutError, MemoryError) as exc:
        payload = for_surface(friendly(exc).as_dict(), "cli")
        print(json.dumps(payload) if wants_json(argv) else error_line(payload, human_output(argv, sys.stderr)),
              file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("Interrupted", file=sys.stderr)
        return 130


if __name__ == "__main__":
    sys.exit(main())

"""Human command syntax compiles into canonical operation dictionaries."""

import argparse
import difflib
import json
import re
import shlex
import sys
from pathlib import Path

from .errors import VixlError, require
from .constants import ARTISTIC_DEFAULTS, EFFECTS


# Top-level CLI commands besides the operation shorthand (``vixl commands`` lists both; typos are matched against both).
TOP_LEVEL_COMMANDS = tuple(
    "pack unpack new session open save status inspect describe layers effects manifest dependencies reproduce schema "
    "check batch convert convert-batch render export export-screens export-animation spacing pixels animation info "
    "sample histogram apply run each undo redo checkpoint branch checkout branches history transaction compare assert "
    "validate preset ai ask generate detect ocr serve view host notes import mcp update updates cache commands shapes "
    "palette template guidance font fonts roll providers models color sizes layout layouts brushes organics easings "
    "timeline export-timeline timeline-sheet export-icons pages guides links merge booklet styles looks guide diff compose "
    "house brand emoji capabilities catalog objects compact link-set package check-file approve lyrics guides-import "
    "guide-set-save".split()
)


def close_matches(word, candidates, count=3):
    return difflib.get_close_matches(str(word), sorted(set(candidates)), count, 0.6)


class Parser(argparse.ArgumentParser):
    def __init__(self, *args, **kwargs):
        if sys.version_info >= (3, 14):
            kwargs.setdefault("suggest_on_error", True)
        super().__init__(*args, **kwargs)

    def add_argument(self, *args, **kwargs):
        if "--out" in args or "--output" in args:
            # Keep destinations stable for existing command implementations.
            kwargs.setdefault("dest", "out" if "--out" in args else "output")
            args = tuple(dict.fromkeys(("--out", "-o", *args)))
        action = super().add_argument(*args, **kwargs)
        if sys.version_info < (3, 14) and isinstance(action.help, str):
            # Python 3.14 refuses a help string that does not expand (a bare "%"); refuse it on older versions too.
            try:
                action.help % dict(vars(action), prog=self.prog)
            except (KeyError, TypeError, ValueError) as exc:
                raise ValueError("badly formed help string") from exc
        return action

    def parse_known_args(self, args=None, namespace=None):
        if args is not None and "--output" in self._option_string_actions:
            from .normalize import note_cli_output

            note_cli_output(args)
        return super().parse_known_args(args, namespace)

    def error(self, message):
        suggestions = []
        if message.startswith("unrecognized arguments:"):
            flags = [token.split("=", 1)[0] for token in message.split(":", 1)[1].split() if token.startswith("--")]
            options = [option for option in self._option_string_actions if option.startswith("--")]
            suggestions = list(dict.fromkeys(match for flag in flags for match in close_matches(flag, options)))
            if suggestions:
                message += f" (did you mean {' or '.join(suggestions)}?)"
        raise VixlError("usage_error", message, **({"suggestions": suggestions} if suggestions else {}))


def dimensions(value):
    match = re.fullmatch(r"(\d+)[xX×](\d+)", value.strip())
    require(match, "Size must look like 1920x1080", "usage_error")
    return tuple(map(int, match.groups()))


def pairs(values):
    result = {}
    for value in values or []:
        require("=" in value, "Expected KEY=VALUE", "usage_error")
        key, val = value.split("=", 1)
        result[key] = val
    return result


def spacing(value):
    """Pixels, or a spacing-unit expression such as 2u (half the body size per unit)."""
    if re.fullmatch(r"\d+(?:\.\d+)?u", value.strip()):
        return value.strip()
    try:
        return float(value)
    except ValueError:
        raise VixlError("usage_error", f"Spacing must be pixels or units such as 2u, not {value!r}") from None


def number_or_center(value):
    from .normalize import PERCENT

    return value if value == "center" or PERCENT.match(value) else float(value)


def normalize(tokens):
    tokens = list(tokens)
    require(tokens, "Expected a command")
    if tokens[0] == "layer":
        tokens.pop(0)
    if tokens[0] == "selection":
        tokens[0] = "select"
    tokens[0] = {"rm": "remove", "mv": "move", "ls": "layers", "center": "align"}.get(tokens[0], tokens[0])
    if tokens[0] == "text":
        if len(tokens) > 1 and tokens[1] == "add":
            tokens.pop(1)
        elif tokens[1:2] not in (["-h"], ["--help"]):
            tokens[0] = "text-set"
    return tokens


def compile_command(tokens):
    tokens = normalize(shlex.split(tokens, comments=True) if isinstance(tokens, str) else tokens)
    cmd, args = tokens[0], tokens[1:]
    from .authoring import compile_command as compile_authoring
    authoring = compile_authoring(cmd, args)
    if authoring is not None:
        return authoring
    from .objects import compile_command as compile_objects
    declared = compile_objects(cmd, args)
    if declared is not None:
        return declared
    from .accessibility import compile_command as compile_accessibility
    accessible = compile_accessibility(cmd, args)
    if accessible is not None:
        return accessible
    from .merging import compile_command as compile_merge
    merged = compile_merge(cmd, args)
    if merged is not None:
        return merged
    from .stacks import compile_command as compile_stack
    stack = compile_stack(cmd, args)
    if stack is not None:
        return stack
    from .finishing import compile_command as compile_finishing
    finishing = compile_finishing(cmd, args)
    if finishing is not None:
        return finishing
    from .richtext import compile_command as compile_rich
    rich = compile_rich(cmd, args)
    if rich is not None:
        return rich
    from .plugins import compile_command as compile_plugin
    plugin = compile_plugin(cmd, args)
    if plugin is not None:
        return plugin
    from .textflow import compile_command as compile_flow
    flow = compile_flow(cmd, args)
    if flow is not None:
        return flow
    from .forms import compile_command as compile_forms
    form = compile_forms(cmd, args)
    if form is not None:
        return form
    from .links import compile_command as compile_links
    linked = compile_links(cmd, args)
    if linked is not None:
        return linked
    from .pages import compile_command as compile_pages
    paged = compile_pages(cmd, args)
    if paged is not None:
        return paged
    from .guides import compile_command as compile_guides
    guided = compile_guides(cmd, args)
    if guided is not None:
        return guided
    from .path_split import compile_command as compile_split
    split = compile_split(cmd, args)
    if split is not None:
        return split
    from .diecut import compile_command as compile_diecut
    diecut = compile_diecut(cmd, args)
    if diecut is not None:
        return diecut
    from .irregular import compile_command as compile_irregular
    irregular = compile_irregular(cmd, args)
    if irregular is not None:
        return irregular
    from .automation import compile_command as compile_automation
    automation = compile_automation(cmd, args)
    if automation is not None:
        return automation
    from .selectors import compile_command as compile_selectors
    selector = compile_selectors(cmd, args)
    if selector is not None:
        return selector
    from .pixel_schema import compile_pixel

    pixel = compile_pixel(cmd, args)
    if pixel is not None:
        return pixel
    from .feature_cli import compile_feature

    feature = compile_feature(cmd, args)
    if feature is not None:
        return feature
    from .design_cli import compile_design

    design = compile_design(cmd, args)
    if design is not None:
        return design
    p = Parser(
        prog="vixl text add" if cmd == "text" else f"vixl {cmd}",
        epilog="Edit existing text with: vixl text [TARGET] --text ... --font ... (same as vixl text-set)"
        if cmd == "text" else None,
    )
    op = {"type": cmd}
    if cmd in ("pen", "container-place", "container-swap", "container-reflow", "shape-place", "palette-define"):
        if cmd == "palette-define":
            p.add_argument("name")
            p.add_argument("colors", type=json.loads, help='JSON colors, e.g. ["black", "white"]')
        elif cmd == "container-reflow":
            p.add_argument("target")
        elif cmd == "pen":
            p.add_argument("--name")
            p.add_argument("--target")
            group = p.add_mutually_exclusive_group(required=True)
            group.add_argument("--nodes", type=json.loads,
                               help='JSON anchors [{"point": [x, y], "in": [x, y], "out": [x, y]}]; in and out are '
                                    "handle positions in the same coordinates as point, not offsets from it")
            group.add_argument("--points", type=json.loads, help="JSON freehand points [[x, y], ...]")
            p.add_argument("--closed", action="store_true")
            p.add_argument("--no-smooth", dest="smooth", action="store_false")
            p.add_argument("--tension", type=float)
            p.add_argument("--corners", type=json.loads)
            p.add_argument("--stroke-width", type=float)
            p.add_argument("--trim-start", type=float, help="Draw the stroke from this percent of its length (animatable)")
            p.add_argument("--trim-end", type=float, help="Draw the stroke up to this percent of its length (animatable)")
            p.add_argument("--line-cap", choices=["butt", "round", "square"])
            p.add_argument("--opacity", type=lambda v: v if v.endswith("%") else float(v), help="0-1 or a percentage")
            p.add_argument("--rotation", type=float, help="degrees clockwise")
        else:
            p.add_argument("resource")
            p.add_argument("--target", required=cmd == "container-swap")
            p.add_argument("--name", required=cmd != "container-swap")
            if cmd != "shape-place":
                p.add_argument("--variables", type=json.loads)
        if cmd in ("pen", "shape-place"):
            p.add_argument("--width", type=int)
            p.add_argument("--height", type=int)
            p.add_argument("--fill")
            p.add_argument("--stroke")
        if cmd in ("pen", "shape-place", "container-place"):
            p.add_argument("--x", type=float)
            p.add_argument("--y", type=float)
        return {"type": cmd, **{k: v for k, v in vars(p.parse_args(args)).items() if v is not None}}
    if cmd == "add":
        p.add_argument("path")
        p.add_argument("--name")
        p.add_argument("--linked", action="store_true")
        p.add_argument("--credit", help="attribution kept with the image")
        p.add_argument("--license", help="license or usage terms of the image")
        p.add_argument("--x", type=float)
        p.add_argument("--y", type=float)
        p.add_argument("--scale", type=float, help="place the image at this multiple of its size")
        p.add_argument("--sampling", choices=["smooth", "nearest"], help="nearest keeps pixel art crisp when enlarged")
    elif cmd in ("solid", "gradient", "text"):
        p.add_argument("--target", help=f"edit this existing {cmd} layer in place instead of adding one")
        if cmd == "text":
            p.add_argument("text", nargs="?", help="the text; optional with --target")
            p.add_argument("--text", dest="text_option", metavar="TEXT", help="the text (instead of the TEXT argument)")
            p.add_argument("--font", help="registered font name, heading, body, or a font file")
            p.add_argument("--size", type=int)
            p.add_argument("--align", choices=["left", "center", "right"])
            p.add_argument("--spacing", type=int, help="line spacing: pixels added to the font's line pitch (may be negative)")
            p.add_argument("--line-height", type=float, help="baseline distance as a multiple of the size")
            p.add_argument("--tracking", type=float, help="letter spacing in pixels between characters")
            p.add_argument("--text-transform", choices=["none", "uppercase", "lowercase", "capitalize"],
                           help="draw the text in this case without changing it")
            p.add_argument("--within", help="centre the text in this shape's content box (instead of --x/--y)")
            p.add_argument("--hide-if-empty", action=argparse.BooleanOptionalAction, default=None,
                           help="do not draw the text while it is empty after ${variable} substitution")
            p.add_argument("--tabs", type=json.loads,
                           help='JSON tab stops, e.g. [{"at": "100%%", "align": "right", "leader": "."}]')
            p.add_argument("--hand-set", type=json.loads,
                           help='JSON hand-set lettering that stays live text, e.g. {"seed": 3, "rotate": 5}; true for '
                                'the defaults')
        elif cmd == "gradient":
            p.add_argument("--start", default="black")
            p.add_argument("--end", default="white")
            p.add_argument("--direction", choices=["vertical", "horizontal", "radial", "angled"])
            p.add_argument("--angle", type=float)
            p.add_argument("--stops", type=json.loads)
        p.add_argument("--name")
        box = " of the text box: the text wraps and aligns inside it (as text-layout)" if cmd == "text" else ""
        p.add_argument("--width", type=int, help=f"width{box}" if box else None)
        p.add_argument("--height", type=int, help=f"height{box}" if box else None)
        p.add_argument("--color")
        p.add_argument("--x", type=number_or_center)
        p.add_argument("--y", type=number_or_center)
    elif cmd == "text-set":
        p.add_argument("target", nargs="?")
        for key in ("text", "color", "align", "stroke-color"):
            p.add_argument(f"--{key}")
        p.add_argument("--font", help="registered font name, heading, body, or a font file")
        for key in ("size", "spacing", "stroke-width"):
            p.add_argument(f"--{key}", type=int)
        p.add_argument("--line-height", type=float, help="baseline distance as a multiple of the size")
        p.add_argument("--tracking", type=float, help="letter spacing in pixels between characters (0 removes it)")
        p.add_argument("--text-transform", choices=["none", "uppercase", "lowercase", "capitalize"],
                       help="draw the text in this case without changing it")
        p.add_argument("--hide-if-empty", action=argparse.BooleanOptionalAction, default=None,
                       help="do not draw the text while it is empty after ${variable} substitution")
        p.add_argument("--tabs", type=json.loads,
                       help='JSON tab stops ([] removes them), e.g. [{"at": "100%%", "align": "right", "leader": "."}]')
        p.add_argument("--hand-set", type=json.loads,
                       help='JSON hand-set lettering that stays live text, e.g. {"seed": 3, "rotate": 5}; true for the '
                            'defaults, false removes it')
    elif cmd in (
        "remove",
        "hide",
        "show",
        "raise",
        "lower",
        "top",
        "bottom",
        "select-layer",
        "rasterize",
        "unconstrain",
    ):
        p.add_argument("target", nargs="?")
    elif cmd in ("rename", "duplicate"):
        p.add_argument("target")
        p.add_argument("name", nargs="?" if cmd == "duplicate" else None)
    elif cmd == "move":
        p.add_argument("values", nargs="*")
        p.add_argument("--x", type=float)
        p.add_argument("--y", type=float)
        p.add_argument("--relative", action="store_true")
        data = vars(p.parse_args(args))
        values = data.pop("values")
        if values and values[0] in ("x", "y") and len(values) == 2:
            data[values[0]] = float(values[1])
            data["relative"] = True
        elif len(values) == 3:
            data.update(target=values[0], x=float(values[1]), y=float(values[2]))
        elif len(values) == 2:
            data.update(x=float(values[0]), y=float(values[1]))
        elif len(values) == 1:
            data["target"] = values[0]
        else:
            require(not values, "Use move [LAYER] X Y or move [LAYER] --x X --y Y")
        require(data["x"] is not None or data["y"] is not None, "Move requires coordinates")
        return {**op, **{k: v for k, v in data.items() if v is not None}}
    elif cmd in ("resize", "scale"):
        p.add_argument("values", nargs="*")
        p.add_argument("--width", type=int)
        p.add_argument("--height", type=int)
        p.add_argument("--keep-aspect", action=argparse.BooleanOptionalAction, default=None,
                       help="with one dimension: scale the other side proportionally, or (--no-keep-aspect) leave it; "
                       "default: proportional for images, leave it for everything else")
        p.add_argument("--x", type=float, help="scale: horizontal factor; negative mirrors (scale beam --x -1)")
        p.add_argument("--y", type=float, help="scale: vertical factor; negative mirrors")
        p.add_argument("--sampling", choices=["smooth", "nearest"],
                       help="image layers: nearest keeps pixel art crisp when enlarged (stored on the layer)")
        data = vars(p.parse_args(args))
        values = data.pop("values")
        if values and not re.fullmatch(r"-?\d+(?:\.\d+)?%|\d+[x×]\d+|-?\d+(?:\.\d+)?", values[0]):
            data["target"] = values.pop(0)
        if values:
            require(len(values) in (1, 2), "Invalid resize arguments")
            if len(values) == 2:
                data.update(width=int(values[0]), height=int(values[1]))
            elif "x" in values[0] or "×" in values[0]:
                data["width"], data["height"] = dimensions(values[0])
            else:
                data["value"] = float(values[0].rstrip("%")) / (100 if values[0].endswith("%") else 1)
                op["type"] = "scale"
        if data.get("x") is not None or data.get("y") is not None:
            op["type"] = "scale"
        if data.get("width") is not None or data.get("height") is not None:
            op["type"] = "resize"
        if op["type"] != "resize":
            data.pop("keep_aspect", None)
        return {**op, **{k: v for k, v in data.items() if v is not None}}
    elif cmd in ("rotate", "opacity", "blend", "flip", *EFFECTS):
        p.add_argument("values", nargs="*")
        p.add_argument("--seed", type=int)
        p.add_argument("--radius", type=float)
        p.add_argument("--strength", type=float)
        p.add_argument("--shadow-color")
        p.add_argument("--highlight-color")
        p.add_argument("--luminance", type=float)
        p.add_argument("--chroma", type=float)
        p.add_argument("--search", type=int)
        p.add_argument("--gains", type=json.loads, help="white-balance: channel gains as JSON [r, g, b]")
        p.add_argument("--neutral", help="white-balance: a color that should become neutral grey")
        data = vars(p.parse_args(args))
        values = data.pop("values")
        if cmd in ARTISTIC_DEFAULTS or cmd in ("denoise", "white-balance"):
            require(len(values) <= 2, "Expected [LAYER] [VALUE]")
            if len(values) == 2:
                data["target"], data["value"] = values[0], float(values[1])
            elif values:
                try:
                    data["value"] = float(values[0])
                except ValueError:
                    data["target"] = values[0]
        elif cmd in ("grayscale", "invert", "auto-tone", "auto-color", "auto-contrast"):
            require(len(values) <= 1, "Expected optional layer")
            if values:
                data["target"] = values[0]
        else:
            require(len(values) in (1, 2), "Expected [LAYER] VALUE")
            if len(values) == 2:
                data["target"] = values.pop(0)
            key = "direction" if cmd == "flip" else "value"
            # Opacity is 0–1; "70%" stays a string for the shared normalizer to read as 0.7.
            percent = cmd == "opacity" and values[0].endswith("%")
            data[key] = values[0] if cmd in ("flip", "blend") or percent else float(values[0])
        return {**op, **{k: v for k, v in data.items() if v is not None}}
    elif cmd == "pivot":
        p.description = "Set the point a layer rotates and scales about: X Y fractions of its box (0 0 top-left, 0.5 0.5 center), --px for pixels from its top-left, or an anchor such as top-left."
        p.add_argument("values", nargs="*", metavar="[LAYER] X Y | [LAYER] ANCHOR")
        p.add_argument("--px", action="store_true", help="X Y are pixels from the layer box's top-left")
        p.add_argument("--canvas", action="store_true", help="X Y are a document (canvas) point, through any groups")
        p.add_argument("--clear", action="store_true", help="Remove the pivot (rotate/scale about the center again)")
        data = vars(p.parse_args(args))
        values = data.pop("values")
        from .geometry import canonical_anchor

        if data.pop("clear"):
            require(len(values) <= 1, "Use pivot [LAYER] --clear")
            return {**op, "clear": True, **({"target": values[0]} if values else {})}
        if values and canonical_anchor(values[-1]):
            require(len(values) <= 2, "Use pivot [LAYER] ANCHOR")
            return {**op, "value": values[-1], **({"target": values[0]} if len(values) == 2 else {})}
        require(len(values) in (2, 3), "Use pivot [LAYER] X Y, pivot [LAYER] ANCHOR or pivot [LAYER] --clear")
        try:
            point = [float(values[-2]), float(values[-1])]
        except ValueError:
            raise VixlError("usage_error", "Pivot X and Y must be numbers") from None
        units = "canvas" if data["canvas"] else "px" if data["px"] else None
        return {**op, "value": point, **({"units": units} if units else {}), **({"target": values[0]} if len(values) == 3 else {})}
    elif cmd == "crop":
        p.add_argument("target")
        for key in ("x", "y", "width", "height"):
            p.add_argument(key, type=int)
    elif cmd == "align":
        p.add_argument("target")
        p.add_argument("alignment")
        p.add_argument("--margin", type=float)
        p.add_argument("--relative-to")
        p.add_argument("--box", choices=["bounds", "content"], help="content: align to the --relative-to layer's inner area")
        p.add_argument("--targets", nargs="+")
    elif cmd == "reorder":
        p.add_argument("target")
        g = p.add_mutually_exclusive_group(required=True)
        g.add_argument("--above")
        g.add_argument("--below")
    elif cmd == "constrain":
        p.add_argument("target")
        for key in ("left", "right", "top", "bottom", "center-x", "center-y"):
            p.add_argument(f"--{key}")
        p.add_argument("--below", nargs=2, metavar=("LAYER", "GAP"))
        data = vars(p.parse_args(args))
        constraints = {
            k.replace("_", "-"): v for k, v in data.items() if k not in ("target", "below") and v is not None
        }
        for key in ("center-x", "center-y"):
            if key in constraints and "." not in constraints[key]:
                constraints[key] += "." + key
        if data.get("below"):
            constraints["top"] = f"{data['below'][0]}.bottom+{float(data['below'][1])}"
        require(constraints, "Provide at least one constraint")
        return {**op, "target": data["target"], "constraints": constraints}
    elif cmd == "canvas":
        require(args, "Use canvas resize SIZE, size NAME, preset NAME, dpi N, or background COLOR")
        if args[0] == "resize":
            require(len(args) == 2, "Use canvas resize SIZE")
            w, h = dimensions(args[1])
            return {**op, "width": w, "height": h}
        if args[0] in ("size", "preset"):
            p.add_argument("action")
            p.add_argument("size")
            p.add_argument("--dpi", type=float)
            p.add_argument("--landscape", dest="orientation", action="store_const", const="landscape")
            p.add_argument("--portrait", dest="orientation", action="store_const", const="portrait")
            p.add_argument("--bleed", nargs="?", const=True, type=float)
            p.add_argument("--background")
            data = vars(p.parse_args(args))
            data.pop("action")
            return {**op, **{k: v for k, v in data.items() if v is not None}}
        if args[0] == "dpi":
            require(len(args) == 2, "Use canvas dpi N")
            return {**op, "dpi": float(args[1])}
        require(len(args) == 2 and args[0] == "background", "Invalid canvas command")
        return {**op, args[0]: args[1]}
    elif cmd == "select":
        p.add_argument("shape", choices=["rect", "ellipse", "all", "none", "invert", "alpha", "color", "wand", "lasso", "path"])
        p.add_argument("values", nargs="*")
        p.add_argument("--global", dest="contiguous", action="store_false", default=None)
        p.add_argument("--tolerance", type=float)
        p.add_argument("--feather", type=float)
        p.add_argument("--mode", choices=["replace", "add", "subtract", "intersect"])
        data = vars(p.parse_args(args))
        values = data.pop("values")
        if data["shape"] in ("rect", "ellipse"):
            require(len(values) == 4, "Selection requires X Y WIDTH HEIGHT")
            data.update(zip(("x", "y", "width", "height"), map(int, values)))
        elif data["shape"] == "wand":
            require(len(values) == 2, "Wand needs X Y")
            data.update(zip(("x", "y"), map(int, values)))
        elif data["shape"] in ("lasso", "path"):
            require(len(values) == 1, "Provide a quoted JSON point list or SVG path")
            data["points" if data["shape"] == "lasso" else "path"] = json.loads(values[0]) if data["shape"] == "lasso" else values[0]
        elif data["shape"] in ("alpha", "color"):
            require(len(values) == 1, "Selection requires layer or color")
            data["target" if data["shape"] == "alpha" else "color"] = values[0]
        else:
            require(not values, "Unexpected selection arguments")
        return {**op, **{k: v for k, v in data.items() if v is not None}}
    elif cmd == "mask":
        p.add_argument(
            "action", choices=["create", "from-selection", "gradient", "invert", "enable", "disable", "delete", "import"]
        )
        p.add_argument("target", nargs="?")
        p.add_argument("--path")
        p.add_argument("--start", help="gradient: colour at the start (default white: shown)")
        p.add_argument("--end", help="gradient: colour at the end (default black: hidden)")
        p.add_argument("--direction", choices=["horizontal", "vertical", "radial", "angled"])
        p.add_argument("--angle", type=float)
    elif cmd == "filter":
        p.add_argument("name")
        p.add_argument("--target")
        for key in ("amount", "radius", "strength", "black", "white", "luminance", "chroma"):
            p.add_argument(f"--{key}", type=float)
        p.add_argument("--seed", type=int)
        p.add_argument("--search", type=int)
        p.add_argument("--shadow-color")
        p.add_argument("--highlight-color")
        data = {k: v for k, v in vars(p.parse_args(args)).items() if v is not None}
        if data["name"] in ("blur", "gaussian-blur") and "radius" in data:
            data["amount"] = data.pop("radius")
        return {"type": "effect", **data}
    elif cmd == "effect":
        p.add_argument("action", choices=["disable", "enable", "remove", "set", "move"])
        p.add_argument("target")
        p.add_argument("effect")
        p.add_argument("--to", help="move: new 1-based position, top or bottom")
        p.add_argument("--before", help="move: place before this effect")
        p.add_argument("--after", help="move: place after this effect")
        for key in ("amount", "radius", "strength", "black", "white", "luminance", "chroma"):
            p.add_argument(f"--{key}", type=float)
        p.add_argument("--seed", type=int)
        p.add_argument("--search", type=int)
        p.add_argument("--shadow-color")
        p.add_argument("--highlight-color")
        data = vars(p.parse_args(args))
        action = data.pop("action")
        return {"type": f"effect-{action}", **{k: v for k, v in data.items() if v is not None}}
    elif cmd == "variable":
        p.add_argument("action", choices=["set", "delete"])
        p.add_argument("name")
        p.add_argument("value", nargs="?")
        data = vars(p.parse_args(args))
        action = data.pop("action")
        if action == "delete":
            data["delete"] = True
            data.pop("value", None)
        else:
            require(data["value"] is not None, "Variable set requires a value")
        return {**op, **data}
    elif cmd == "preset":
        p.add_argument("action", choices=["save", "apply"])
        p.add_argument("name")
        p.add_argument("target", nargs="?")
        p.add_argument("--set", action="append")
        data = vars(p.parse_args(args))
        action = data.pop("action")
        overrides = pairs(data.pop("set"))
        if action == "apply":
            data["overrides"] = overrides
        else:
            require(not overrides, "Preset save does not accept overrides")
        return {"type": f"preset-{action}", **{k: v for k, v in data.items() if v is not None}}
    else:
        return compile_schema_command(cmd, args)
    data = {k: v for k, v in vars(p.parse_args(args)).items() if v is not None}
    if "text_option" in data:
        require("text" not in data, "Give the text once: as the TEXT argument or with --text", "usage_error",
                field="text")
        data["text"] = data.pop("text_option")
    return {**op, **data}


def compile_script(path):
    from .assets import read_bounded

    content = read_bounded(path, 1024 * 1024).decode("utf-8")
    ops = []
    for line_no, line in enumerate(content.splitlines(), 1):
        tokens = shlex.split(line, comments=True)
        if not tokens:
            continue
        try:
            operation = compile_command(tokens)
            for field in ("path", "font"):
                if field in operation and not (field == "path" and operation["type"] in ("text-layout", "shape", "select")):
                    candidate = Path(path).resolve().parent / operation[field]
                    if field == "path" or candidate.is_file():
                        operation[field] = str(candidate)
            ops.append(operation)
        except (VixlError, ValueError) as exc:
            raise VixlError("script_error", f"{path}:{line_no}: {exc}") from exc
    return ops



def compile_schema_command(kind, args):
    """Compile catalog extensions directly from the public schema, without a second field registry."""
    from .schema import operation_schema, validate_operation

    variants = operation_schema()["properties"]["operations"]["items"]["oneOf"]
    spec = next((v for v in variants if v["properties"]["type"]["const"] == kind), None)
    if spec is None:
        from .operations import OPERATION_TYPES

        close = close_matches(kind, [*TOP_LEVEL_COMMANDS, *OPERATION_TYPES])
        hint = f" Did you mean {' or '.join(close)}?" if close else ""
        raise VixlError("unknown_command", f"Unknown command: {kind}.{hint} Run vixl --help.",
                        **({"suggestions": close} if close else {}))
    parser = Parser(prog=f"vixl {kind}", description=spec.get("description"),
                    epilog="Arrays and objects use JSON. Full contract: vixl schema. Operations also work in vixl apply batches.")
    def parse_value(value, constraint):
        if constraint.get("type") == "string" or (constraint.get("enum") and all(isinstance(v, str) for v in constraint["enum"])):
            return value
        try:
            return json.loads(value)
        except ValueError:
            return value
    for field, constraint in spec["properties"].items():
        if field == "type":
            continue
        options = {"dest": field, "default": argparse.SUPPRESS, "help": constraint.get("description", "").replace("%", "%%")}
        if constraint.get("type") == "boolean":
            options["action"] = argparse.BooleanOptionalAction
        else:
            options["type"] = lambda value, constraint=constraint: parse_value(value, constraint)
        parser.add_argument("--" + field.replace("_", "-"), **options)
    return validate_operation({"type": kind, **vars(parser.parse_args(args))})

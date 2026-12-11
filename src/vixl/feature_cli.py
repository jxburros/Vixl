"""CLI syntax for color, sizes, layouts, brushes and timelines.

``standalone`` answers discovery commands without a document; ``compile_feature`` turns
editing commands into canonical operations; ``project_feature`` handles document commands
that inspect or export instead of editing.
"""

import json
from pathlib import Path

from .commands import Parser, pairs, spacing
from .errors import VixlError, require

STANDALONE = ("color", "colors", "sizes", "layouts", "brushes", "easings", "organics")
EDITING = (
    "paint-layer",
    "paint",
    "paint-clear",
    "brush-define",
    "keyframe",
    "keyframe-remove",
    "animate",
    "animate-preset",
    "text-animate",
    "marker",
    "palette-generate",
    "type-scale",
)
DOCUMENT = ("timeline", "export-timeline", "timeline-sheet", "export-icons", "layout", "guides", "pages")


def _value(text):
    """Keyframe values: numbers, true/false, otherwise the text itself (colors, strings)."""
    if text in ("true", "false"):
        return text == "true"
    try:
        number = float(text)
        return int(number) if number.is_integer() and "." not in text else number
    except ValueError:
        return text


def _time(text):
    try:
        return float(text)
    except (TypeError, ValueError):
        return text


def standalone(cmd, args):
    if cmd in ("color", "colors"):
        return color_command(args)
    if cmd == "sizes":
        from . import sizes

        p = Parser(prog="vixl sizes")
        p.add_argument("action", nargs="?", default="list", choices=["list", "show"])
        p.add_argument("name", nargs="?")
        p.add_argument("--category", choices=sizes.CATEGORIES)
        p.add_argument("--search")
        p.add_argument("--dpi", type=float)
        p.add_argument("--landscape", dest="orientation", action="store_const", const="landscape")
        p.add_argument("--portrait", dest="orientation", action="store_const", const="portrait")
        p.add_argument("--bleed", action="store_true")
        a = p.parse_args(args)
        if a.action == "show":
            require(a.name, "Use sizes show NAME")
            return sizes.resolve(a.name, dpi=a.dpi, orientation=a.orientation, bleed=a.bleed)
        return sizes.catalog(a.category, a.search)
    if cmd == "layouts":
        from .layouts import catalog

        return catalog()
    if cmd == "brushes":
        from .brushes import catalog

        return catalog()
    if cmd == "organics":
        from .plugins.organic.organic import catalog

        return catalog()
    from .timeline import EASINGS, PRESETS

    return {"easings": list(EASINGS), "presets": list(PRESETS)}


def color_command(args):
    from . import colors

    actions = ("info", "convert", "harmony", "scale", "mix", "contrast", "names")
    p = Parser(prog="vixl color", description="Inspect and transform colors. Actions: " + ", ".join(actions))
    p.add_argument("values", nargs="*")
    p.add_argument("--to", choices=["hex", "rgb", "hsl", "hsv", "hwb", "cmyk", "lab", "lch", "oklab", "oklch", "css"])
    p.add_argument("--scheme", choices=colors.HARMONIES, default="complementary")
    p.add_argument("--count", type=int)
    p.add_argument("--amount", type=float, default=0.5)
    p.add_argument("--space", default="oklab")
    p.add_argument("--ink-limit", type=float)
    p.add_argument("--black-generation", type=float, default=1.0)
    a = p.parse_args(args)
    values = list(a.values)
    action = values.pop(0) if values and values[0] in actions else "info"
    if action == "names":
        require(values, "Use color names QUERY")
        return {"query": values[0], "names": colors.search_names(values[0])}
    require(values, f"Use color {action} COLOR")
    if action == "info":
        limit = a.ink_limit / 100 if a.ink_limit else None
        items = [colors.describe(v, ink_limit=limit, black=a.black_generation) for v in values]
        return items[0] if len(items) == 1 else items
    if action == "convert":
        require(a.to, "Use color convert COLOR --to SPACE")
        result = []
        for value in values:
            info = colors.describe(value)
            result.append({"input": value, a.to: info["css"] if a.to == "css" else info[a.to],
                           **{key: info[key] for key in ("clipped", "warnings") if key in info}})
        return result[0] if len(result) == 1 else result
    if action == "harmony":
        return {"base": values[0], "scheme": a.scheme, "colors": colors.harmony(values[0], a.scheme, a.count)}
    if action == "scale":
        if len(values) == 1:
            require(a.count is None, "--count sets the steps of a scale between two or more colours (color scale A B "
                    "--count 5); a single colour gives the 50–950 ramp", field="count")
            return {"base": values[0], "scale": colors.scale(values[0])}
        count = a.count or 5
        return {"stops": values, "space": a.space, "count": count,
                "scale": colors.interpolate_scale(values, count, a.space)}
    if action == "mix":
        require(len(values) == 2, "Use color mix A B [--amount 0.5] [--space oklab]")
        mixed = colors.mix(colors.parse(values[0]), colors.parse(values[1]), a.amount, a.space)
        return {"mix": colors.hex_of(mixed), "space": a.space, "amount": a.amount}
    require(len(values) == 2, "Use color contrast FOREGROUND BACKGROUND")
    ratio = colors.contrast_ratio(colors.parse(values[0])[:3], colors.parse(values[1])[:3])
    return {
        "foreground": values[0],
        "background": values[1],
        "ratio": round(ratio, 2),
        "aa_normal": ratio >= 4.5,
        "aa_large": ratio >= 3,
        "aaa_normal": ratio >= 7,
        "aaa_large": ratio >= 4.5,
    }


def compile_feature(cmd, args):
    if cmd in ("layout-apply", "timeline-set"):
        # Operation names work as commands too: layout-apply NAME ≡ layout apply NAME.
        cmd, args = cmd.split("-")[0], [cmd.split("-")[1], *args]
    if cmd not in EDITING and not (cmd == "timeline" and args and args[0] == "set") and not (cmd == "layout" and args and args[0] == "apply"):
        return None
    p = Parser(prog=f"vixl {cmd}")
    if cmd == "layout":
        p.add_argument("action", choices=["apply"])
        p.add_argument("name")
        p.add_argument("--seed", type=lambda v: v if v == "random" else int(v), help="Integer or 'random'")
        p.add_argument("--set", action="append", help="Fill a slot: title=…, label=…, image=ASSET (vixl layout show NAME lists the slots)")
        p.add_argument("--unfilled", choices=["blank", "omit"], help="Show unfilled slots as [Label] blanks (default) or leave them out")
        p.add_argument("--palette")
        p.add_argument("--colors", type=json.loads)
        p.add_argument("--mode", choices=["inherit", "light", "dark"])
        p.add_argument("--predictable", action="store_true", default=None)
        p.add_argument("--keep-order", action="store_true", default=None,
                       help="Use --palette colors as given: background, surface, then accents (no light/dark reassignment)")
        p.add_argument("--type-scale")
        p.add_argument("--base-size", type=float)
        p.add_argument("--density", choices=["airy", "balanced", "dense"])
        p.add_argument("--align", choices=["left", "center", "right"])
        p.add_argument("--accent", choices=["rule", "bar", "dot", "block", "outline", "none"])
        p.add_argument("--mark")
        p.add_argument("--font")
        p.add_argument("--display-font")
        p.add_argument("--transparent", action="store_true", default=None)
        p.add_argument("--gap", type=spacing, help="Gap between stacked slots: pixels, or units such as 2u")
        p.add_argument("--prefix")
        p.add_argument("--replace", action="store_true", default=None)
        data = vars(p.parse_args(args))
        data.pop("action")
        content = pairs(data.pop("set"))
        if data.get("palette") and data["palette"].startswith("["):
            data["palette"] = json.loads(data["palette"])
        ratio = data.pop("type_scale")
        if ratio is not None:
            data["type_scale"] = float(ratio) if ratio.replace(".", "", 1).isdigit() else ratio
        return {"type": "layout-apply", **{k: v for k, v in data.items() if v is not None}, **content}
    if cmd == "timeline":
        p.add_argument("action", choices=["set"])
        p.add_argument("--duration", type=_time)
        p.add_argument("--fps", type=float)
        p.add_argument("--loop", type=int)
        p.add_argument("--loop-mode", dest="loop_mode", choices=["seamless", "off"],
                       help="seamless: loop without a jump (the default for short timelines); off: play once")
        p.add_argument("--close", action="store_true", default=None,
                       help="With seamless: end every track where it began")
        p.add_argument("--clear", action="store_true", default=None)
        data = vars(p.parse_args(args))
        data.pop("action")
        if data.get("fps") is not None and float(data["fps"]).is_integer():
            data["fps"] = int(data["fps"])
        return {"type": "timeline-set", **{k: v for k, v in data.items() if v is not None}}
    if cmd == "paint-layer":
        p.add_argument("--name")
        for key in ("width", "height"):
            p.add_argument("--" + key, type=int)
        for key in ("x", "y"):
            p.add_argument("--" + key, type=float)
    elif cmd == "paint":
        p.add_argument("target", nargs="?")
        p.add_argument("--brush", default="round")
        source = p.add_mutually_exclusive_group(required=True)
        source.add_argument("--points", type=json.loads, help="JSON [[x, y], [x, y, pressure], …] in canvas pixels")
        source.add_argument("--path", help="SVG path such as 'M10 10 C40 0 60 80 90 40'")
        p.add_argument("--pressure", type=json.loads)
        p.add_argument("--size", type=float)
        p.add_argument("--color")
        p.add_argument("--opacity", type=float)
        p.add_argument("--erase", dest="mode", action="store_const", const="erase")
        p.add_argument("--seed", type=int)
        p.add_argument("--space", choices=["canvas", "layer"], help="canvas (default): document pixels; layer: local stroke surface pixels")
        p.add_argument("--settings", type=json.loads, help="Brush overrides as JSON, e.g. '{\"hardness\": 0.3}'")
        data = vars(p.parse_args(args))
        return {"type": "paint", **{k: v for k, v in data.items() if v is not None}}
    elif cmd == "paint-clear":
        p.add_argument("target", nargs="?")
        p.add_argument("--last", type=int)
    elif cmd == "brush-define":
        p.add_argument("name")
        p.add_argument("--base")
        p.add_argument("--description")
        p.add_argument("--settings", type=json.loads)
    elif cmd == "keyframe":
        p.add_argument("target", help="Layer, or several comma-separated layers (arm-left,arm-right) that share the same keys")
        p.add_argument("property")
        p.add_argument("time", type=_time)
        p.add_argument("value", type=_value)
        p.add_argument("--easing")
        p.add_argument("--no-extend", dest="extend", action="store_false", default=None, help="Keep the timeline duration when the key lies past its end")
    elif cmd == "keyframe-remove":
        p.add_argument("target")
        p.add_argument("--property")
        p.add_argument("--time", type=_time)
    elif cmd == "animate":
        p.add_argument("target", help="Layer, or several comma-separated layers (arm-left,arm-right) that share the same keys")
        p.add_argument("property")
        p.add_argument("--from", dest="from_", type=_value)
        p.add_argument("--to", type=_value, required=True)
        for key in ("start", "end", "duration"):
            p.add_argument("--" + key, type=_time)
        p.add_argument("--easing")
        p.add_argument("--intent", choices=["entrance", "exit", "loop", "emphasis"],
                       help="Pick the house easing when --easing is omitted")
        p.add_argument("--no-extend", dest="extend", action="store_false", default=None, help="Keep the timeline duration when the key lies past its end")
        data = vars(p.parse_args(args))
        if data.get("from_") is not None:
            data["from"] = data.pop("from_")
        data.pop("from_", None)
        return _targets({"type": cmd, **{k: v for k, v in data.items() if v is not None}})
    elif cmd == "animate-preset":
        p.add_argument("target", help="Layer, or several comma-separated layers (arm-left,arm-right) that share the same keys")
        p.add_argument("preset")
        for key in ("start", "duration"):
            p.add_argument("--" + key, type=_time)
        p.add_argument("--easing")
        p.add_argument("--amount", type=float)
        p.add_argument("--distance", type=float)
        p.add_argument("--to")
        p.add_argument("--no-fade", dest="fade", action="store_false", default=None)
        p.add_argument("--no-extend", dest="extend", action="store_false", default=None, help="Keep the timeline duration when a key lies past its end")
    elif cmd == "text-animate":
        p.add_argument("target", help="Text layer, or several comma-separated layers")
        p.add_argument("preset", nargs="?")
        p.add_argument("--unit", choices=["char", "word", "line"])
        for key in ("start", "duration", "stagger"):
            p.add_argument("--" + key, type=_time)
        p.add_argument("--easing")
        p.add_argument("--direction", choices=["forward", "reverse", "center", "edges", "random"])
        p.add_argument("--seed", type=int)
        p.add_argument("--mode", choices=["in", "out", "in-out"])
        for key in ("distance", "amount", "rotate"):
            p.add_argument("--" + key, type=float)
        p.add_argument("--from", dest="from_")
        p.add_argument("--repeat", action="store_true", default=None)
        p.add_argument("--remove", action="store_true", default=None)
        p.add_argument("--no-extend", dest="extend", action="store_false", default=None, help="Keep the timeline duration")
        data = vars(p.parse_args(args))
        if data.get("from_") is not None:
            data["from"] = data["from_"]
        data.pop("from_", None)
        return _targets({"type": cmd, **{k: v for k, v in data.items() if v is not None}})
    elif cmd == "marker":
        p.add_argument("name")
        p.add_argument("time", nargs="?", type=_time)
        p.add_argument("--delete", action="store_true", default=None)
    elif cmd == "palette-generate":
        p.add_argument("name")
        p.add_argument("color")
        p.add_argument("--scheme")
        p.add_argument("--count", type=int)
    else:
        p.add_argument("--base", type=float)
        p.add_argument("--ratio")
        p.add_argument("--prefix")
        p.add_argument("--color")
        data = vars(p.parse_args(args))
        ratio = data.get("ratio")
        if ratio and ratio.replace(".", "", 1).isdigit():
            data["ratio"] = float(ratio)
        return {"type": cmd, **{k: v for k, v in data.items() if v is not None}}
    op = {"type": cmd, **{k: v for k, v in vars(p.parse_args(args)).items() if v is not None}}
    return _targets(op) if cmd in ("keyframe", "animate-preset") else op


def _targets(op):
    if "," in op.get("target", ""):
        op["targets"] = [name.strip() for name in op.pop("target").split(",") if name.strip()]
    return op


def project_feature(project, cmd, args):
    """Document commands that inspect or export (no edit). Returns (result, changed) or None."""
    if cmd == "field" and args[:1] == ["list"]:
        from .forms import form_settings, summary

        require(len(args) == 1, "Use field list")
        return {"fields": summary(project), "form": form_settings(project.state)}, False
    if cmd == "form" and args[:1] == ["fill"]:
        return form_fill(project, args[1:]), False
    if cmd == "links":
        from .links import report

        require(not args, "Use links to list the linked documents and their state (link-refresh updates them)")
        return report(project), False
    if cmd == "drawing" and args[:1] in (["report"], ["compare"]):
        from .plugins.drawing.drawing import compare, report

        p = Parser(prog=f"vixl drawing {args[0]}")
        p.add_argument("target")
        if args[0] == "compare":
            p.add_argument("--out", required=True)
        a = p.parse_args(args[1:])
        if args[0] == "report":
            return report(project, a.target), False
        require(not Path(a.out).exists(), "Output already exists")
        compare(project, a.target).save(a.out)
        return {"output": a.out, **report(project, a.target)}, False
    if cmd == "timeline" and (not args or args[0] != "set"):
        from .timeline import inspect_timeline

        require(not args, "Use timeline to inspect, or timeline set --duration 3s --fps 30")
        return inspect_timeline(project), False
    if cmd == "layout" and args and args[0] == "preview":
        op = compile_feature("layout", ["apply", *args[1:]])
        return project.apply(op, dry_run=True, detail="compact"), False
    if cmd == "layout" and (not args or args[0] in ("list", "show")):
        from .layouts import LAYOUTS, catalog

        if len(args) == 2:
            require(args[1] in LAYOUTS, f"Unknown layout {args[1]!r}")
            from .layouts import describe

            item = describe(args[1])
            return {"name": args[1], **item, "last_applied": project.state.get("layout")}, False
        return catalog(), False
    if cmd == "export-timeline":
        from .timeline import export_timeline

        p = Parser(prog="vixl export-timeline")
        p.add_argument("--dry-run", action="store_true", help="Quote frames and pixels without rendering")
        p.add_argument("--out", required=True)
        p.add_argument("--format", choices=["gif", "apng", "webp", "sheet", "frames", "mp4", "webm", "json", "lottie", "tgs"])
        p.add_argument("--fps", type=float)
        p.add_argument("--scale", type=float, default=1.0)
        p.add_argument("--start", type=_time)
        p.add_argument("--end", type=_time)
        p.add_argument("--background")
        p.add_argument("--columns", type=int)
        p.add_argument("--quality", type=int, default=90)
        p.add_argument("--colors", type=int, default=256, help="GIF palette size 2–256 (fewer colors = smaller file)")
        p.add_argument("--dither", choices=["auto", "none", "ordered", "floyd"], default="auto", help="GIF dithering (shared palette)")
        p.add_argument("--max-bytes", type=int, help="Soft size target: warn when the file is larger")
        p.add_argument("--poster", type=_time, help="Time/marker/'end' whose frame comes first (GIF/WebP/APNG)")
        p.add_argument("--sample-rate", type=int, help="MP4/WebM audio rate in Hz (default: highest source rate up to 48000)")
        p.add_argument("--target-bytes", type=int, help="GIF/WebP/APNG size to fit by lowering colors, fps, then scale")
        p.add_argument("--preset", choices=["chat", "web", "email", "draft", "final"],
                       help="GIF/WebP/APNG size defaults; MP4/WebM draft (faster) or final (default)")
        p.add_argument("--overwrite", action="store_true")
        p.add_argument("--progress", action="store_true", help="Write frame progress to stderr")
        p.add_argument("--strict", action="store_true", help="Lottie: refuse raster fallbacks (always on for TGS)")
        a = p.parse_args(args)
        fps = int(a.fps) if a.fps and a.fps.is_integer() else a.fps
        return export_timeline(
            project,
            a.out,
            format=a.format,
            fps=fps,
            scale=a.scale,
            start=a.start,
            end=a.end,
            background=a.background,
            columns=a.columns,
            quality=a.quality,
            colors=a.colors,
            dither=a.dither,
            max_bytes=a.max_bytes,
            poster=a.poster,
            sample_rate=a.sample_rate,
            target_bytes=a.target_bytes,
            preset=a.preset,
            strict=a.strict, dry_run=a.dry_run,
            overwrite=a.overwrite,
            progress=(lambda event: print(json.dumps({"progress": event}), file=__import__("sys").stderr, flush=True)) if a.progress else None,
        ), False
    if cmd == "timeline-sheet":

        from .timeline import contact_sheet

        p = Parser(prog="vixl timeline-sheet")
        p.add_argument("--out", required=True)
        p.add_argument("--count", type=int, default=8)
        p.add_argument("--columns", type=int)
        p.add_argument("--times", nargs="+", type=_time)
        p.add_argument("--thumbnail", type=int, help="Frame width in px (e.g. 360): poster, middle and last frame at phone size")
        a = p.parse_args(args)
        require(not Path(a.out).exists(), "Output already exists")
        sheet = contact_sheet(project, a.count, a.columns, times=a.times, thumbnail=a.thumbnail)
        sheet.save(a.out, format="PNG")
        return {"output": a.out, "size": list(sheet.size)}, False
    if cmd == "pages":
        from .pages import summary

        require(not args, "Use pages to list pages and masters")
        return summary(project) or {"pages": [], "note": "Single-page document; add pages with page add"}, False
    if cmd == "guides":
        from .guides import describe

        require(not args, "Use guides to list guides and grids")
        return describe(project), False
    if cmd == "export-icons":
        from .exports import export_icons

        p = Parser(prog="vixl export-icons")
        p.add_argument("--out", required=True)
        p.add_argument("--set", dest="icon_set", choices=["web", "apple", "android", "windows", "all"], default="web")
        p.add_argument("--sampling", choices=["smooth", "nearest"], default="smooth")
        a = p.parse_args(args)
        return export_icons(project, a.out, icon_set=a.icon_set, sampling=a.sampling), False
    return None


def form_fill(project, args):
    """``vixl form fill``: fill the form from --set values or a --data CSV (nothing is saved)."""
    from .forms import fill, fill_data

    p = Parser(prog="vixl form fill")
    p.add_argument("--set", action="append", help="KEY=VALUE (repeat)")
    p.add_argument("--data", help="CSV with one row per filled copy")
    p.add_argument("--out", help="Output file (with --set) or directory (with --data)")
    p.add_argument("--combine", help="With --data: one PDF with a page per row")
    p.add_argument("--name", default="{row}", help="With --data --out DIR: file names from {column} and {row}")
    p.add_argument("--format", help="With --data: pdf (default), png, jpeg, webp, tiff or svg")
    p.add_argument("--mode", choices=["flatten", "editable"], default="flatten")
    p.add_argument("--skip-invalid", action="store_true")
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--check", choices=["design"])
    p.add_argument("--unknown", choices=["error", "ignore"], default="error", help="Input keys that name no field or variable")
    p.add_argument("--dpi", type=float)
    a = p.parse_args(args)
    if a.data:
        require(not a.set, "Use --set or --data, not both")
        return fill_data(project, a.data, a.out, combine=a.combine, name=a.name, format=a.format or "pdf", mode=a.mode,
                         skip_invalid=a.skip_invalid, dry_run=a.dry_run, check=a.check, unknown=a.unknown, dpi=a.dpi)
    values = {}
    for item in a.set or []:
        require("=" in item, "--set takes KEY=VALUE", field="set")
        key, value = item.split("=", 1)
        values[key] = value
    if a.dry_run:
        from .forms import check_values

        _, _, errors = check_values(project, values, unknown=a.unknown)
        return {"dry_run": True, "valid": not errors, "errors": errors}
    require(a.out, "form fill --set … needs --out FILE")
    return fill(project, values, a.out, format=a.format, mode=a.mode, unknown=a.unknown, dpi=a.dpi)


def check_file(args, limits):
    from .export_checks import SPEC_FIELDS, expectations, presets, verify
    from .file_design import DESIGN_FIELDS, describe

    parser = Parser(prog="vixl check-file", description="Read a file back and check it against a delivery "
                    "spec: PDF pages, boxes, fonts, colour, ink and forms; raster size, dpi, ICC and alpha; PowerPoint "
                    "text and charts; HTML and SVG references. With --design (or --profile) the file's PDF, SVG or "
                    "Figma JSON content is also read as elements and design-checked: contrast, text size, safe "
                    "area and bleed, reported by page and element. Read-only; the file need not come from Vixl.")
    parser.add_argument("file", nargs="?")
    parser.add_argument("--spec", help=f"A preset ({', '.join(presets())}) or inline JSON fields "
                                       "(default: the default preset)")
    parser.add_argument("--profile", help="A preset as a whole profile: its delivery fields and its design checks "
                                          "(the same as --spec NAME --design)")
    parser.add_argument("--design", action="store_true", help="Also run the design checks (the spec's design block, "
                        "or contrast and cut-off text when it has none)")
    parser.add_argument("--design-only", action="store_true", help="Run only the design checks, for a source file "
                        "checked against a profile for another format (a Figma SVG against instagram-feed)")
    parser.add_argument("--page", type=int, help="Design-check this page only (default: every page, up to 50)")
    parser.add_argument("--node", help="Figma JSON: the node id (1:2) to check instead of the first frame")
    parser.add_argument("--document", help="The .vixl it was exported from, so text and chart counts are known")
    parser.add_argument("--list", action="store_true", help="List the presets with what each one checks")
    a = parser.parse_args(args)
    if a.list:
        specs = {}
        for name, entry in presets().items():
            delivery = sorted(key for key in entry if key not in ("description", "design"))
            specs[name] = {"description": entry.get("description", ""), "delivery": delivery,
                           "design": describe(entry.get("design"))}
        return {"specs": specs, "fields": SPEC_FIELDS, "design_fields": DESIGN_FIELDS,
                "next": "vixl check-file FILE --profile NAME runs a preset's delivery and design checks together"}
    require(a.file, "Give the file to check: vixl check-file FILE [--spec NAME | --profile NAME] [--design]",
            "usage_error", field="file")
    require(not (a.spec and a.profile), "Give --spec or --profile, not both", "usage_error", field="profile")
    spec = a.spec or a.profile
    if spec and spec.lstrip().startswith("{"):
        try:
            spec = json.loads(spec)
        except ValueError as exc:
            raise VixlError("usage_error", f"--spec is not valid JSON: {exc}", field="spec") from exc
    expect = None
    if a.document:
        from .project import Project

        expect = expectations(Project.load(a.document, limits=limits))
    if a.design or a.design_only or a.profile:
        from .file_design import verify as verify_design

        return verify_design(a.file, spec, limits=limits, expect=expect, design_only=a.design_only, page=a.page,
                             node=a.node)
    require(a.page is None and a.node is None, "--page and --node go with --design", "usage_error", field="page")
    return verify(a.file, spec, limits=limits, expect=expect)

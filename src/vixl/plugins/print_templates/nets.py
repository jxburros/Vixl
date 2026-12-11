"""``dieline-net``: the cut and fold lines of a simple packaging net, drawn as two dieline layers.

Three parametric nets, each from the finished size of the piece:

- ``folded-card``: a flat sheet ``width`` × ``height`` folded into ``panels`` equal panels (a greeting card, a
  leaflet, a tent card).
- ``sleeve``: a band that wraps a product ``width`` × ``depth`` and is ``height`` long: glue flap, front, side,
  back, side.
- ``box``: a straight tuck-end carton ``width`` × ``height`` × ``depth``: the sleeve's body with a closure panel
  and tuck flap on the back panel and dust flaps on the sides, top and bottom.

The operation writes one cut layer (the outline, one closed path) and one fold layer (every crease), both ordinary
dieline layers (``vixl.dieline``), and reports each panel's canvas box so artwork can be placed on it. The nets are
starting points for a proof, not a converter's production die: locks, thumb cuts and board-thickness allowances
are not drawn.
"""

from ...errors import require
from ...model import finite

TYPES = ("dieline-net",)
NETS = ("folded-card", "sleeve", "box")
UNITS = ("px", "mm", "cm", "in")
FOLDS = ("vertical", "horizontal")


def schemas(add):
    from ...schema import N, S, enum, field

    length = {**N, "exclusiveMinimum": 0, "maximum": 100000}
    add("dieline-net", {
        "net": field(enum(*NETS), "folded-card (a sheet folded into equal panels), sleeve (a band around a product: "
                     "glue flap, front, side, back, side) or box (a straight tuck-end carton)."),
        "width": field(length, "folded-card: the flat sheet's width. sleeve and box: the front panel's width."),
        "height": field(length, "folded-card: the flat sheet's height. sleeve and box: the body's height."),
        "depth": field(length, "sleeve and box: the side panel's width."),
        "unit": field(enum(*UNITS), "Unit of the sizes: px (default), mm, cm or in (these need a canvas dpi)."),
        "panels": field({"type": "integer", "minimum": 2, "maximum": 8}, "folded-card: how many equal panels "
                        "(default 2: one fold)."),
        "fold": field(enum(*FOLDS), "folded-card: vertical fold lines dividing the width (default) or horizontal "
                      "ones dividing the height."),
        "flap": field(length, "sleeve and box: glue flap width (default: half the depth, at most a fifth of the "
                      "width)."),
        "tuck": field(length, "box: tuck flap length (default: three quarters of the depth)."),
        "x": field(N, "Left edge of the net on the canvas in pixels (default: centred)."),
        "y": field(N, "Top edge of the net on the canvas in pixels (default: centred)."),
        "name": field(S, "Prefix of the two layers, NAME-cut and NAME-fold (default: the net's name)."),
        "bleed": field({**N, "minimum": 0, "maximum": 1000}, "How far artwork must continue past the cut line, in "
                       "pixels, for the print check (default: the canvas bleed, else 1/8 inch at the canvas dpi)."),
    }, ["net", "width", "height"],
        description="Draw a packaging net (folded card, sleeve or tuck-end box) as a cut dieline and a fold dieline, "
                    "and report each panel's box.")


def folded_card(w, h, panels, fold):
    cut = [[(0, 0), (w, 0), (w, h), (0, h)]]
    folds, boxes = [], []
    for i in range(panels):
        if fold == "vertical":
            boxes.append((f"panel-{i + 1}", (w * i / panels, 0, w / panels, h)))
            if i:
                folds.append([(w * i / panels, 0), (w * i / panels, h)])
        else:
            boxes.append((f"panel-{i + 1}", (0, h * i / panels, w, h / panels)))
            if i:
                folds.append([(0, h * i / panels), (w, h * i / panels)])
    return cut, folds, boxes


def _columns(w, d, flap):
    return [0, flap, flap + w, flap + w + d, flap + 2 * w + d, flap + 2 * w + 2 * d]


def sleeve(w, h, d, flap):
    a = _columns(w, d, flap)
    taper = min(flap, h / 8)
    cut = [[(a[0], taper), (a[1], 0), (a[5], 0), (a[5], h), (a[1], h), (a[0], h - taper)]]
    folds = [[(x, 0), (x, h)] for x in a[1:5]]
    boxes = [("glue-flap", (a[0], 0, flap, h)), ("front", (a[1], 0, w, h)), ("side-1", (a[2], 0, d, h)),
             ("back", (a[3], 0, w, h)), ("side-2", (a[4], 0, d, h))]
    return cut, folds, boxes


def box(w, h, d, flap, tuck):
    a = _columns(w, d, flap)
    dust = min(d, w / 2) * 0.75  # dust flaps stay short of each other under the closure panel
    top = d + tuck  # the body starts below the closure panel and its tuck flap
    y0, y1 = top, top + h
    taper = min(flap, h / 8)
    slant, chamfer = dust / 6, min(tuck / 2, w / 8)

    def end(y, sign):
        """The flaps along one end of the body, left to right, from the front panel's corner to the right edge."""
        return [(a[2], y), (a[2] + slant, y + sign * dust), (a[3] - slant, y + sign * dust), (a[3], y),
                (a[3], y + sign * d), (a[3] + chamfer, y + sign * (d + tuck)), (a[4] - chamfer, y + sign * (d + tuck)),
                (a[4], y + sign * d), (a[4], y),
                (a[4] + slant, y + sign * dust), (a[5] - slant, y + sign * dust), (a[5], y)]

    outline = [(a[0], y0 + taper), (a[1], y0), *end(y0, -1), *reversed(end(y1, 1)), (a[1], y1), (a[0], y1 - taper)]
    folds = [[(x, y0), (x, y1)] for x in a[1:5]]
    for y, sign in ((y0, -1), (y1, 1)):
        folds += [[(a[2], y), (a[3], y)], [(a[3], y), (a[4], y)], [(a[4], y), (a[5], y)],
                  [(a[3], y + sign * d), (a[4], y + sign * d)]]
    boxes = [("glue-flap", (a[0], y0, flap, h)), ("front", (a[1], y0, w, h)), ("side-1", (a[2], y0, d, h)),
             ("back", (a[3], y0, w, h)), ("side-2", (a[4], y0, d, h)),
             ("top", (a[3], y0 - d, w, d)), ("top-tuck", (a[3], 0, w, tuck)),
             ("bottom", (a[3], y1, w, d)), ("bottom-tuck", (a[3], y1 + d, w, tuck))]
    return [outline], folds, boxes


def execute(project, op):
    from ...dieline import line_layer
    from ...operations import append_layer
    from ...selectors import record
    from ...sizes import to_pixels

    net = op["net"]
    require(net in NETS, f"net is one of {', '.join(NETS)}", field="net", allowed=list(NETS))
    canvas = project.state["canvas"]
    unit = op.get("unit", "px")
    require(unit in UNITS, f"unit is one of {', '.join(UNITS)}", field="unit", allowed=list(UNITS))
    require(unit == "px" or canvas.get("dpi"), f"Sizes in {unit} need a canvas dpi: create the document from a print "
            "size or in physical units, or give the sizes in px", field="unit")

    def length(key, default=None):
        if op.get(key) is None:
            return default
        return to_pixels(finite(op[key], key, 1e-6, 100000), unit, canvas.get("dpi"))

    w, h = length("width"), length("height")
    for key, nets in (("depth", ("sleeve", "box")), ("flap", ("sleeve", "box")), ("tuck", ("box",)),
                      ("panels", ("folded-card",)), ("fold", ("folded-card",))):
        require(key not in op or net in nets, f"{key} goes with net: {' or '.join(nets)}", field=key)
    if net == "folded-card":
        panels = op.get("panels", 2)
        require(isinstance(panels, int) and not isinstance(panels, bool) and 2 <= panels <= 8,
                "panels is a whole number from 2 to 8", field="panels")
        fold = op.get("fold", "vertical")
        require(fold in FOLDS, f"fold is one of {', '.join(FOLDS)}", field="fold", allowed=list(FOLDS))
        cut, folds, boxes = folded_card(w, h, panels, fold)
    else:
        d = length("depth")
        require(d is not None, f"A {net} needs depth: the side panel's width", field="depth")
        flap = length("flap", min(d / 2, w / 5))
        cut, folds, boxes = (sleeve(w, h, d, flap) if net == "sleeve" else
                             box(w, h, d, flap, length("tuck", d * 0.75)))
    points = [p for path in cut for p in path]
    net_w, net_h = max(x for x, _ in points), max(y for _, y in points)
    x = finite(op["x"], "x", -1e6, 1e6) if "x" in op else round((canvas["width"] - net_w) / 2)
    y = finite(op["y"], "y", -1e6, 1e6) if "y" in op else round((canvas["height"] - net_h) / 2)
    require(x >= 0 and y >= 0 and x + net_w <= canvas["width"] and y + net_h <= canvas["height"],
            f"The {net} net is {round(net_w)}×{round(net_h)} px and does not fit the {canvas['width']}×"
            f"{canvas['height']} px canvas at ({round(x)}, {round(y)}). Make the document at least that large plus "
            "the bleed on every side, or use smaller sizes", field="width")
    name = op.get("name") or net
    require(isinstance(name, str) and 0 < len(name) <= 190, "name is 1-190 characters", field="name")

    def moved(paths):
        return [[(px + x, py + y) for px, py in path] for path in paths]

    outline = line_layer(project, f"{name}-cut", "cut", [(path, True) for path in moved(cut)], bleed=op.get("bleed"))
    append_layer(project, outline)
    creases = line_layer(project, f"{name}-fold", "fold", [(path, False) for path in moved(folds)])
    append_layer(project, creases)
    project.state["active_layer"] = outline["id"]
    record(project, "dieline_net", {
        "net": net, "cut": outline["name"], "fold": creases["name"],
        "bounds": [round(x), round(y), round(net_w), round(net_h)],
        "panels": [{"name": label, "box": [round(bx + x), round(by + y), round(bw), round(bh)]}
                   for label, (bx, by, bw, bh) in boxes]})


def compile_command(cmd, args):
    """``vixl dieline-net box --width 60 --height 90 --depth 25 --unit mm``."""
    if cmd not in TYPES:
        return None
    from ...commands import Parser

    p = Parser(prog="vixl dieline-net", description="Draw a packaging net as cut and fold dielines.")
    p.add_argument("net", choices=list(NETS))
    for flag in ("width", "height", "depth", "flap", "tuck", "x", "y", "bleed"):
        p.add_argument(f"--{flag}", type=float)
    p.add_argument("--unit", choices=list(UNITS))
    p.add_argument("--panels", type=int)
    p.add_argument("--fold", choices=list(FOLDS))
    p.add_argument("--name")
    return {"type": cmd, **{k: v for k, v in vars(p.parse_args(args)).items() if v is not None}}

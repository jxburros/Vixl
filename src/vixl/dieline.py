"""Dielines: cut, fold and perforation strokes that stay apart from the artwork.

A dieline is an ordinary stroked shape layer with a ``dieline`` key: ``cut`` (the knife or cutter path),
``fold`` (a crease) or ``perf`` (a perforation). ``die-cut`` writes its cut line with it, the ``dieline``
operation marks layers you drew or adds a line through canvas points, and the print-templates plugin draws
whole nets (``dieline-net``). The key changes nothing on screen: the layer draws as the stroke it is.

What the key changes:

- **PDF export** (``PdfSeparations``). Each dieline is drawn in a named spot colour (a ``/Separation`` colour
  space: ``CutContour``, ``Crease`` and ``PerfCutContour`` unless the layer names its own ``dieline_spot``), set to
  overprint so it never knocks out the artwork under it, inside an optional content group (a PDF layer) of the same
  name. Cut and fold strokes are therefore on separate plates and separate layers from the artwork and from each
  other. A page that exports as one image still gets its dielines as vector strokes on top.
- **Export option** ``dielines`` (``filtered``): ``include`` (default), ``exclude`` (the artwork alone) or ``only``
  (the die drawing alone), for PDF, SVG and image exports.
- **The print check** (``check``): artwork that reaches a cut line has to continue the bleed distance past it
  (``dieline-bleed``); a dieline that would export as pixels (``dieline-flattened``) or that encloses nothing
  (``dieline-open``) is reported.
"""

from copy import copy, deepcopy
import re

import numpy as np

from .errors import require
from .model import finite

KINDS = ("cut", "fold", "perf")
SPOTS = {"cut": "CutContour", "fold": "Crease", "perf": "PerfCutContour"}
COLORS = {"cut": "#ec008c", "fold": "#00aeef", "perf": "#f7941d"}
LABELS = {"cut": "cut line", "fold": "fold line", "perf": "perforation"}
SPOT_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 _.\-]{0,62}$")
MODES = ("include", "exclude", "only")
MAX_POINTS = 2048
# Artwork within this many pixels inside a cut line counts as reaching it.
REACH = 2
# Pixels brighter than this in every channel are paper, not ink.
PAPER = 250
# The bleed analysis runs on a grid coarse enough that the bleed is about this many cells.
BLEED_CELLS = 12


def kind(layer):
    """``cut``, ``fold`` or ``perf`` for a dieline layer, else None."""
    value = layer.get("dieline")
    return value if value in KINDS else None


def spot_name(layer):
    return layer.get("dieline_spot") or SPOTS[kind(layer)]


def valid_spot(name, field="spot"):
    require(isinstance(name, str) and SPOT_NAME.match(name) and name not in ("All", "None"),
            "spot is a spot-colour name of 1-63 letters, digits, spaces, dots, hyphens or underscores "
            "(not All or None), e.g. CutContour", field=field)
    return name


def dash_for(role, canvas):
    """The dash pattern of a fold or perforation line, sized to the canvas so it reads at any resolution."""
    unit = max(6, round(max(canvas["width"], canvas["height"]) / 120))
    return {"fold": [unit, round(unit * 0.6)], "perf": [max(2, unit // 3), max(2, unit // 3)]}.get(role)


def style(layer, role, canvas, stroke=None, stroke_width=None):
    """Give ``layer`` the conventional look of its role: unfilled, a hairline in the role's colour, dashed for a
    fold and dotted for a perforation."""
    layer["fill"] = "transparent"
    layer.pop("fill_gradient", None)
    layer["stroke"] = stroke or COLORS[role]
    layer["stroke_width"] = stroke_width if stroke_width is not None else 1
    dash = dash_for(role, canvas)
    if dash:
        layer["dash"] = dash
    else:
        layer.pop("dash", None)


def line_layer(project, name, role, subpaths, *, stroke=None, stroke_width=None, spot=None, bleed=None):
    """A new dieline path layer through ``subpaths`` [(points, closed)] in canvas pixels. Returns the layer
    (not yet in the document: ``operations.append_layer`` adds it)."""
    from .model import new_layer
    from .operations import unique_name
    from .shape_catalog import poly

    require(role in KINDS, f"kind is one of {', '.join(KINDS)}", field="kind", allowed=list(KINDS))
    points = np.asarray([p for path, _ in subpaths for p in path], float)
    require(len(points) >= 2, "A dieline needs at least two points", field="points")
    width = 1 if stroke_width is None else finite(stroke_width, "stroke_width", 0.1, 100)
    # Room for the stroke: a straight fold line has no height of its own.
    pad = int(np.ceil(width)) + 1
    x0, y0 = np.floor(points.min(axis=0)) - pad
    x1, y1 = np.ceil(points.max(axis=0)) + pad
    w, h = int(x1 - x0), int(y1 - y0)
    data = " ".join(poly([(x - x0, y - y0) for x, y in path], closed) for path, closed in subpaths)
    layer = new_layer(unique_name(project, name), "shape", w, h, shape="path", path=data, path_view=[w, h],
                      x=int(x0), y=int(y0), role="decoration", dieline=role)
    style(layer, role, project.state["canvas"], stroke, width)
    if spot:
        layer["dieline_spot"] = valid_spot(spot)
    if bleed is not None:
        layer["dieline_bleed"] = finite(bleed, "bleed", 0, 1000)
    return layer


# ------------------------------------------------------------------------------------------------- operation

TYPES = ("dieline",)


def schemas(add):
    from .model import MAX_LAYERS
    from .schema import B, N, S, enum, field

    add("dieline", {
        "target": field(S, "One existing shape layer to mark as a dieline (ID or name)."),
        "targets": field({"type": "array", "items": S, "minItems": 1, "maxItems": MAX_LAYERS, "uniqueItems": True},
                         "Existing shape layers to mark as dielines (IDs or names). Pass targets (or target), or "
                         "points for a new line."),
        "points": field({"type": "array", "minItems": 2, "maxItems": MAX_POINTS,
                         "items": {"type": "array", "items": N, "minItems": 2, "maxItems": 2}},
                        "A new dieline through these canvas points [[x, y], ...]: two points are a straight fold "
                        "or cut, more a polyline."),
        "closed": field(B, "With points: close the polyline into an outline (default false)."),
        "kind": field(enum(*KINDS, "none"), "cut (default: the knife path), fold (a crease), perf (a perforation), "
                      "or none to make marked layers ordinary shapes again."),
        "name": field(S, "With points: the new layer's name (default cut-line, fold-line or perf-line)."),
        "spot": field(S, "Spot-colour name the line is exported under in PDF (default CutContour for cut, Crease "
                      "for fold, PerfCutContour for perf). Use the name your printer or cutter asks for."),
        "bleed": field({**N, "minimum": 0, "maximum": 1000}, "Cut lines: how far artwork must continue past this "
                       "line, in pixels, for the print check (default: the canvas bleed, else 1/8 inch at the canvas "
                       "dpi)."),
        "stroke": field(S, "Line color (default magenta #ec008c for cut, cyan #00aeef for fold, orange #f7941d "
                        "for perf)."),
        "stroke_width": field({**N, "minimum": 0.1, "maximum": 100}, "Line width in pixels (default 1)."),
        "restyle": field(B, "With targets: also give the layers the dieline look (no fill, the role's color, a "
                         "hairline, dashes for fold and perf). Default true; false keeps their appearance."),
    }, [], description="Mark shape layers as cut, fold or perforation dielines, or add a dieline through points. "
                       "PDF export keeps each kind on its own spot colour and layer; the print check verifies bleed "
                       "past cut lines.")


def execute(project, op):
    from .operations import append_layer
    from .selectors import record

    role = op.get("kind", "cut")
    require(role in (*KINDS, "none"), f"kind is one of {', '.join(KINDS)} or none", field="kind",
            allowed=[*KINDS, "none"])
    refs = list(op.get("targets") or ([op["target"]] if op.get("target") else []))
    points = op.get("points")
    require(bool(refs) != bool(points), "dieline takes targets (layers to mark) or points (a new line), one of them",
            field="targets")
    stroke_width = op.get("stroke_width")
    if stroke_width is not None:
        finite(stroke_width, "stroke_width", 0.1, 100)
    if op.get("stroke"):
        from .design import resolve_color
        from .render import color

        color(resolve_color(op["stroke"], project.state))
    if points:
        require(role != "none", "A new dieline is cut, fold or perf", field="kind")
        require(isinstance(points, list) and 2 <= len(points) <= MAX_POINTS, f"points is 2-{MAX_POINTS} [x, y] pairs",
                field="points")
        path = [(finite(p[0], "points", -1e6, 1e6), finite(p[1], "points", -1e6, 1e6)) for p in points]
        closed = bool(op.get("closed")) and len(path) > 2
        layer = line_layer(project, op.get("name") or f"{role}-line", role, [(path, closed)], stroke=op.get("stroke"),
                           stroke_width=stroke_width, spot=op.get("spot"), bleed=op.get("bleed"))
        append_layer(project, layer)
        project.state["active_layer"] = layer["id"]
        record(project, "dieline", {"layer": layer["name"], "kind": role, "spot": spot_name(layer), "created": True})
        return
    for key in ("closed", "name"):
        require(key not in op, f"{key} goes with points (a new line)", field=key)
    for ref in refs:
        layer = project.layer(ref)
        require(layer["type"] == "shape", f"{layer['name']!r} is a {layer['type']} layer; a dieline is a shape "
                "(a path, line, rectangle, ellipse ...). Draw the line as a shape, or pass points", field="targets")
        if role == "none":
            for key in ("dieline", "dieline_spot", "dieline_bleed"):
                layer.pop(key, None)
            record(project, "dieline", {"layer": layer["name"], "kind": None})
            continue
        layer["dieline"] = role
        if op.get("restyle", True):
            style(layer, role, project.state["canvas"], op.get("stroke") or (
                layer.get("stroke") if kind_color(layer) is None else None),
                  stroke_width if stroke_width is not None else layer.get("stroke_width"))
        else:
            if op.get("stroke"):
                layer["stroke"] = op["stroke"]
            if stroke_width is not None:
                layer["stroke_width"] = stroke_width
        layer.setdefault("role", "decoration")
        if "spot" in op:
            layer["dieline_spot"] = valid_spot(op["spot"])
        if "bleed" in op:
            layer["dieline_bleed"] = finite(op["bleed"], "bleed", 0, 1000)
        record(project, "dieline", {"layer": layer["name"], "kind": role, "spot": spot_name(layer)})


def kind_color(layer):
    """The role whose default colour the layer's stroke is, or None for a stroke of the user's own (or no stroke).
    Changing a layer's role then changes a default colour and keeps a chosen one."""
    stroke = layer.get("stroke")
    if not stroke or stroke == "transparent":
        return "unset"
    return next((role for role, value in COLORS.items() if value == str(stroke).lower()), None)


# ------------------------------------------------------------------------------------------------- views

def _copy(project, layers=None):
    view = copy(project)
    view.state = dict(project.state)
    view.state["layers"] = deepcopy(project.state["layers"]) if layers is None else layers
    view.state["canvas"] = dict(project.state["canvas"])
    return view


def hidden(project, ids):
    """A render copy of ``project`` with the layers ``ids`` hidden."""
    view = _copy(project)
    for layer in view.state["layers"]:
        if layer["id"] in ids:
            layer["visible"] = False
    return view


def filtered(project, mode):
    """The page view an export draws under the ``dielines`` option: everything (``include``), the artwork without
    its dielines (``exclude``), or the dielines alone on a transparent page (``only``)."""
    require(mode in MODES, f"dielines is one of {', '.join(MODES)}", field="dielines", allowed=list(MODES))
    layers = project.state["layers"]
    if mode == "include" or not any(kind(layer) for layer in layers):
        require(mode != "only", "This page has no dieline layers to export alone; mark them with the dieline "
                "operation (or draw them with die-cut or dieline-net)", field="dielines")
        return project
    if mode == "exclude":
        return hidden(project, {layer["id"] for layer in layers if kind(layer)})
    view = hidden(project, {layer["id"] for layer in layers if not kind(layer) and layer["type"] != "group"})
    view.state["canvas"]["background"] = "transparent"
    view.state.pop("lighting", None)
    return view


def flattened(layer, index, state=None):
    """Why a dieline layer cannot stay a vector stroke in PDF (a short reason), or None when it can."""
    from .pdf_export import PageBuilder

    if state is not None and state.get("lighting"):
        return "scene lighting"
    reason = PageBuilder.raster_reason(layer)
    parent = index.get(layer.get("parent"))
    while reason is None and parent is not None:
        reason = PageBuilder.raster_reason(parent)
        reason = reason and f"its group {parent['name']!r}: {reason}"
        parent = index.get(parent.get("parent"))
    return reason


def shown(layer, index):
    while layer is not None:
        if not layer.get("visible", True) or layer.get("opacity", 1) <= 0:
            return False
        layer = index.get(layer.get("parent"))
    return True


def separable(layers):
    """IDs of the visible dieline layers PDF can draw as vector strokes, and of the groups that hold them."""
    index = {layer["id"]: layer for layer in layers}
    lines, groups = set(), set()
    for layer in layers:
        if kind(layer) and shown(layer, index) and flattened(layer, index) is None:
            lines.add(layer["id"])
            parent = index.get(layer.get("parent"))
            while parent is not None:
                groups.add(parent["id"])
                parent = index.get(parent.get("parent"))
    return lines, groups


# ------------------------------------------------------------------------------------------------- PDF

class SpotPaint:
    """A page paint that draws every fill and stroke at full tint of one spot colour."""

    def __init__(self, base, resource):
        self.base, self.resource = base, resource
        self.space, self.steps = base.space, base.steps

    def components(self, rgba):
        return self.base.components(rgba)

    def fill(self, rgba):
        return f"/{self.resource} cs 1 scn"

    def stroke(self, rgba):
        return f"/{self.resource} CS 1 SCN"

    def image(self, writer, image, jpeg_quality=None):
        return self.base.image(writer, image, jpeg_quality)


class PdfSeparations:
    """The spot colours and optional content groups of one PDF export's dielines.

    One ``/Separation`` colour space and one optional content group (OCG) per spot name, shared by every page.
    The alternate colour (what a viewer or a printer without that plate shows) is the first such layer's stroke
    colour in the export's own colour space."""

    def __init__(self, writer, paint):
        self.writer, self.paint = writer, paint
        self.groups, self.spaces, self.counts = {}, {}, {}

    def open(self, builder, layer):
        """(operators that open the layer's group, its paint), or None for a layer that is not a dieline."""
        from .design import resolve_color
        from .pdf_writer import Name, Text
        from .render import color

        role = kind(layer)
        if role is None:
            return None
        name = spot_name(layer)
        if name not in self.groups:
            self.groups[name] = self.writer.add({"Type": Name("OCG"), "Name": Text(name),
                                                 "Intent": [Name("View"), Name("Design")]})
            rgba = color(resolve_color(layer.get("stroke") or COLORS[role], builder.view.state))
            if rgba[3] == 0:
                rgba = color(COLORS[role])
            cmyk = self.paint.space == "DeviceCMYK"
            self.spaces[name] = self.writer.add([
                Name("Separation"), Name(name), Name(self.paint.space),
                {"FunctionType": 2, "Domain": [0, 1], "C0": [0, 0, 0, 0] if cmyk else [1, 1, 1],
                 "C1": [round(c, 4) for c in self.paint.components(rgba)], "N": 1}])
        self.counts.setdefault(name, {"kind": role, "layers": 0})["layers"] += 1
        group = _resource(builder.properties, self.groups[name], "MC")
        space = _resource(builder.colorspaces, self.spaces[name], "CS")
        if "overprint" not in builder.states:
            # Overprint: the line prints on its own plate and leaves the artwork under it whole.
            builder.states["overprint"] = (f"Gs{len(builder.states) + 1}", self.writer.add(
                {"Type": Name("ExtGState"), "OP": True, "op": True, "OPM": 1}))
        return [f"/OC /{group} BDC", "q", f"/{builder.states['overprint'][0]} gs"], SpotPaint(builder.paint, space)

    def catalog(self):
        """The catalog's ``/OCProperties``, or None when no dieline was drawn."""
        from .pdf_writer import Name, Text

        if not self.groups:
            return None
        refs = list(self.groups.values())
        return {"OCGs": refs, "D": {"Name": Text("Dielines"), "Order": refs, "ON": refs, "BaseState": Name("ON")}}

    def summary(self):
        return {name: dict(entry) for name, entry in self.counts.items()}


def _resource(table, ref, prefix):
    name = next((n for n, r in table.items() if r is ref), None)
    if name is None:
        name = f"{prefix}{len(table) + 1}"
        table[name] = ref
    return name


# ------------------------------------------------------------------------------------------------- check

def bleed_for(layer, canvas):
    """The bleed a cut line asks for, in pixels: its own ``dieline_bleed``, else the canvas bleed, else 1/8 inch
    at the canvas dpi (72 without one)."""
    if layer.get("dieline_bleed") is not None:
        return float(layer["dieline_bleed"])
    if canvas.get("bleed"):
        return float(canvas["bleed"])
    return round((canvas.get("dpi") or 72) / 8, 1)


def interior(project, layer):
    """Boolean canvas mask of the area ``layer``'s outline encloses (it is drawn alone, filled)."""
    from .render import render

    view = _copy(project)
    view.state["canvas"]["background"] = "transparent"
    view.state.pop("lighting", None)
    for item in view.state["layers"]:
        if item["id"] == layer["id"]:
            item.update(fill="#000000", stroke="transparent", opacity=1.0, blend="normal", effects=[])
            for key in ("dash", "fill_gradient", "strokes", "width_profile", "marker_start", "marker_end", "styles"):
                item.pop(key, None)
        elif item["type"] != "group":
            item["visible"] = False
        else:
            item.update(opacity=1.0, blend="normal", effects=[])
    return np.asarray(render(view).getchannel("A")) >= 128


def _grow(mask, square):
    """``mask`` grown by one cell: 8 neighbours (``square``) or 4."""
    out = mask.copy()
    out[1:] |= mask[:-1]
    out[:-1] |= mask[1:]
    out[:, 1:] |= mask[:, :-1]
    out[:, :-1] |= mask[:, 1:]
    if square:
        out[1:, 1:] |= mask[:-1, :-1]
        out[1:, :-1] |= mask[:-1, 1:]
        out[:-1, 1:] |= mask[1:, :-1]
        out[:-1, :-1] |= mask[1:, 1:]
    return out


def bleed_gap(inside, ink, bleed):
    """Where artwork that reaches a cut line stops short of the bleed.

    ``inside`` is the area the cut encloses and ``ink`` the printed pixels, both canvas-sized. Every pixel of the
    ring within ``bleed`` outside the cut is assigned to its nearest stretch of the cut line; where artwork reaches
    that stretch (ink within ``REACH`` px inside it), the ring pixel has to be ink too. Outside the canvas nothing is
    ink. Returns ``(required, missing, box)``: ring pixels that need ink, how many lack it, and the canvas box around
    the missing ones (None when nothing is missing)."""
    step = max(1, int(bleed // BLEED_CELLS))
    pad = int(np.ceil(bleed)) + step
    inside = np.pad(inside, pad)[::step, ::step]
    ink = np.pad(ink, pad)[::step, ::step]
    reach = max(1, round(REACH / step))
    printed = ink & inside
    for _ in range(reach):
        printed = _grow(printed, True)
    outside = ~inside
    # Labels spread outward from the cut one cell at a time: 1 where artwork reaches the line, 2 where it does not.
    edge = _grow(outside, False) & inside
    reached, clear = edge & printed, edge & ~printed
    free = outside.copy()
    cells = max(1, int(round(bleed / step)))
    for number in range(cells):
        square = number % 2 == 1  # alternate 4- and 8-neighbour steps: an octagon, close to a round distance
        grown_reached = _grow(reached, square) & free
        grown_clear = _grow(clear, square) & free & ~grown_reached
        reached |= grown_reached
        clear |= grown_clear
        free &= ~(grown_reached | grown_clear)
    required = reached & outside
    missing = required & ~ink
    count = int(missing.sum())
    if not count:
        return int(required.sum()) * step * step, 0, None
    ys, xs = np.nonzero(missing)
    x0, y0 = int(xs.min()) * step - pad, int(ys.min()) * step - pad
    x1, y1 = (int(xs.max()) + 1) * step - pad, (int(ys.max()) + 1) * step - pad
    return int(required.sum()) * step * step, count * step * step, [x0, y0, x1 - x0, y1 - y0]


def check(project, issue):
    """The dieline findings of the ``print`` check, reported through ``issue`` (see ``checks.check_design``)."""
    from .geometry import compact_number, default_fill
    from .render import render

    state = project.state
    layers = state["layers"]
    index = {layer["id"]: layer for layer in layers}
    lines = [layer for layer in layers if kind(layer) and shown(layer, index)]
    if not lines:
        return
    for layer in lines:
        reason = flattened(layer, index, state)
        if reason:
            issue("print", "warning",
                  f"{layer['name']!r} is a {LABELS[kind(layer)]} but exports as pixels ({reason}), so a PDF cannot "
                  f"keep it on its {spot_name(layer)} separation; remove that from the dieline layer",
                  [layer], code="dieline-flattened", reason=reason)
        elif default_fill(layer) not in (None, "transparent", "none"):
            issue("print", "warning",
                  f"{layer['name']!r} is a {LABELS[kind(layer)]} with a fill; a dieline is a stroke. Set fill: "
                  "'transparent' (the dieline operation does it)", [layer], code="dieline-fill")
    cuts = [layer for layer in lines if kind(layer) == "cut"]
    if not cuts:
        return
    canvas = state["canvas"]
    art = hidden(project, {layer["id"] for layer in lines})
    art.state.pop("lighting", None)
    pixels = np.asarray(render(art).convert("RGBA"))
    ink = (pixels[..., 3] >= 128) & (pixels[..., :3].min(axis=2) < PAPER)
    for layer in cuts:
        bleed = bleed_for(layer, canvas)
        inside = interior(project, layer)
        if int(inside.sum()) < 16:
            issue("print", "info",
                  f"{layer['name']!r} is a cut line that encloses no area on the canvas, so bleed past it is not "
                  "checked (close the outline, or mark it fold or perf if it is not a cut)", [layer],
                  code="dieline-open")
            continue
        if bleed <= 0:
            continue
        required, missing, box = bleed_gap(inside, ink, bleed)
        # A gap shorter than the bleed itself (a corner, an antialiased edge) is not worth a finding.
        if missing <= bleed * bleed:
            continue
        amount = compact_number(bleed, 1)
        clipped = box[0] < 0 or box[1] < 0 or box[0] + box[2] > canvas["width"] or box[1] + box[3] > canvas["height"]
        issue("print", "warning",
              f"Artwork reaches the cut line {layer['name']!r} but does not continue {amount}px past it "
              f"({missing / max(1, required):.0%} of the bleed around it is bare"
              + ("; the cut is closer than the bleed to the canvas edge, so enlarge the canvas or move the cut in"
                 if clipped else "") + "). Extend the artwork past the cut, or keep it clear of the line",
              [layer], code="dieline-bleed", bleed=bleed, region=box, bare=round(missing / max(1, required), 4))

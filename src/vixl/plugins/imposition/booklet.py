"""Saddle-stitch imposition: a multi-page document in reader order becomes printer spreads.

``booklet-impose`` takes a saved .vixl whose pages are in reading order and lays them out two to a sheet side
so that the printed sheets, stacked, folded in half and stapled through the fold, read in order. With the page
count padded to a multiple of four (N), sheet k (counted from the outside, 0-based) carries pages N-2k and
2k+1 on its front and 2k+2 and N-2k-1 on its back, left to right. The result is a print PDF with two pages
per sheet (front, then back) and/or an editable sheet document whose cells are live ``link`` layers to the
source pages, built by the same sheet, mark and PDF code as ``merge-impose``.

Pages on one side meet at the fold, so there is no bleed on the spine edge. Creep compensation moves the pages of
inner sheets toward the fold (the part that crosses it is cropped), because inner sheets stick out at the fore
edge of the folded booklet and lose that much when it is trimmed.
"""

import math
from pathlib import Path

from ...errors import VixlError, require
from ...model import new_layer
from . import imposition as base

ACTIONS = {"booklet-impose": ({"source", "pages", "sheet", "output", "sheet_document", "creep", "flip", "fold_marks",
                               "blanks", "dry_run", "replace"}, set())}
SUMMARIES = {"booklet-impose": "Impose a multi-page document as a saddle-stitched booklet: reader-order pages onto "
                               "printer spreads (signature order, creep, fold and crop marks) as a vector PDF or sheet document."}

SHEET_KEYS = tuple(key for key in base.SHEET_KEYS if key not in ("cols", "rows", "gutter", "order"))
SLUG_FIELDS = ("source", "sheet", "sheets", "side", "left", "right", "page", "pages")
FLIPS = ("short", "long")
BLANKS = ("end", "before-last")

FIELD_TYPES = {
    "source": {**base.PATH, "description": "The multi-page .vixl in reader order (default: the open document)."},
    "pages": {"type": ["string", "array"], "items": {"type": ["string", "integer"]},
              "description": "The pages to impose, in reading order: names, numbers or ranges (\"1-8,back\"). "
              "Default: every page that is not hidden."},
    "sheet": {"type": "object", "description": "The press sheet: size (a named paper size) or width/height/unit, "
              "orientation (default: the way the spread lies, landscape for upright pages), dpi, margin, bleed, crop_marks, "
              "registration, slug, align, background. Lengths are in the sheet's unit. Without a size the sheet is the spread (two pages side by side) plus room for the marks. "
              "A sheet side always holds two pages, so cols, rows, gutter and order are not accepted."},
    "output": {**base.PATH, "description": "The print PDF (.pdf): two pages per sheet, front then back. With a "
               ".vixl path, the editable sheet document."},
    "sheet_document": {**base.PATH, "description": "Also write the editable sheet document (.vixl): one page per "
                       "sheet side, one live link per booklet page."},
    "creep": {"type": "number", "minimum": 0, "default": 0,
              "description": "Creep (shingling) compensation in the sheet's unit: how far the pages of the innermost "
              "sheet move toward the fold. Sheets in between move in proportion; the outermost sheet does not move."},
    "flip": {"type": "string", "enum": list(FLIPS), "default": "short",
             "description": "The edge the printer turns the sheet on for the second side. short (the usual booklet "
             "setting for a landscape spread) keeps backs upright; long rotates every back side by 180°."},
    "fold_marks": {"type": "boolean", "default": True,
                   "description": "Keep the marks at the fold (fold-top, fold-bottom) among the crop marks."},
    "blanks": {"type": "string", "enum": list(BLANKS), "default": "end",
               "description": "Where the blank pages go when the page count is not a multiple of four: after the last "
               "page, or before it so the last page stays the back cover."},
    "dry_run": {"type": "boolean", "description": "Return the page plan and layout without writing."},
    "replace": {"type": "boolean", "description": "Overwrite existing outputs."},
}


def signature(count, blanks="end"):
    """The saddle-stitch page plan for ``count`` reader pages: ``(sheets, total, blank numbers)``. ``sheets`` is
    [{"front": [left, right], "back": [left, right]}] from the outermost sheet in; entries are 1-based positions in
    the reader order (``None`` for a blank), ``total`` is the count padded to a multiple of four and the blank
    numbers are the booklet page numbers that stay empty."""
    require(isinstance(count, int) and not isinstance(count, bool) and count >= 1, "A booklet needs at least one page",
            field="pages")
    require(blanks in BLANKS, f"blanks must be one of {', '.join(BLANKS)}", field="blanks")
    reader = list(range(1, count + 1))
    padding = [None] * (-count % 4)
    reader = reader[:-1] + padding + reader[-1:] if blanks == "before-last" and count > 1 else reader + padding
    total = len(reader)
    sheets = [{"front": [reader[total - 2 * k - 1], reader[2 * k]], "back": [reader[2 * k + 1], reader[total - 2 * k - 2]]}
              for k in range(total // 4)]
    return sheets, total, [number for number, page in enumerate(reader, 1) if page is None]


def creep_shifts(creep, sheets):
    """How far each sheet's pages move toward the fold, outermost first: none for the outer sheet, ``creep`` for the
    innermost, evenly spaced between."""
    return [creep * k / (sheets - 1) if sheets > 1 else 0.0 for k in range(sheets)]


def place(plan, col, shift=0.0, rotated=False):
    """One booklet page on a sheet side: ``(layer box, source crop)``. ``col`` 0 is left of the fold and 1 right
    of it. The page keeps its bleed on the three outer edges and none at the fold; ``shift`` (sheet pixels) moves it
    toward the fold, cropping what crosses. ``rotated`` pages are drawn turned by 180°, so the crop is mirrored."""
    (ox, oy), (tw, th), bleed = plan["origin"], plan["trim"], plan["bleed"]
    fold = ox + tw
    # The page's trim box after the shift, and the part of it (with bleed) that is drawn.
    x = ox + col * tw + (shift if col == 0 else -shift)
    edges = (x - bleed, oy - bleed, fold, oy + th + bleed) if col == 0 else (fold, oy - bleed, x + tw + bleed, oy + th + bleed)
    x0, y0, x1, y1 = (math.floor(v + 0.5) for v in edges)
    scale, tb = plan["scale"], plan["bleed_t"]
    trim_w, trim_h = plan["trim_t"]
    full_w, full_h = trim_w + 2.0 * tb, trim_h + 2.0 * tb
    left, top, right, bottom = tb + (x0 - x) / scale, tb + (y0 - oy) / scale, tb + (x1 - x) / scale, tb + (y1 - oy) / scale
    if rotated:
        left, top, right, bottom = full_w - right, full_h - bottom, full_w - left, full_h - top
    crop = [max(0.0, left), max(0.0, top), min(full_w, right), min(full_h, bottom)]
    return (x0, y0, x1 - x0, y1 - y0), crop


def booklet_spec(spec):
    """The sheet spec of a booklet as a two-up ``merge-impose`` spec. Grid keys are refused: a side holds two pages."""
    require(spec is None or isinstance(spec, dict), "sheet must be an object", field="sheet")
    spec = dict(spec or {})
    grid = sorted(set(spec) & {"cols", "rows", "gutter", "order"})
    require(not grid, f"A booklet sheet side always holds two pages that meet at the fold, so sheet.{grid[0] if grid else ''} "
            f"is not accepted; sheet takes {', '.join(SHEET_KEYS)}", field="sheet." + (grid[0] if grid else ""),
            allowed=list(SHEET_KEYS))
    return {**spec, "cols": 2, "rows": 1, "gutter": 0}


def layout(canvas, spec):
    """The two-up plan for a booklet page ``canvas``. Without a paper size the sheet is the spread plus margins that
    hold the marks (and the slug text)."""
    from ...sizes import UNIT_INCHES, to_pixels

    spec = booklet_spec(spec)
    if "size" in spec or "width" in spec or "height" in spec:
        if "size" in spec and spec.get("orientation") is None:
            # A named sheet lies the way the spread does: two upright pages side by side make a landscape sheet.
            bleed = canvas.get("bleed", 0)
            spec["orientation"] = "landscape" if 2 * (canvas["width"] - 2 * bleed) >= canvas["height"] - 2 * bleed else "portrait"
        try:
            return base.layout(canvas, spec, SLUG_FIELDS)
        except VixlError as exc:
            if exc.details.get("field") not in ("sheet.cols", "sheet.rows"):
                raise
            raise VixlError("invalid_request", "The spread (two pages side by side) does not fit inside the margins of this "
                            "sheet; choose a larger sheet or the other orientation, lower margin (the marks need room), or "
                            "leave the size out for a sheet made to fit (dry_run reports its size)",
                            field="sheet.size") from exc
    unit = spec.get("unit") or (canvas.get("physical") or {}).get("unit")
    unit = unit if unit in base.UNITS else "in"
    dpi = base.finite(spec.get("dpi", 300), "dpi", 36, 2400)
    ppu = to_pixels(1, unit, dpi)
    bleed_t = canvas.get("bleed", 0)
    scale = dpi / canvas["dpi"] if canvas.get("dpi") else 1.0
    trim = ((canvas["width"] - 2 * bleed_t) * scale / ppu, (canvas["height"] - 2 * bleed_t) * scale / ppu)
    inch = UNIT_INCHES["in"] / UNIT_INCHES[unit]
    # A first pass on a roomy sheet finds the margins the marks need; the second sizes the sheet to them.
    roomy = base.layout(canvas, {**spec, "unit": unit, "width": 2 * trim[0] + 8 * inch, "height": trim[1] + 8 * inch}, SLUG_FIELDS)
    if "margin" in spec:
        top, right, bottom, left = (value / ppu for value in roomy["margins"])
    else:
        marks = roomy["marks"]
        margin = roomy["margins"][0] / ppu
        if marks["slug"]:
            margin = max(margin, (marks["need"] if marks["crop"] else 0) / ppu + 0.25 * inch)
        top = right = bottom = left = margin
        spec["margin"] = margin
    return base.layout(canvas, {**spec, "unit": unit, "width": 2 * trim[0] + left + right, "height": trim[1] + top + bottom},
                       SLUG_FIELDS)


def reader_pages(project, pages):
    """The source's pages in reading order as link ``source_page`` references (``[None]`` for a document without
    pages), and their names for reports."""
    from ...pages import find_page, page_list, parse_pages

    state = project.state
    if not state.get("pages"):
        require(pages is None, "The source has no pages, so pages cannot choose any", field="pages")
        return [None], ["page-1"]
    require(pages is None or isinstance(pages, (str, list)), "pages lists page numbers, ranges (2-4) or names", field="pages")
    records = [find_page(state, ref, "pages") for ref in parse_pages(pages)] if pages is not None else page_list(project, False)
    require(records, "No pages to impose (every page is hidden)", field="pages")
    names = [record["name"] for record in state["pages"]]
    # A name is the readable reference; an id is used only where two pages share a name.
    return [record["name"] if names.count(record["name"]) == 1 else record["id"] for record in records], \
        [record["name"] for record in records]


def build(session, plan, sides, refs, source, revision, size, path=None):
    """The sheet document: a page per sheet side with a ``link`` layer per booklet page, marks and slug text.
    ``sides`` are the entries of the report's plan."""
    from ...links import stored_source

    project = base.sheet_project(session, plan, path)
    cell_source = stored_source(project, session.resolve(source))
    spec, ppu = plan["spec"], plan["ppu"]
    shapes = base.mark_shapes(plan, 2, 1)
    fold = {"crop-top-2": "fold-top", "crop-bottom-2": "fold-bottom"}
    shapes = [(fold.get(name, name), *rest) for name, *rest in shapes if spec["fold_marks"] or name not in fold]
    records = []
    for side in sides:
        layers = []
        for col, number in enumerate((side["left"], side["right"])):
            if number is None:
                continue
            box, crop = place(plan, col, side["creep"] * ppu, side["rotated"])
            layer = new_layer(f"page-{number}", "link", box[2], box[3], source=cell_source, fit="stretch",
                              crop=[int(v) if float(v).is_integer() else round(v, 6) for v in crop],
                              variables={}, source_hash=revision, source_size=list(size))
            layer["x"], layer["y"] = box[0], box[1]
            if side["rotated"]:
                layer["rotation"] = 180
            if refs[number - 1] is not None:
                layer["source_page"] = refs[number - 1]
            layers.append(layer)
        layers += base.mark_layers(plan, shapes)
        if spec["slug"]:
            layers.append(base.slug_layer(project, plan, spec["slug"].format_map(
                {"source": Path(source).stem, "sheet": side["sheet"], "sheets": len(sides) // 2, "side": side["side"],
                 "left": side["left"] or "blank", "right": side["right"] or "blank", "page": side["page"],
                 "pages": len(sides)})))
        records.append((f"sheet-{side['sheet']}-{side['side']}", layers))
    return base.set_sheets(project, records)


def run(session, document, request):
    """Plan, lay out and write a booklet. ``document`` is the loaded source Project: a saved document inside the
    workspace. Returns the report."""
    from ...links import prepare
    from ...pages import MAX_PAGES as PAGE_LIMIT

    require(getattr(document, "path", None) is not None, "The source must be a saved .vixl document", field="source")
    try:
        source = session.relative(Path(document.path).resolve())
    except ValueError as exc:
        raise VixlError("forbidden", "The source is outside the workspace; imposition runs inside one workspace",
                        field="source") from exc
    request = dict(request)
    for field in ("dry_run", "replace", "fold_marks"):
        require(type(request.get(field, False)) is bool, f"{field} must be true or false", field=field)
    flip, blanks = request.get("flip") or "short", request.get("blanks") or "end"
    require(flip in FLIPS, f"flip must be one of {', '.join(FLIPS)}", field="flip")
    require(blanks in BLANKS, f"blanks must be one of {', '.join(BLANKS)}", field="blanks")
    creep = request.get("creep") or 0
    require(isinstance(creep, (int, float)) and not isinstance(creep, bool) and math.isfinite(creep) and creep >= 0,
            "creep is a length of 0 or more, in the sheet's unit", field="creep")
    replace = request.get("replace", False)
    outputs = base._outputs(session, request, replace or request.get("dry_run", False))
    require(request.get("dry_run") or outputs, "Give output (a .pdf or .vixl) or sheet_document, or dry_run to only plan",
            field="output")
    refs, names = reader_pages(document, request.get("pages"))
    sheets, total, blank = signature(len(refs), blanks)
    limit = min(base.MAX_PAGES, PAGE_LIMIT)
    require(2 * len(sheets) <= limit, f"{len(refs)} pages need {2 * len(sheets)} sheet sides; at most {limit} are supported",
            "resource_limit", field="pages")
    host = base._host(session)
    prepared = prepare(host, {"id": "booklet", "name": "booklet", "source": source, "source_page": refs[0], "variables": {}})
    plan = layout({**document.state["canvas"], "width": prepared.size[0], "height": prepared.size[1]}, request.get("sheet"))
    plan["spec"]["fold_marks"] = request.get("fold_marks", True)
    ppu, unit = plan["ppu"], plan["unit"]
    require(creep * ppu <= plan["trim"][0] / 4, f"creep of {creep} {unit} is more than a quarter of the "
            f"{plan['trim'][0] / ppu:.4g} {unit} page width; it is the total shift of the innermost sheet (typically the "
            "paper thickness times the number of sheets)", field="creep")
    shifts = creep_shifts(creep, len(sheets))
    sides = []
    for k, sheet in enumerate(sheets):
        for side in ("front", "back"):
            left, right = sheet[side]
            rotated = side == "back" and flip == "long"
            if rotated:
                left, right = right, left
            sides.append({"page": len(sides) + 1, "sheet": k + 1, "side": side, "left": left, "right": right,
                          "creep": round(shifts[k], 6), "rotated": rotated})
    warnings = []
    if blank:
        warnings.append({"code": "blank_pages", "message": f"{len(refs)} pages are not a multiple of four, so booklet "
                         f"page(s) {', '.join(map(str, blank))} of {total} stay blank"
                         + ("; blanks: 'before-last' keeps the last page as the back cover" if blanks == "end" else "")})
    if plan["template_dpi"] is None:
        warnings.append({"code": "source_dpi", "message": "The source has no dpi, so its pages are placed at one pixel per "
                         "sheet pixel; make it from a print size or give it a dpi for a predictable size"})
    if creep and plan["bleed"] <= 0:
        warnings.append({"code": "creep_without_bleed", "message": "The pages have no bleed, so creep leaves a strip of "
                         "sheet colour at the fore edge of inner sheets; it is trimmed off when the booklet is cut flush"})
    info = base.describe(plan, len(refs), len(sides))
    info["marks"]["fold_marks"] = bool(plan["marks"]["crop"] and plan["spec"]["fold_marks"])
    for key in ("gutter", "order", "per_page"):
        info["grid"].pop(key)
    info.pop("copies")
    report = {"source": source, "source_pages": len(refs), "booklet_pages": total, "blank_pages": blank,
              "sheets": len(sheets), "pages": len(sides), "flip": flip, "creep": creep, "unit": unit,
              "page_names": names if len(names) <= 200 else names[:200], "plan": sides, "layout": info, "warnings": warnings}
    if request.get("dry_run"):
        report["dry_run"] = True
        return report
    sheet = build(session, plan, sides, refs, source, prepared.revision, prepared.size, outputs.get("sheet_document"))
    return base.write_outputs(session, sheet, outputs, plan, f"{Path(source).stem} (booklet)",
                              f"Impose {len(refs)} pages of {Path(source).name} as a booklet", bool(replace), report)


def dispatch(session, request, document=None):
    """The ``booklet-impose`` workflow action."""
    try:
        request = dict(request)
        with session.project(document=request.pop("source", None) or document) as project:
            loaded = project.clone()
        return run(session, loaded, request)
    except (KeyError, TypeError, ValueError, OverflowError) as exc:
        raise VixlError("invalid_request", f"Invalid booklet-impose request: {exc!r}",
                        suggestions=["See vixl_reference('workflows') actions['booklet-impose'].properties"]) from exc


def command(project, args, limits):
    """``vixl booklet [SOURCE.vixl] --out booklet.pdf …`` with the current folder as the workspace."""
    from ...commands import Parser
    from ...interfaces import Session

    p = Parser(prog="vixl booklet", description="Impose a multi-page document as a saddle-stitched booklet")
    p.add_argument("--out", "--output", dest="output", help="The print PDF (.pdf) or the sheet document (.vixl)")
    p.add_argument("--sheet-document", dest="sheet_document", help="Also write the editable sheet document (.vixl)")
    p.add_argument("--pages", help="Pages in reading order: names, numbers or ranges (default: all that are not hidden)")
    p.add_argument("--creep", type=float, help="Shift of the innermost sheet toward the fold, in the sheet's unit")
    p.add_argument("--flip", choices=FLIPS, help="The edge the printer turns the sheet on (default short)")
    p.add_argument("--blanks", choices=BLANKS, help="Where padding pages go (default end)")
    p.add_argument("--no-fold-marks", dest="fold_marks", action="store_false", default=None)
    p.add_argument("--size", help="Named paper size (default: the spread plus room for the marks)")
    p.add_argument("--orientation", choices=["portrait", "landscape"])
    p.add_argument("--unit", choices=base.UNITS, help="Unit for lengths (default: the size's)")
    p.add_argument("--dpi", type=float)
    p.add_argument("--margin", type=float)
    p.add_argument("--bleed", help="A length, or 'template' (default) for the bleed the source was made with")
    p.add_argument("--crop-marks", dest="crop_marks", action="store_true", default=None)
    p.add_argument("--no-crop-marks", dest="crop_marks", action="store_false")
    p.add_argument("--registration", action="store_true", default=None)
    p.add_argument("--slug", help="Bottom-margin text: " + " ".join("{" + key + "}" for key in SLUG_FIELDS))
    p.add_argument("--align", choices=["center", "top-left"])
    p.add_argument("--background")
    p.add_argument("--dry-run", dest="dry_run", action="store_true", default=None)
    p.add_argument("--replace", action="store_true", default=None)
    a = {key: value for key, value in vars(p.parse_args(args)).items() if value is not None}
    sheet = {key: a.pop(key) for key in SHEET_KEYS if key in a and key != "bleed"}
    if "bleed" in a:
        value = a.pop("bleed")
        sheet["bleed"] = value if value == "template" else float(value)
    if sheet:
        a["sheet"] = sheet
    return run(Session(None, limits, workspace=Path.cwd()), project, a)

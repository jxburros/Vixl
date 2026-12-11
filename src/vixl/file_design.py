"""Design checks on files Vixl did not make: a PDF from Canva, an SVG or JSON of a Figma frame.

``vixl check-file FILE --design`` reads the file through the existing importers into a temporary document per
page, runs the document design checks on it (contrast, bounds, safe area) plus a smallest-text-size rule, and
reports each finding against the *source*: the page and the element (its text, its id when the file names one,
its box in the file's own units). Nothing is written, and the temporary layer ids never leave this module.

A delivery spec carries the design settings under ``design`` (``DESIGN_FIELDS``), so one preset name is a whole
profile: file requirements and design rules. Only files with real elements can be measured: a PNG or JPEG holds
pixels, and a PowerPoint file is not imported, so their report says the design part was not measured instead of
passing it.
"""

import json
from pathlib import Path
import re

from .errors import VixlError, require

CHECK = "design"
MAX_PAGES = 50  # pages imported and checked per file
MAX_TEXT = 48  # characters of an element's text quoted in a finding
ELEMENT = "element"  # name prefix of imported layers the source did not name
DESIGN_CHECKS = ("bounds", "contrast", "safe_area", "text_size", "color_vision")
DEFAULT_CHECKS = ("bounds", "contrast", "safe_area", "text_size")
DESIGN_FIELDS = {
    "checks": f"Design checks to run: {', '.join(DESIGN_CHECKS)} (default: {', '.join(DEFAULT_CHECKS)})",
    "min_contrast": "Smallest text contrast ratio for every text size (default: WCAG AA, 4.5:1 and 3:1 for large text)",
    "safe_area": "Margin text must keep from the trim edge: file units (PDF points, SVG px), '5%' or a length "
                 "such as '0.25in'",
    "min_text": "Smallest text size: file units (PDF points, SVG px) or a length such as '6pt'",
    "reference_width": "The page width min_text is written for; on a page of another width it scales with the width",
    "no_text_in_bleed": "true: text past the PDF's trim line is a finding (default true when the PDF has bleed)",
}
SOURCES = ("pdf", "svg", "figma")
UNMEASURED = {
    "raster": "an image file holds pixels, not text and shapes: check the PDF or SVG export of the same design",
    "pptx": "PowerPoint files are not imported: check the deck's PDF export",
}
ADVICE = re.compile(r"(; if that is deliberate|\. If the faint text is deliberate|; only matters|; mark it with|"
                    r" \(intentional crop or bleed\)).*$", re.S)
UNITS_PT = {"pt": 1.0, "in": 72.0, "mm": 72 / 25.4, "cm": 72 / 2.54, "px": 0.75}
LENGTH = re.compile(r"^\s*(\d+(?:\.\d+)?)\s*(pt|in|mm|cm|px)\s*$")


def validate(design):
    """Check a spec's ``design`` block; errors name the field and list the choices."""
    require(isinstance(design, dict), "spec.design is an object of design-check settings", field="spec.design")
    unknown = sorted(set(design) - set(DESIGN_FIELDS))
    require(not unknown, f"Unknown design field {unknown[0]!r}. Fields: {', '.join(DESIGN_FIELDS)}" if unknown else "",
            field=f"spec.design.{unknown[0]}" if unknown else None, allowed=list(DESIGN_FIELDS))
    checks = design.get("checks")
    require(checks is None or (isinstance(checks, list) and checks and set(checks) <= set(DESIGN_CHECKS)),
            f"spec.design.checks is a list of {', '.join(DESIGN_CHECKS)}", field="spec.design.checks",
            allowed=list(DESIGN_CHECKS))
    for key in ("min_contrast", "reference_width"):
        value = design.get(key)
        require(value is None or (isinstance(value, (int, float)) and not isinstance(value, bool) and value > 0),
                f"spec.design.{key} is a positive number", field=f"spec.design.{key}")
    for key in ("safe_area", "min_text"):
        value = design.get(key)
        if value is None:
            continue
        number = isinstance(value, (int, float)) and not isinstance(value, bool) and value >= 0
        percent = key == "safe_area" and isinstance(value, str) and re.fullmatch(r"\d+(\.\d+)?%", value.strip())
        require(number or percent or (isinstance(value, str) and LENGTH.match(value)),
                f"spec.design.{key} is a number in file units" + (", a percentage" if key == "safe_area" else "")
                + " or a length such as '6pt' or '0.25in'", field=f"spec.design.{key}")
    require(design.get("no_text_in_bleed") is None or isinstance(design["no_text_in_bleed"], bool),
            "spec.design.no_text_in_bleed is true or false", field="spec.design.no_text_in_bleed")


def describe(design):
    """One line saying what a ``design`` block checks, for ``check-file --list``."""
    if not design:
        return "contrast (WCAG AA) and elements cut off by the page"
    checks = design.get("checks") or DEFAULT_CHECKS
    parts = []
    if "contrast" in checks:
        parts.append(f"text contrast at least {design['min_contrast']:g}:1" if design.get("min_contrast")
                     else "text contrast (WCAG AA: 4.5:1, 3:1 for large text)")
    if "color_vision" in checks:
        parts.append("contrast under colour-vision deficiency")
    if "text_size" in checks and design.get("min_text") is not None:
        size = design["min_text"]
        parts.append(f"text at least {size if isinstance(size, str) else f'{size:g}'}"
                     + (f" on a {design['reference_width']:g}-wide page" if design.get("reference_width") else ""))
    if "safe_area" in checks and design.get("safe_area") is not None:
        parts.append(f"text kept {design['safe_area']} inside the edge")
    if design.get("no_text_in_bleed"):
        parts.append("no text in the bleed")
    if "bounds" in checks:
        parts.append("nothing cut off by the page")
    return "; ".join(parts)


def source_format(path, data, facts=None):
    """``pdf``, ``svg`` or ``figma`` when the file can be imported for design checks; else the reason group
    (``raster``, ``pptx``) or ``None``."""
    fmt = (facts or {}).get("content_format") or (facts or {}).get("format") or Path(path).suffix.lower().lstrip(".")
    if fmt in ("pdf", "svg"):
        return fmt
    if fmt == "json" or Path(path).suffix.lower() == ".json":
        try:
            document = json.loads(data).get("document")
        except (ValueError, AttributeError):
            return None
        return "figma" if isinstance(document, dict) and isinstance(document.get("children"), list) else None
    if fmt == "pptx":
        return "pptx"
    from .export_checks import RASTER, SAME

    return "raster" if SAME.get(fmt, fmt) in RASTER else None


def _length(value, scale, base=None):
    """A design length in canvas pixels. Numbers are file units, ``scale`` canvas pixels each; unit strings go
    through points (``scale`` pixels per point in a PDF; an SVG pixel is 0.75 pt)."""
    if isinstance(value, str):
        value = value.strip()
        if value.endswith("%"):
            return float(value[:-1]) * base / 100
        number, unit = LENGTH.match(value).groups()
        return float(number) * UNITS_PT[unit] * scale["point"]
    return float(value) * scale["unit"]


def _label(layer, named):
    kind = layer["type"]
    if kind == "text":
        text = " ".join(str(layer.get("text") or "").split())
        text = text if len(text) <= MAX_TEXT else text[:MAX_TEXT - 1] + "…"
        label = f"text “{text}”"
    else:
        label = {"shape": "shape", "image": "image", "group": "group"}.get(kind, kind)
    return f"{label} ({layer['name']})" if named else label


class _Page:
    """One imported page: the temporary document, its elements by layer name, and the unit conversion."""

    def __init__(self, project, number, unit, scale, substituted):
        from .spatial import canvas_boxes

        self.project, self.number, self.unit, self.scale = project, number, unit, scale
        self.substituted = substituted
        boxes = canvas_boxes(project)
        self.by_name, self.by_id = {}, {}
        for layer in project.state["layers"]:
            named = not re.fullmatch(rf"{ELEMENT}(-[a-z]+)?(-\d+)?", layer["name"])
            box = boxes.get(layer["id"])
            element = {"page": number, "kind": layer["type"], "label": _label(layer, named)}
            if named:
                element["id"] = layer["name"]
            if layer["type"] == "text":
                element["text"] = " ".join(str(layer.get("text") or "").split())[:200]
            if box is not None:
                element["box"] = [round(v / scale["unit"], 2) for v in box]
                element["unit"] = unit
            self.by_name[layer["name"]] = element
            self.by_id[layer["id"]] = (layer, box)

    def where(self, element):
        box = element.get("box")
        spot = f" at {box[0]:g}, {box[1]:g} {self.unit}" if box else ""
        return f"{element['label']}{spot}"


def _import(data, fmt, number, limits, options):
    """Import page ``number`` of the file into a new temporary document. Returns ``(project, result, scale)``."""
    from .imports import import_document
    from .project import Project

    if fmt == "svg":
        from .imports import sanitize_svg

        _, width, height = sanitize_svg(data, limits)
        project = Project(max(1, round(width)), max(1, round(height)), "#ffffff", limits=limits, workspace_fonts=False)
        result = import_document(project, data, "svg", name=ELEMENT, svg_mode="auto")
        return project, result, {"unit": 1.0, "point": 4 / 3}
    project = Project(10, 10, limits=limits, workspace_fonts=False)
    if fmt == "figma":
        result = import_document(project, data, "figma", page=number, **options)
        return project, result, {"unit": 1.0, "point": 4 / 3}
    result = import_document(project, data, "pdf", name=ELEMENT, page=number, svg_mode="auto")
    k = float(result.get("scale") or 1.0)
    return project, result, {"unit": k, "point": k}


def _trim_insets(facts, number, scale):
    """Canvas-pixel insets of the PDF page's TrimBox inside its page box, or ``None`` when the page has no bleed."""
    for page in (facts or {}).get("page_boxes") or []:
        if page.get("number") != number or not page.get("trim_box") or not page.get("media_box"):
            continue
        ml, mb, mr, mt = page["media_box"]
        tl, tb, tr, tt = page["trim_box"]
        insets = [tl - ml, mt - tt, mr - tr, tb - mb]
        if max(insets) > 0.5:
            return [max(0.0, v) * scale["point"] for v in insets]
    return None


def _inside(box, area):
    return (box[0] >= area[0] - 0.5 and box[1] >= area[1] - 0.5 and box[0] + box[2] <= area[0] + area[2] + 0.5
            and box[1] + box[3] <= area[1] + area[3] + 0.5)


def _check_page(page, design, trim):
    from .checks import check_design

    project = page.project
    width, height = project.state["canvas"]["width"], project.state["canvas"]["height"]
    checks = list(design.get("checks") or DEFAULT_CHECKS)
    bleed = trim or [0.0, 0.0, 0.0, 0.0]
    margin = design.get("safe_area")
    trim_width, trim_height = width - bleed[0] - bleed[2], height - bleed[1] - bleed[3]
    safe = None
    if "safe_area" in checks and (margin is not None or trim):
        inset = (0.0, 0.0) if margin is None else (_length(margin, page.scale, trim_width),
                                                  _length(margin, page.scale, trim_height))
        safe = {"left": bleed[0] + inset[0], "top": bleed[1] + inset[1], "right": bleed[2] + inset[0],
                "bottom": bleed[3] + inset[1]}
    # The imported document carries no intent of its own: its size preset's safe area must not apply.
    project.state["canvas"].pop("safe", None)
    names = [name for name in ("bounds", "contrast", "color_vision") if name in checks]
    if safe is not None:
        names.append("safe_area")
    report = check_design(project, checks=names, safe_area=safe, min_contrast=design.get("min_contrast"),
                          thumbnail_width=None, repairs=False, waivers=False) if names else {"issues": []}
    issues = []
    safe_box = (safe["left"], safe["top"], width - safe["left"] - safe["right"],
                height - safe["top"] - safe["bottom"]) if safe else None
    trim_box = (bleed[0], bleed[1], trim_width, trim_height)
    for found in report["issues"]:
        if found.get("severity") == "info":
            continue
        elements = [page.by_name[name] for name in found.get("layers") or [] if name in page.by_name]
        check, code = found["check"], found.get("code")
        if check in ("bounds", "safe_area"):
            # Shapes and photos run to the edge on purpose; a page edge or margin matters for text.
            elements = [e for e in elements if e["kind"] == "text"]
            if not elements:
                continue
            # A substituted font changes the drawn width, so the source's own text box decides.
            area = safe_box if check == "safe_area" else (0, 0, width, height)
            if page.substituted and all(e.get("box") and _inside([v * page.scale["unit"] for v in e["box"]], area)
                                        for e in elements):
                continue
        message = ADVICE.sub("", found["message"])
        for name in sorted(found.get("layers") or [], key=len, reverse=True):
            if name in page.by_name:
                message = message.replace(repr(name), page.where(page.by_name[name]))
        if check == "safe_area" and trim and design.get("no_text_in_bleed", True) and any(
                e.get("box") and not _inside([v * page.scale["unit"] for v in e["box"]], trim_box) for e in elements):
            code = "text-in-bleed"
            message = f"{page.where(elements[0])} runs past the trim line into the bleed, where it is cut off"
        issues.append(_issue(page, check, code or check, found["severity"], message, elements,
                             **{key: found[key] for key in ("ratio", "required") if key in found}))
    smallest = design.get("min_text")
    if "text_size" in checks and smallest is not None:
        floor = _length(smallest, page.scale)
        if design.get("reference_width"):
            # The size is a share of the reference page's width, in whichever unit the two are written in.
            share = (float(LENGTH.match(smallest)[1]) * UNITS_PT[LENGTH.match(smallest)[2]]
                     if isinstance(smallest, str) else float(smallest)) / design["reference_width"]
            floor = share * trim_width
        for layer, _box in page.by_id.values():
            size = layer.get("size")
            if layer["type"] != "text" or not layer.get("visible", True) or not isinstance(size, (int, float)):
                continue
            if size + 0.05 < floor:
                element = page.by_name[layer["name"]]
                issues.append(_issue(
                    page, "text_size", "small-text", "error",
                    f"{page.where(element)} is {size / page.scale['unit']:.3g} {page.unit}; the spec wants at "
                    f"least {floor / page.scale['unit']:.3g} {page.unit}", [element],
                    actual=round(size / page.scale["unit"], 2), expected=round(floor / page.scale["unit"], 2)))
    return issues


def _issue(page, check, code, severity, message, elements, **extra):
    action = "fix" if severity == "error" else "review"
    return {"check": check, "code": code, "rule": f"{CHECK}.{check}.{code}", "severity": severity, "action": action,
            "page": page.number, "layers": [element["label"] for element in elements],
            "elements": [{k: v for k, v in element.items() if k != "label"} for element in elements],
            "message": f"Page {page.number}: {message}", **extra}


def check_file(path, design=None, *, data=None, limits=None, facts=None, page=None, node=None):
    """Design-check one outside file. ``design`` is a spec's design block (``DESIGN_FIELDS``). Returns
    ``{measured, source, pages, elements, checks, issues, notes}``; when the format has no elements to read,
    ``measured`` is false and ``reason`` says why."""
    from .assets import read_bounded
    from .model import Limits

    limits = limits or Limits()
    design = dict(design or {})
    validate(design)
    if data is None:
        require(Path(path).is_file(), f"No such file: {path}", "not_found", field="file")
        data = read_bounded(path, limits.max_asset_bytes)
    fmt = source_format(path, data, facts)
    checks = list(design.get("checks") or DEFAULT_CHECKS)
    if fmt not in SOURCES:
        return {"measured": False, "source": fmt, "checks": checks, "issues": [],
                "reason": UNMEASURED.get(fmt, "design checks read PDF, SVG and Figma JSON files")}
    count = (facts or {}).get("pages") if fmt == "pdf" else 1
    count = count if isinstance(count, int) and count >= 1 else 1
    if page is not None:
        require(isinstance(page, int) and (fmt == "figma" or 1 <= page <= count),
                f"The file has {count} page(s)", field="page")
        numbers = [page]
    else:
        numbers = list(range(1, min(count, MAX_PAGES) + 1))
    options = {"install_fonts": False, **({"node_id": node} if node and fmt == "figma" else {})}
    issues, notes, elements = [], [], 0
    for number in numbers:
        try:
            project, result, scale = _import(data, fmt, number, limits, options if fmt == "figma" else {})
        except VixlError as exc:
            if exc.code in ("resource_limit", "not_found") and fmt != "pdf":
                raise
            notes.append(f"Page {number} could not be read: {exc}")
            continue
        warnings = [w for w in result.get("warnings") or [] if isinstance(w, str)]
        substituted = any("not registered" in w or "default face" in w for w in warnings)
        if substituted:
            note = ("Some fonts are not installed here, so their text was measured in a substitute face: "
                    "contrast and size hold, widths are approximate")
            if note not in notes:
                notes.append(note)
        current = _Page(project, number, "pt" if fmt == "pdf" else "px", scale, substituted)
        elements += sum(1 for e in current.by_name.values() if e["kind"] != "group")
        if not any(e["kind"] == "text" for e in current.by_name.values()) and fmt == "pdf":
            notes.append(f"Page {number} has no text elements (text converted to outlines or a flat image is not "
                         "measured)")
        issues += _check_page(current, design, _trim_insets(facts, number, scale) if fmt == "pdf" else None)
    if page is None and count > MAX_PAGES:
        notes.append(f"Only the first {MAX_PAGES} of {count} pages were checked")
    return {"measured": True, "source": fmt, "pages": len(numbers), "elements": elements, "checks": checks,
            "issues": issues, "notes": notes}


def verify(path, spec=None, *, data=None, limits=None, expect=None, design_only=False, page=None, node=None):
    """``export_checks.verify`` plus the design checks of the spec's ``design`` block, as one report. With
    ``design_only`` the delivery fields are skipped (a source SVG checked against a raster profile)."""
    from . import export_checks
    from .assets import read_bounded
    from .model import Limits

    limits = limits or Limits()
    name, fields = export_checks.resolve_spec(spec)
    design = fields.get("design") or {}
    if data is None:
        require(Path(path).is_file(), f"No such file: {path}", "not_found", field="file")
        data = read_bounded(path, limits.max_asset_bytes)
    figma = source_format(path, data) == "figma"
    if design_only or figma:
        # Figma JSON is a source, never a delivered file: only its design can be checked.
        facts = {"format": "figma" if figma else Path(path).suffix.lower().lstrip("."), "bytes": len(data)}
        if not figma:
            facts = export_checks.inspect(path, data=data, limits=limits)
        report = export_checks.report(path, name, {"design": design}, facts, [])
    else:
        report = export_checks.verify(path, spec, data=data, limits=limits, expect=expect)
    found = check_file(path, design, data=data, limits=limits, facts=report["facts"], page=page, node=node)
    issues = report["issues"] + found["issues"]
    unmeasured = [item.get("field") for item in report["issues"] if item.get("code") == "unmeasured"]
    merged = export_checks.report(path, name, report["requirements"], report["facts"], issues, unmeasured)
    merged["design"] = {key: found[key] for key in ("measured", "source", "pages", "elements", "checks", "reason",
                                                    "notes") if key in found}
    merged["design"]["findings"] = len(found["issues"])
    if not found["measured"]:
        from .outcomes import make

        merged["outcome"] = make("completed", "failed" if merged["errors"] else "incomplete",
                                 [f"Design checks were not run: {found['reason']}"],
                                 validated_by=[f"export check ({name})"])
    return merged

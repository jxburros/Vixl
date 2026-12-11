"""Dielines (BLK-21): cut, fold and perforation strokes as role-marked layers, their own spot colours and layers in
PDF, the ``dielines`` export option, the bleed check past cut lines, and the packaging nets."""

import io
import re

import numpy as np
import pytest
from PIL import Image

from vixl import Project, dieline
from vixl.commands import compile_command
from vixl.errors import VixlError
from vixl.geometry import default_fill
from vixl.schema import validate_operation
from vixl.targets import mode

pypdf = pytest.importorskip("pypdf")


def label(bleed=True):
    """A red label on white: the art ends at the cut outline, or runs 20 px past it."""
    p = Project(600, 400, "#ffffff")
    grow = 20 if bleed else 0
    p.apply([
        {"type": "shape", "shape": "rectangle", "name": "art", "x": 100 - grow, "y": 100 - grow,
         "width": 400 + 2 * grow, "height": 200 + 2 * grow, "fill": "#e63946"},
        {"type": "shape", "shape": "rectangle", "name": "outline", "x": 100, "y": 100, "width": 400, "height": 200,
         "fill": "#00ff00"},
        {"type": "dieline", "targets": ["outline"], "kind": "cut", "bleed": 12},
        {"type": "dieline", "points": [[300, 100], [300, 300]], "kind": "fold"},
    ])
    return p


def read(data):
    reader = pypdf.PdfReader(io.BytesIO(data))
    page = reader.pages[0]
    return reader, page, page.get_contents().get_data().decode("latin-1")


# ------------------------------------------------------------------------------------------------- operation

def test_marking_a_shape_makes_it_an_unfilled_stroke_with_a_role():
    p = label()
    cut, fold = p.layer("outline"), p.layer("fold-line")
    assert cut["dieline"] == "cut" and cut["fill"] == "transparent" and default_fill(cut) == "transparent"
    assert cut["stroke"] == dieline.COLORS["cut"] and cut["stroke_width"] == 1 and "dash" not in cut
    assert cut["role"] == "decoration" and cut["dieline_bleed"] == 12
    assert fold["dieline"] == "fold" and fold["shape"] == "path" and fold["fill"] == "transparent"
    assert fold["stroke"] == dieline.COLORS["fold"] and isinstance(fold["dash"], list)
    # The new line runs through the given canvas points.
    assert fold["x"] + 2 == 300 and fold["y"] + 2 == 100 and fold["path"] == "M2 2 L2 202"


def test_role_changes_keep_a_chosen_colour_and_none_unmarks():
    p = label()
    p.apply({"type": "dieline", "target": "outline", "kind": "perf", "spot": "Perf 1"})
    line = p.layer("outline")
    assert line["dieline"] == "perf" and line["dieline_spot"] == "Perf 1"
    assert line["stroke"] == dieline.COLORS["perf"] and line["dash"]  # a default colour follows the role
    p.apply({"type": "dieline", "target": "outline", "kind": "cut", "stroke": "#123456"})
    p.apply({"type": "dieline", "target": "outline", "kind": "fold"})
    assert p.layer("outline")["stroke"] == "#123456"  # a chosen colour stays
    p.apply({"type": "shape", "shape": "ellipse", "name": "own", "x": 10, "y": 10, "width": 50, "height": 50,
             "fill": "#333333"})
    p.apply({"type": "dieline", "target": "own", "restyle": False})
    assert p.layer("own")["fill"] == "#333333" and p.layer("own")["dieline"] == "cut"
    result = p.apply({"type": "dieline", "targets": ["outline", "own"], "kind": "none"})
    assert all(key not in p.layer("outline") for key in ("dieline", "dieline_spot", "dieline_bleed"))
    assert [row["kind"] for row in result["dieline"]] == [None, None]


def test_die_cut_writes_a_cut_dieline():
    p = Project(300, 200, "#ffffff")
    p.apply({"type": "shape", "shape": "ellipse", "name": "badge", "x": 80, "y": 40, "width": 120, "height": 120,
             "fill": "#e63946"})
    p.apply({"type": "die-cut", "targets": ["badge"], "distance": 10, "spot": "Thru-cut", "bleed": 4})
    line = p.layer("cut-line")
    assert dieline.kind(line) == "cut" and line["dieline_spot"] == "Thru-cut" and line["dieline_bleed"] == 4


def test_validation_and_command_line():
    p = label()
    p.apply({"type": "text", "name": "t", "text": "Hi", "x": 10, "y": 10})
    for op, field in (
        ({"type": "dieline", "targets": ["t"]}, "targets"),  # not a shape
        ({"type": "dieline"}, "targets"),  # neither targets nor points
        ({"type": "dieline", "targets": ["outline"], "points": [[0, 0], [1, 1]]}, "targets"),
        ({"type": "dieline", "targets": ["outline"], "spot": "All"}, "spot"),
        ({"type": "dieline", "points": [[0, 0], [9, 9]], "kind": "none"}, "kind"),
        ({"type": "dieline", "targets": ["outline"], "name": "x"}, "name"),
    ):
        with pytest.raises(VixlError) as error:
            p.apply(op)
        assert error.value.details.get("field") == field, op
    assert mode("dieline") == "each" and mode("dieline-net") == "one"
    op = compile_command(["dieline", "--points", "0,300", "800,300", "--kind", "fold", "--spot", "Score"])
    assert op == {"type": "dieline", "points": [[0.0, 300.0], [800.0, 300.0]], "kind": "fold", "spot": "Score"}
    assert validate_operation(op)["kind"] == "fold"
    op = compile_command(["dieline", "outline", "--kind", "cut", "--keep-style"])
    assert op == {"type": "dieline", "targets": ["outline"], "kind": "cut", "restyle": False}
    assert compile_command(["die-cut", "badge", "--spot", "Kiss", "--bleed", "6"]) == {
        "type": "die-cut", "targets": ["badge"], "spot": "Kiss", "bleed": 6.0}


def test_an_unknown_dieline_role_is_an_invalid_document():
    from vixl.validation import check_state

    p = label()
    check_state(p, p.state)
    p.layer("outline")["dieline"] = "score"
    with pytest.raises(VixlError) as error:
        check_state(p, p.state)
    assert error.value.code == "invalid_project"


# ------------------------------------------------------------------------------------------------- PDF

@pytest.mark.parametrize("space", ["rgb", "cmyk"])
def test_pdf_keeps_cut_and_fold_on_their_own_spot_colours_and_layers(space):
    report = {}
    data = label().export(format="PDF", color_space=space, report=report)
    reader, page, content = read(data)
    assert report["dielines"] == {"CutContour": {"kind": "cut", "layers": 1}, "Crease": {"kind": "fold", "layers": 1}}
    assert report["raster_fallbacks"] == {}
    # One Separation colour space per kind, with the screen colour as its alternate.
    spaces = {name: value.get_object() for name, value in page["/Resources"]["/ColorSpace"].items()}
    by_spot = {str(value[1]): (name, value) for name, value in spaces.items()}
    assert set(by_spot) == {"/CutContour", "/Crease"}
    device = "/DeviceCMYK" if space == "cmyk" else "/DeviceRGB"
    for _, value in by_spot.values():
        assert value[0] == "/Separation" and value[2] == device
        assert len(value[3].get_object()["/C1"]) == (4 if space == "cmyk" else 3)
    if space == "rgb":
        assert [float(v) for v in by_spot["/CutContour"][1][3].get_object()["/C1"]] == pytest.approx(
            [0xEC / 255, 0, 0x8C / 255], abs=1e-3)
    # One optional content group (PDF layer) per kind, listed in the catalog and on by default.
    groups = {name: value.get_object() for name, value in page["/Resources"]["/Properties"].items()}
    assert sorted(str(g["/Name"]) for g in groups.values()) == ["Crease", "CutContour"]
    assert all(g["/Type"] == "/OCG" for g in groups.values())
    catalog = reader.trailer["/Root"]["/OCProperties"]
    assert sorted(str(g.get_object()["/Name"]) for g in catalog["/OCGs"]) == ["Crease", "CutContour"]
    assert len(catalog["/D"]["/ON"]) == 2
    # Each dieline is drawn inside its group, in its spot colour, overprinting, as a real stroke.
    blocks = re.findall(r"/OC /(\w+) BDC(.*?)EMC", content, re.S)
    assert len(blocks) == 2
    for group, block in blocks:
        spot = str(groups["/" + group]["/Name"])
        resource = by_spot["/" + spot][0]
        assert f"{resource} CS 1 SCN" in block and "\nS\n" in block
        assert not re.search(r"\b(rg|RG|k|K)\n", block), "a dieline must not be drawn in a process colour"
        state = re.search(r"/(\w+) gs", block).group(1)
        gs = page["/Resources"]["/ExtGState"]["/" + state].get_object()
        assert bool(gs["/OP"]) and bool(gs["/op"]) and gs["/OPM"] == 1
    fold = next(block for group, block in blocks if str(groups["/" + group]["/Name"]) == "Crease")
    assert re.search(r"\[[\d. ]+\] 0 d", fold), "a fold is a dashed centre-line stroke, not outlined dashes"
    # The artwork stays outside every group, in process colour.
    outside = re.sub(r"/OC /\w+ BDC.*?EMC", "", content, flags=re.S)
    assert ("k\n" if space == "cmyk" else "rg\n") in outside and "SCN" not in outside


def test_a_pdf_without_dielines_has_no_layers_or_spot_colours():
    p = Project(200, 100, "#ffffff")
    p.apply({"type": "shape", "shape": "rectangle", "name": "r", "x": 10, "y": 10, "width": 50, "height": 50,
             "fill": "transparent", "stroke": "#ec008c", "stroke_width": 1})
    report = {}
    reader, page, content = read(p.export(format="PDF", report=report))
    assert "/OCProperties" not in reader.trailer["/Root"] and "dielines" not in report
    assert "/ColorSpace" not in page["/Resources"] and "/Properties" not in page["/Resources"]
    assert "BDC" not in content.replace("/Artifact BMC", "")


def test_spot_name_override_and_shared_groups():
    p = label()
    p.apply({"type": "dieline", "points": [[200, 100], [200, 300]], "kind": "fold", "name": "fold-2"})
    p.apply({"type": "dieline", "target": "outline", "spot": "Thru-cut"})
    report = {}
    reader, page, content = read(p.export(format="PDF", report=report))
    assert report["dielines"] == {"Thru-cut": {"kind": "cut", "layers": 1}, "Crease": {"kind": "fold", "layers": 2}}
    assert len(reader.trailer["/Root"]["/OCProperties"]["/OCGs"]) == 2  # both folds share one layer
    assert len(re.findall(r"/OC /\w+ BDC", content)) == 3


def test_raster_pdf_pages_still_carry_vector_dielines():
    p = label()
    plain = Project(600, 400, "#ffffff")
    plain.apply({"type": "shape", "shape": "rectangle", "name": "art", "x": 80, "y": 80, "width": 440, "height": 240,
                 "fill": "#e63946"})
    for options in ({"pdf_content": "raster"}, {}):
        if not options:  # a blend mode makes the page one image
            p.apply([{"type": "shape", "shape": "ellipse", "name": "glow", "x": 200, "y": 150, "width": 80,
                      "height": 80, "fill": "#ffcc00"}, {"type": "blend", "target": "glow", "value": "multiply"}])
        report = {}
        reader, page, content = read(p.export(format="PDF", report=report, **options))
        assert "Do" in content and len(re.findall(r"/OC /\w+ BDC", content)) == 2
        assert report["dielines"]["CutContour"]["layers"] == 1
        # The page image is the artwork without the lines: no magenta or cyan pixel in it.
        image = next(iter(page.images)).image.convert("RGB")
        pixels = np.asarray(image).reshape(-1, 3).astype(int)
        magenta = (abs(pixels - np.array([0xEC, 0x00, 0x8C])).sum(axis=1) < 40).sum()
        assert magenta == 0


def test_dielines_option_excludes_or_isolates_them(tmp_path):
    p = label()
    full = np.asarray(Image.open(io.BytesIO(p.export(format="PNG"))).convert("RGB")).astype(int)
    art = np.asarray(Image.open(io.BytesIO(p.export(format="PNG", dielines="exclude"))).convert("RGB")).astype(int)
    only = Image.open(io.BytesIO(p.export(format="PNG", dielines="only", alpha="keep")))

    def magenta(pixels):
        return int((abs(pixels - np.array([0xEC, 0x00, 0x8C])).sum(axis=2) < 60).sum())

    assert magenta(full) > 800 and magenta(art) == 0
    alpha = np.asarray(only.getchannel("A"))
    assert 0 < (alpha > 0).mean() < 0.02  # lines alone on a transparent page
    reader, page, content = read(p.export(format="PDF", dielines="exclude"))
    assert "/OCProperties" not in reader.trailer["/Root"] and "SCN" not in content
    reader, page, content = read(p.export(format="PDF", dielines="only"))
    assert len(re.findall(r"/OC /\w+ BDC", content)) == 2
    assert "0.902 0.2235 0.2745 rg" not in content  # the red art is gone
    svg = p.export(format="SVG", svg_document=False).decode()
    assert 'data-vixl-dieline="cut"' in svg and 'data-vixl-dieline="fold"' in svg
    assert "data-vixl-dieline" not in p.export(format="SVG", dielines="exclude", svg_document=False).decode()
    with pytest.raises(VixlError) as error:
        p.export(tmp_path / "x.pptx", dielines="only")
    assert error.value.details.get("field") == "dielines"
    with pytest.raises(VixlError):
        p.export(format="PNG", dielines="hide")
    bare = Project(100, 100, "#ffffff")
    with pytest.raises(VixlError) as error:
        bare.export(format="PNG", dielines="only")
    assert error.value.details.get("field") == "dielines"


def test_cli_export_takes_dielines(tmp_path, monkeypatch):
    from vixl.cli import dispatch

    p = label()
    path = tmp_path / "label.vixl"
    p.save(path)
    monkeypatch.chdir(tmp_path)
    dispatch(["-p", str(path), "export", "die.pdf", "--dielines", "only"])
    _, _, content = read((tmp_path / "die.pdf").read_bytes())
    assert len(re.findall(r"/OC /\w+ BDC", content)) == 2 and "0.902 0.2235 0.2745 rg" not in content


# ------------------------------------------------------------------------------------------------- check

def dieline_issues(project):
    return [issue for issue in project.check(checks=["print"])["issues"] if str(issue.get("code", "")).startswith("dieline")]


def test_bleed_check_passes_when_artwork_runs_past_the_cut():
    assert dieline_issues(label(bleed=True)) == []


def test_bleed_check_reports_artwork_that_stops_at_the_cut():
    issues = dieline_issues(label(bleed=False))
    assert [issue["code"] for issue in issues] == ["dieline-bleed"]
    found = issues[0]
    assert found["check"] == "print" and found["severity"] == "warning" and found["layers"] == ["outline"]
    assert found["bleed"] == 12 and found["bare"] > 0.9
    x, y, w, h = found["region"]
    assert x == pytest.approx(88, abs=3) and y == pytest.approx(88, abs=3)
    assert w == pytest.approx(424, abs=6) and h == pytest.approx(224, abs=6)


def test_bleed_check_reports_one_short_side_and_ignores_clear_margins():
    p = Project(600, 400, "#ffffff")
    p.apply([
        # Past the cut on the left, top and bottom; stops exactly at it on the right.
        {"type": "shape", "shape": "rectangle", "name": "art", "x": 80, "y": 80, "width": 420, "height": 240,
         "fill": "#1d3557"},
        {"type": "shape", "shape": "rectangle", "name": "outline", "x": 100, "y": 100, "width": 400, "height": 200},
        {"type": "dieline", "target": "outline", "bleed": 12},
    ])
    found = dieline_issues(p)
    assert len(found) == 1 and 0.15 < found[0]["bare"] < 0.4
    x, y, w, h = found[0]["region"]
    assert x >= 498 and w <= 16 and h >= 190
    # A sticker with a white border: the art stays 12 px inside the cut, so nothing has to bleed.
    sticker = Project(400, 300, "#ffffff")
    sticker.apply({"type": "shape", "shape": "ellipse", "name": "badge", "x": 100, "y": 80, "width": 120,
                   "height": 120, "fill": "#e63946"})
    sticker.apply({"type": "die-cut", "targets": ["badge"], "distance": 12})
    assert dieline_issues(sticker) == []
    # White artwork is paper: it needs no bleed either.
    white = label(bleed=False)
    white.apply({"type": "shape", "target": "art", "fill": "#ffffff"})
    assert dieline_issues(white) == []


def test_cut_too_close_to_the_canvas_edge_and_default_bleed():
    p = Project(600, 400, "#0b3954")  # a coloured page covers everything inside the canvas
    p.apply([{"type": "shape", "shape": "rectangle", "name": "outline", "x": 40, "y": 40, "width": 520, "height": 320},
             {"type": "dieline", "target": "outline"}])
    assert dieline.bleed_for(p.layer("outline"), p.state["canvas"]) == 9  # 1/8 inch at 72 dpi
    assert dieline_issues(p) == []
    p.apply({"type": "move", "target": "outline", "x": 4, "y": 40})
    found = dieline_issues(p)
    assert len(found) == 1 and "canvas edge" in found[0]["message"]
    canvas = {"width": 10, "height": 10, "dpi": 300, "bleed": 37.5}
    assert dieline.bleed_for({"dieline": "cut"}, canvas) == 37.5
    assert dieline.bleed_for({"dieline": "cut", "dieline_bleed": 5}, canvas) == 5
    assert dieline.bleed_for({"dieline": "cut"}, {"width": 10, "height": 10, "dpi": 300}) == 37.5


def test_open_cuts_fills_and_flattened_dielines_are_reported():
    p = label(bleed=True)
    p.apply([{"type": "dieline", "points": [[0, 20], [600, 20]], "kind": "cut", "name": "slit"},
             {"type": "shape", "shape": "rectangle", "name": "filled", "x": 20, "y": 330, "width": 40, "height": 40,
              "fill": "#222222"},
             {"type": "dieline", "target": "filled", "kind": "fold", "restyle": False}])
    codes = {issue["code"]: issue for issue in dieline_issues(p)}
    assert set(codes) == {"dieline-open", "dieline-fill"}
    assert codes["dieline-open"]["layers"] == ["slit"] and codes["dieline-open"]["severity"] == "info"
    assert codes["dieline-fill"]["layers"] == ["filled"]
    p.apply({"type": "blend", "target": "outline", "value": "multiply"})
    flattened = [issue for issue in dieline_issues(p) if issue["code"] == "dieline-flattened"]
    assert [issue["layers"] for issue in flattened] == [["outline"]] and "multiply" in flattened[0]["reason"]


def test_dielines_do_not_count_as_overlapping_the_artwork_they_cross():
    p = label(bleed=True)
    p.apply({"type": "text", "name": "word", "text": "Fold here", "size": 40, "x": 210, "y": 180, "color": "#ffffff"})
    report = p.check(checks=["overlap"])
    assert not [issue for issue in report["issues"] if "fold-line" in issue["layers"]]


# ------------------------------------------------------------------------------------------------- nets

def sheet():
    p = Project(2480, 3508, "#ffffff")
    p.state["canvas"]["dpi"] = 300
    return p


def test_box_net_draws_one_cut_outline_and_the_creases():
    p = sheet()
    result = p.apply({"type": "dieline-net", "net": "box", "width": 60, "height": 90, "depth": 25, "unit": "mm"})
    net = result["dieline_net"][0]
    cut, fold = p.layer("box-cut"), p.layer("box-fold")
    assert (net["cut"], net["fold"]) == ("box-cut", "box-fold")
    assert dieline.kind(cut) == "cut" and dieline.kind(fold) == "fold"
    assert cut["path"].count("M") == 1 and cut["path"].endswith("Z") and default_fill(cut) == "transparent"
    assert fold["path"].count("M") == 12 and "Z" not in fold["path"]  # 4 body creases + 4 at each end
    panels = {panel["name"]: panel["box"] for panel in net["panels"]}
    mm = 300 / 25.4
    assert panels["front"][2] == pytest.approx(60 * mm, abs=1) and panels["front"][3] == pytest.approx(90 * mm, abs=1)
    assert panels["side-1"][2] == pytest.approx(25 * mm, abs=1) and panels["top"][3] == pytest.approx(25 * mm, abs=1)
    assert panels["back"][0] == pytest.approx(panels["side-1"][0] + panels["side-1"][2], abs=1)
    # Centred on the sheet, and every panel inside the reported bounds.
    x, y, w, h = net["bounds"]
    assert x == pytest.approx((2480 - w) / 2, abs=1) and y == pytest.approx((3508 - h) / 2, abs=1)
    assert all(x - 1 <= bx and bx + bw <= x + w + 1 and y - 1 <= by and by + bh <= y + h + 1
               for bx, by, bw, bh in panels.values())
    # The outline encloses the body: the print check can measure bleed against it.
    inside = dieline.interior(p, cut)
    fx, fy, fw, fh = panels["front"]
    assert inside[fy + fh // 2, fx + fw // 2] and not inside[y + 5, x + 5]
    # Art that fills only the front panel stops at the cut along its top and bottom edges.
    p.apply({"type": "shape", "shape": "rectangle", "name": "front-art", "x": fx, "y": fy, "width": fw,
             "height": fh, "fill": "#88aa33"})
    assert [issue["code"] for issue in dieline_issues(p)] == ["dieline-bleed"]
    report = {}
    p.export(format="PDF", report=report)
    assert set(report["dielines"]) == {"CutContour", "Crease"}


def test_sleeve_and_folded_card_nets():
    p = sheet()
    result = p.apply([
        {"type": "dieline-net", "net": "sleeve", "width": 600, "height": 300, "depth": 200, "flap": 60, "x": 100,
         "y": 100, "bleed": 30},
        {"type": "dieline-net", "net": "folded-card", "width": 1200, "height": 800, "panels": 3, "x": 100, "y": 600,
         "name": "card"},
        {"type": "dieline-net", "net": "folded-card", "width": 500, "height": 900, "fold": "horizontal", "x": 100,
         "y": 1600, "name": "tent"},
    ])
    sleeve, card, tent = result["dieline_net"]
    assert sleeve["bounds"] == [100, 100, 60 + 2 * 600 + 2 * 200, 300]
    assert [panel["name"] for panel in sleeve["panels"]] == ["glue-flap", "front", "side-1", "back", "side-2"]
    assert p.layer("sleeve-cut")["dieline_bleed"] == 30 and p.layer("sleeve-fold")["path"].count("M") == 4
    assert [panel["box"] for panel in card["panels"]] == [[100, 600, 400, 800], [500, 600, 400, 800],
                                                          [900, 600, 400, 800]]
    assert p.layer("card-fold")["path"].count("M") == 2
    assert [panel["box"] for panel in tent["panels"]] == [[100, 1600, 500, 450], [100, 2050, 500, 450]]


def test_net_validation_and_command_line():
    p = Project(800, 600, "#ffffff")
    for op, field in (
        ({"type": "dieline-net", "net": "box", "width": 100, "height": 100}, "depth"),
        ({"type": "dieline-net", "net": "box", "width": 60, "height": 90, "depth": 25, "unit": "mm"}, "unit"),
        ({"type": "dieline-net", "net": "sleeve", "width": 900, "height": 100, "depth": 100}, "width"),  # too large
        ({"type": "dieline-net", "net": "folded-card", "width": 100, "height": 100, "depth": 10}, "depth"),
        ({"type": "dieline-net", "net": "sleeve", "width": 100, "height": 100, "depth": 10, "panels": 3}, "panels"),
    ):
        with pytest.raises(VixlError) as error:
            p.apply(op)
        assert error.value.details.get("field") == field, op
    op = compile_command(["dieline-net", "box", "--width", "60", "--height", "90", "--depth", "25", "--unit", "mm"])
    assert op == {"type": "dieline-net", "net": "box", "width": 60.0, "height": 90.0, "depth": 25.0, "unit": "mm"}
    assert validate_operation(op)["net"] == "box"


def test_export_check_reads_spot_colours_and_layers_back(tmp_path):
    from vixl.export_checks import inspect, verify

    p = label()
    p.apply({"type": "dieline", "target": "outline", "spot": "Thru cut"})
    path = tmp_path / "label.pdf"
    p.export(path, color_space="cmyk")
    facts = inspect(path)
    assert facts["spot_colors"] == ["Crease", "Thru cut"] and facts["layers"] == ["Crease", "Thru cut"]
    assert facts["color"]["space"] == "CMYK"
    assert verify(path, {"spot_colors": ["Thru cut", "Crease"], "color": "cmyk"})["passed"]
    plain = tmp_path / "art.pdf"
    p.export(plain, dielines="exclude")
    assert "spot_colors" not in inspect(plain)
    report = verify(plain, {"spot_colors": ["CutContour"]})
    assert not report["passed"] and [issue["code"] for issue in report["issues"]] == ["spot_colors"]

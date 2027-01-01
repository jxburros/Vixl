import asyncio
import io
import json
import subprocess
import sys

import numpy as np
from PIL import Image
import pypdf
import pytest
from mcp_client import call_tool

from vixl import Project
from vixl.errors import VixlError
from vixl.interfaces import Session, mcp_server
from vixl.plugins.imposition.booklet import creep_shifts, layout, place, signature
from vixl.workflows import describe, dispatch


def zine(path, pages, bleed=0, size=(600, 900)):
    """A 2 × 3 in, 300 dpi document whose pages say their reader number and carry a red bar on their left edge."""
    width, height = size[0] + 2 * bleed, size[1] + 2 * bleed
    p = Project(width, height, "#ffffff")
    p.apply({"type": "canvas", "dpi": 300})
    if bleed:
        p.state["canvas"]["bleed"] = bleed
    for number in range(1, pages + 1):
        if number > 1:
            p.apply({"type": "page", "action": "add", "name": f"p{number}"})
        p.apply([{"type": "solid", "name": "bar", "color": "#cc0000", "width": bleed + 60, "height": height},
                 {"type": "text", "name": "label", "text": f"Reader {number}", "size": 60, "x": bleed + 120, "y": bleed + 200,
                  "color": "#000000"}])
    p.apply({"type": "page", "action": "select", "page": 1}) if pages > 1 else None
    p.save(path)
    return Session(None, workspace=path.parent)


def impose(session, **request):
    request.setdefault("source", "zine.vixl")
    return dispatch(session, "booklet-impose", request)


def sides(report):
    return [(side["left"], side["right"]) for side in report["plan"]]


def test_signature_order_for_multiples_of_four():
    assert signature(4) == ([{"front": [4, 1], "back": [2, 3]}], 4, [])
    assert signature(8) == ([{"front": [8, 1], "back": [2, 7]}, {"front": [6, 3], "back": [4, 5]}], 8, [])
    sheets, total, blank = signature(12)
    assert total == 12 and blank == []
    assert [(s["front"], s["back"]) for s in sheets] == [([12, 1], [2, 11]), ([10, 3], [4, 9]), ([8, 5], [6, 7])]
    for count in (4, 8, 12, 16, 40):
        sheets, total, _ = signature(count)
        # Sheet k, 0-based: front (N-2k, 2k+1), back (2k+2, N-2k-1); every page appears once.
        assert all(s["front"] == [count - 2 * k, 2 * k + 1] and s["back"] == [2 * k + 2, count - 2 * k - 1]
                   for k, s in enumerate(sheets))
        assert sorted(n for s in sheets for n in s["front"] + s["back"]) == list(range(1, count + 1))


def test_other_counts_are_padded_with_reported_blanks():
    sheets, total, blank = signature(6)
    assert total == 8 and blank == [7, 8]
    assert sheets == [{"front": [None, 1], "back": [2, None]}, {"front": [6, 3], "back": [4, 5]}]
    # before-last keeps the last page as the back cover.
    sheets, total, blank = signature(6, "before-last")
    assert blank == [6, 7] and sheets == [{"front": [6, 1], "back": [2, None]}, {"front": [None, 3], "back": [4, 5]}]
    assert signature(1) == ([{"front": [None, 1], "back": [None, None]}], 4, [2, 3, 4])
    assert signature(5)[2] == [6, 7, 8] and signature(7)[2] == [8] and signature(9)[1] == 12
    with pytest.raises(VixlError):
        signature(0)
    with pytest.raises(VixlError):
        signature(6, "middle")


def test_dry_run_returns_the_page_plan_without_writing(tmp_path):
    session = zine(tmp_path / "zine.vixl", 6)
    report = impose(session, dry_run=True, output="booklet.pdf")
    assert report["dry_run"] and not (tmp_path / "booklet.pdf").exists()
    assert (report["source_pages"], report["booklet_pages"], report["blank_pages"], report["sheets"], report["pages"]) == (
        6, 8, [7, 8], 2, 4)
    assert sides(report) == [(None, 1), (2, None), (6, 3), (4, 5)]
    assert [(side["sheet"], side["side"], side["page"]) for side in report["plan"]] == [
        (1, "front", 1), (1, "back", 2), (2, "front", 3), (2, "back", 4)]
    assert [warning["code"] for warning in report["warnings"]] == ["blank_pages"]
    assert "7, 8" in report["warnings"][0]["message"]
    assert report["layout"]["item"]["trim"] == [2.0, 3.0] and report["layout"]["grid"]["cols"] == 2
    assert impose(session, dry_run=True, blanks="before-last")["blank_pages"] == [6, 7]
    assert impose(zine(tmp_path / "eight.vixl", 8), source="eight.vixl", dry_run=True)["warnings"] == []


def test_pdf_has_two_pages_per_sheet_at_the_sheet_size_with_pages_on_the_right_side(tmp_path):
    session = zine(tmp_path / "zine.vixl", 8)
    report = impose(session, output="booklet.pdf", sheet={"slug": "{source} sheet {sheet}/{sheets} {side}: {left}|{right}"})
    assert report["output"] == "booklet.pdf" and report["pages"] == 4 and report["raster_fallbacks"] == {}
    pages = pypdf.PdfReader(str(tmp_path / "booklet.pdf")).pages
    assert len(pages) == 4
    page = report["layout"]["page"]
    for pdf_page in pages:
        assert (float(pdf_page.mediabox.width), float(pdf_page.mediabox.height)) == pytest.approx(
            (page["width"] * 72, page["height"] * 72), abs=0.2)
    # The sheet is the 4 × 3 in spread plus equal margins.
    assert page["width"] - 4.0 == pytest.approx(page["height"] - 3.0, abs=0.01) and page["width"] > 4.5
    fold = float(pages[0].mediabox.width) / 2
    for pdf_page, (left, right) in zip(pages, [(8, 1), (2, 7), (6, 3), (4, 5)]):
        found = {}

        def visit(text, cm, tm, _font, _size):
            if text.strip().startswith("Reader"):
                found[int(text.split()[1])] = tm[4] * cm[0] + tm[5] * cm[2] + cm[4]  # x on the page, in points

        text = pdf_page.extract_text(visitor_text=visit)
        assert f"Reader {left}" in text and f"Reader {right}" in text  # vector, selectable text
        assert sorted(found) == sorted((left, right)) and found[left] < fold < found[right]
    assert "zine sheet 2/2 back: 4|5" in pages[3].extract_text()
    with pytest.raises(VixlError) as caught:
        impose(session, output="booklet.pdf")
    assert caught.value.code == "output_exists"
    assert impose(session, output="booklet.pdf", replace=True)["output"] == "booklet.pdf"


def test_sheet_document_cells_are_live_links_without_bleed_at_the_fold(tmp_path):
    session = zine(tmp_path / "zine.vixl", 8, bleed=38)
    report = impose(session, sheet_document="sheets.vixl")
    assert report["sheet_document"] == "sheets.vixl" and report["layout"]["item"]["bleed"] == pytest.approx(0.1267, abs=1e-3)
    sheet = Project.load(tmp_path / "sheets.vixl")
    assert [page["name"] for page in sheet.state["pages"]] == ["sheet-1-front", "sheet-1-back", "sheet-2-front", "sheet-2-back"]
    left, right = sheet.layer("page-8"), sheet.layer("page-1")
    assert left["type"] == right["type"] == "link" and left["source"] == "zine.vixl"
    assert left["source_page"] == "p8" and right["source_page"] == "page-1" and left["fit"] == "stretch"
    # Trim plus bleed on the three outer edges; the two pages meet at the fold with nothing in between.
    assert (left["width"], left["height"]) == (638, 976) == (right["width"], right["height"])
    assert left["x"] + left["width"] == right["x"]
    assert left["crop"] == [0, 0, 638, 976] and right["crop"] == [38, 0, 676, 976]
    names = [layer["name"] for layer in sheet.state["layers"]]
    assert {"fold-top", "fold-bottom", "crop-top-1", "crop-top-3", "crop-left-1", "crop-right-2"} <= set(names)
    assert "crop-top-2" not in names
    fold_mark = sheet.layer("fold-top")
    assert abs(fold_mark["x"] + fold_mark["width"] / 2 - right["x"]) <= 1 and fold_mark["y"] + fold_mark["height"] <= left["y"]
    # Editing the source changes what the sheet draws: the cells are links, not copies.
    before = np.asarray(Image.open(io.BytesIO(sheet.export(None, format="PNG", page=1))).convert("RGB"), dtype=int)
    source = Project.load(tmp_path / "zine.vixl")
    source.apply({"type": "solid", "name": "flood", "color": "#0000ff"})
    source.save(tmp_path / "zine.vixl", overwrite=True)
    after = np.asarray(Image.open(io.BytesIO(Project.load(tmp_path / "sheets.vixl").export(None, format="PNG", page=1))
                                  ).convert("RGB"), dtype=int)
    y, x = right["y"] + 500, right["x"] + 400
    assert tuple(before[y, x]) == (255, 255, 255) and tuple(after[y, x]) == (0, 0, 255)
    assert impose(session, dry_run=True, fold_marks=False)["layout"]["marks"]["fold_marks"] is False
    impose(session, sheet_document="plain.vixl", fold_marks=False)
    plain = [layer["name"] for layer in Project.load(tmp_path / "plain.vixl").state["layers"]]
    assert "fold-top" not in plain and "crop-top-2" not in plain and "crop-top-1" in plain


def test_creep_moves_inner_sheets_toward_the_fold(tmp_path):
    assert creep_shifts(0.06, 4) == pytest.approx([0, 0.02, 0.04, 0.06]) and creep_shifts(0.06, 1) == [0.0]
    session = zine(tmp_path / "zine.vixl", 12, bleed=38)
    report = impose(session, sheet_document="sheets.vixl", creep=0.04)
    assert [side["creep"] for side in report["plan"]] == pytest.approx([0, 0, 0.02, 0.02, 0.04, 0.04])
    sheet = Project.load(tmp_path / "sheets.vixl")
    pages = {page["name"]: page for page in sheet.state["pages"]}

    def cells(name, left, right):
        layers = {layer["name"]: layer for layer in (pages[name].get("content") or sheet.state)["layers"]}
        return layers[f"page-{left}"], layers[f"page-{right}"]

    outer_left, outer_right = cells("sheet-1-front", 12, 1)
    fold = outer_right["x"]
    for name, (left, right), shift in (("sheet-2-front", (10, 3), 6), ("sheet-2-back", (4, 9), 6),
                                       ("sheet-3-front", (8, 5), 12), ("sheet-3-back", (6, 7), 12)):
        a, b = cells(name, left, right)
        # Both pages still end at the fold; the fore edge moves in by the shift and the fold edge is cropped by it.
        assert a["x"] == outer_left["x"] + shift and a["x"] + a["width"] == fold == b["x"]
        assert b["x"] + b["width"] == outer_right["x"] + outer_right["width"] - shift
        assert a["crop"] == [0, 0, 638 - shift, 976] and b["crop"] == [38 + shift, 0, 676, 976]
    # The marks do not move with the pages.
    def marks(name):
        return [(layer["name"], layer["x"], layer["y"]) for layer in (pages[name].get("content") or sheet.state)["layers"]
                if layer["type"] != "link"]

    assert marks("sheet-1-front") == marks("sheet-3-back")
    with pytest.raises(VixlError, match="quarter"):
        impose(session, dry_run=True, creep=0.75)
    with pytest.raises(VixlError, match="creep"):
        impose(session, dry_run=True, creep=-1)


def test_long_edge_flip_rotates_the_back_sides(tmp_path):
    session = zine(tmp_path / "zine.vixl", 8, bleed=38)
    report = impose(session, sheet_document="sheets.vixl", output="sheets.pdf", flip="long", creep=0.02)
    assert sides(report) == [(8, 1), (7, 2), (6, 3), (5, 4)]
    assert [side["rotated"] for side in report["plan"]] == [False, True, False, True]
    assert report["raster_fallbacks"] == {}  # rotated links stay vector
    sheet = Project.load(tmp_path / "sheets.vixl")
    back = {layer["name"]: layer for layer in sheet.state["pages"][3]["content"]["layers"]}
    left, right = back["page-5"], back["page-4"]
    assert left["rotation"] == right["rotation"] == 180 and left["x"] + left["width"] == right["x"]
    # Turned by 180°, page 5's own left edge (its fold side) lies at the fold and is the cropped one.
    assert left["crop"] == [38 + 6, 0, 676, 976] and right["crop"] == [0, 0, 638 - 6, 976]
    image = np.asarray(Image.open(io.BytesIO(sheet.export(None, format="PNG", page=4))).convert("RGB"), dtype=int)

    def red(x, y):
        return tuple(image[y, x]) == (204, 0, 0)

    middle = right["y"] + 400
    # Page 4's red left bar is now at the sheet's right edge; page 5's (cropped by the creep) just left of the fold.
    assert red(right["x"] + right["width"] - 20, middle) and not red(right["x"] + 20, middle)
    assert red(right["x"] - 20, middle) and not red(left["x"] + 60, middle)
    assert sides(impose(session, dry_run=True, flip="short"))[1] == (2, 7)


def test_named_sheet_sizes_page_selection_and_errors(tmp_path):
    session = zine(tmp_path / "zine.vixl", 8)
    report = impose(session, output="letter.pdf", sheet={"size": "letter", "registration": True})  # a named sheet lies the way the spread does
    page = pypdf.PdfReader(str(tmp_path / "letter.pdf")).pages[0]
    assert (float(page.mediabox.width), float(page.mediabox.height)) == (792, 612) and report["layout"]["page"]["size"] == "letter"
    assert impose(session, dry_run=True, sheet={"size": "letter", "orientation": "portrait"})["layout"]["page"]["width"] == 8.5
    chosen = impose(session, dry_run=True, pages="1-3,p8")
    assert chosen["page_names"] == ["page-1", "p2", "p3", "p8"] and sides(chosen) == [(4, 1), (2, 3)]
    assert impose(session, sheet_document="chosen.vixl", pages=[1, 2, 3, "p8"])["sheets"] == 1
    assert Project.load(tmp_path / "chosen.vixl").layer("page-4")["source_page"] == "p8"
    hidden = Project.load(tmp_path / "zine.vixl")
    hidden.apply({"type": "page", "action": "set", "page": "p8", "hidden": True})
    hidden.save(tmp_path / "hidden.vixl")
    assert impose(session, source="hidden.vixl", dry_run=True)["source_pages"] == 7
    for request, text in (({"sheet": {"cols": 2}}, "two pages"), ({"sheet": {"width": 3, "height": 3, "unit": "in"}}, "does not fit"),
                          ({"flip": "sideways"}, "flip"), ({"blanks": "start"}, "blanks"), ({"pages": "nope"}, "nope"),
                          ({"sheet": {"slug": "{row}"}}, "slug can use")):
        with pytest.raises(VixlError, match=text):
            impose(session, dry_run=True, **request)
    with pytest.raises(VixlError, match="output"):
        impose(session)
    with pytest.raises(VixlError) as caught:
        impose(session, output="../out.pdf")
    assert caught.value.code == "forbidden"


def test_place_keeps_bleed_off_the_fold():
    canvas = {"width": 676, "height": 976, "dpi": 300, "bleed": 38}
    plan = layout(canvas, {"margin": 0.5})
    assert plan["page"] == (1500, 1200) and plan["origin"] == (150, 150) and plan["trim"] == (600, 900)
    assert place(plan, 0) == ((112, 112, 638, 976), [0.0, 0.0, 638.0, 976.0])
    assert place(plan, 1) == ((750, 112, 638, 976), [38.0, 0.0, 676.0, 976.0])
    assert place(plan, 0, 10) == ((122, 112, 628, 976), [0.0, 0.0, 628.0, 976.0])
    assert place(plan, 1, 10) == ((750, 112, 628, 976), [48.0, 0.0, 676.0, 976.0])
    assert place(plan, 1, 10, rotated=True) == ((750, 112, 628, 976), [0.0, 0.0, 628.0, 976.0])
    half = layout(canvas, {"margin": 0.5, "bleed": 0})
    assert place(half, 0) == ((150, 150, 600, 900), [38.0, 38.0, 638.0, 938.0])


def test_cli_workflow_schema_and_mcp(tmp_path):
    zine(tmp_path / "zine.vixl", 6)

    def run(*args):
        return subprocess.run([sys.executable, "-m", "vixl", *args], cwd=tmp_path, capture_output=True, timeout=120)

    dry = run("booklet", "zine.vixl", "--dry-run", "--blanks", "before-last")
    assert dry.returncode == 0, dry.stderr
    assert json.loads(dry.stdout)["blank_pages"] == [6, 7]
    done = run("booklet", "zine.vixl", "--out", "booklet.pdf", "--sheet-document", "booklet.vixl", "--creep", "0.02",
               "--flip", "long", "--margin", "0.6", "--slug", "{sheet}/{sheets} {side}")
    assert done.returncode == 0, done.stderr
    report = json.loads(done.stdout)
    assert report["pages"] == 4 and report["output"] == "booklet.pdf" and report["layout"]["grid"]["margin"] == [0.6] * 4
    assert len(pypdf.PdfReader(str(tmp_path / "booklet.pdf")).pages) == 4
    assert run("booklet", "zine.vixl", "--out", "booklet.pdf").returncode == 1
    helped = run("booklet", "--help")
    assert helped.returncode == 0 and b"--creep" in helped.stdout
    (tmp_path / "request.json").write_text(json.dumps({"source": "zine.vixl", "output": "via-workflow.pdf"}))
    flow = run("workflow", "booklet-impose", "--request", "request.json", "--workspace", ".")
    assert flow.returncode == 0, flow.stderr
    assert json.loads(flow.stdout)["sheets"] == 2 and (tmp_path / "via-workflow.pdf").exists()

    action = describe()["actions"]["booklet-impose"]
    assert set(action["properties"]) == set(action["fields"]) and action["required"] == []
    assert all(field.get("description") for field in action["properties"].values()) and "saddle" in action["summary"]
    server = mcp_server(workspace=tmp_path)

    async def call(name, arguments):
        try:
            result = await call_tool(server, name, arguments)
        except Exception as exc:  # a ToolError carries the JSON error
            return {"failed": str(exc)}
        content = result[0] if isinstance(result, tuple) else result
        return json.loads("".join(getattr(item, "text", "") for item in content))

    answer = asyncio.run(call("vixl_apply", {"workflow": "booklet-impose", "document": "zine.vixl",
                                             "request": {"output": "mcp.pdf"}}))
    assert answer["sheets"] == 2 and answer["output"] == "mcp.pdf" and (tmp_path / "mcp.pdf").exists()
    typo = asyncio.run(call("vixl_apply", {"workflow": "booklet-impose", "document": "zine.vixl",
                                           "request": {"ouput": "x.pdf"}}))
    assert "Unknown workflow request field" in typo["failed"]

"""Layer-level tracking and text case (#603): they apply to whatever text the layer holds."""

import re
import zipfile

import numpy as np
import pytest

from vixl import Project
from vixl.commands import compile_command
from vixl.errors import VixlError
from vixl.lettering import cased_pieces
from vixl.timeline import project_at


def pixels(project):
    return np.asarray(project.render())


def text_project(text, **fields):
    p = Project(700, 200, "#000")
    p.apply({"type": "text", "name": "t", "text": text, "size": 40, "x": 10, "y": 10, "color": "white", **fields})
    return p


def test_text_transform_draws_like_the_cased_text_and_keeps_the_stored_text():
    cased = text_project("hello world", text_transform="uppercase")
    typed = text_project("HELLO WORLD")
    assert cased.layer("t")["text"] == "hello world"
    assert (cased.layer("t")["width"], cased.layer("t")["height"]) == (typed.layer("t")["width"], typed.layer("t")["height"])
    assert np.array_equal(pixels(cased), pixels(typed))


def test_tracking_widens_the_layer_and_zero_removes_it():
    plain = text_project("TRACKED")
    tracked = text_project("TRACKED", tracking=8)
    assert tracked.layer("t")["width"] >= plain.layer("t")["width"] + 8 * 6
    tracked.apply({"type": "text-set", "target": "t", "tracking": 0})
    assert "tracking" not in tracked.layer("t")
    assert tracked.layer("t")["width"] == plain.layer("t")["width"]


def test_tracking_and_case_apply_to_keyed_text():
    p = text_project("first", tracking=10, text_transform="uppercase")
    p.apply({"type": "keyframe", "target": "t", "property": "text", "time": 1000, "value": "second words"})
    later = project_at(p, 1500)
    keyed = next(layer for layer in later.state["layers"] if layer["name"] == "t")
    reference = text_project("SECOND WORDS", tracking=10)
    assert keyed["width"] == reference.layer("t")["width"]
    assert np.array_equal(np.asarray(later.render()), pixels(reference))
    untracked = text_project("SECOND WORDS")
    assert keyed["width"] > untracked.layer("t")["width"]


def test_case_applies_to_variable_values():
    p = Project(700, 200, "#000")
    p.apply([{"type": "variable", "name": "who", "value": "big world"},
             {"type": "text", "name": "t", "text": "hi ${who}", "size": 40, "x": 10, "y": 10, "color": "white",
              "text_transform": "uppercase"}])
    assert np.array_equal(pixels(p), pixels(text_project("HI BIG WORLD")))


def test_capitalize_treats_spans_as_one_text():
    assert cased_pieces(["hel", "lo wor", "ld, don't"], "capitalize") == ["Hel", "lo Wor", "ld, Don't"]
    p = Project(700, 200, "#000")
    p.apply({"type": "rich-text", "name": "r", "size": 40, "spans": [{"text": "hel"}, {"text": "lo world", "bold": True}]})
    p.apply({"type": "text-set", "target": "r", "text_transform": "capitalize"})
    from vixl.render import resolved_layers

    assert resolved_layers(p)[0]["text"] == "Hello World"
    assert p.layer("r")["text"] == "hello world"


def test_layer_tracking_is_the_default_for_rich_spans():
    p = Project(900, 200, "#000")
    p.apply({"type": "rich-text", "name": "r", "size": 40, "spans": [{"text": "AB "}, {"text": "CD", "tracking": 2}]})
    before = p.layer("r")["width"]
    p.apply({"type": "text-set", "target": "r", "tracking": 12})
    after = p.layer("r")["width"]
    # Three characters of "AB " take the layer tracking; "CD" keeps its own 2.
    assert after - before == pytest.approx(36, abs=1)


def test_exports_carry_case_and_tracking(tmp_path):
    p = text_project("hello world", tracking=6, text_transform="capitalize")
    p.export(tmp_path / "t.pptx")
    p.export(tmp_path / "t.pdf")
    p.export(tmp_path / "t.svg")
    slide = zipfile.ZipFile(tmp_path / "t.pptx").read("ppt/slides/slide1.xml").decode()
    # The last letter is a run of its own: it is not tracked.
    assert "Hello World" == "".join(re.findall(r"<a:t>([^<]*)</a:t>", slide))
    assert re.search(r'spc="\d+"', slide)
    import pypdfium2

    assert "Hello World" in pypdfium2.PdfDocument(str(tmp_path / "t.pdf"))[0].get_textpage().get_text_range()
    tracked_svg = (tmp_path / "t.svg").read_text()
    text_project("Hello World").export(tmp_path / "plain.svg")
    assert tracked_svg != (tmp_path / "plain.svg").read_text()


def test_fit_text_and_bounds_use_layer_tracking():
    p = text_project("TRACKED DISPLAY TEXT FOR A LYRIC VIDEO", size=57, tracking=4)
    p.apply({"type": "fit-text", "target": "t", "width": 600, "height": 80, "minimum": 8, "maximum": 57})
    assert not [i for i in p.check()["issues"] if i["check"] == "bounds" and i["severity"] == "error"]


def test_aliases_are_normalized_and_reported():
    p = Project(700, 200, "#000")
    result = p.apply({"type": "text", "name": "t", "text": "x", "letter_spacing": 3, "textTransform": "caps"})
    layer = p.layer("t")
    assert layer["tracking"] == 3 and layer["text_transform"] == "uppercase"
    notes = " ".join(result["normalized"])
    assert "'letter_spacing' → 'tracking'" in notes and "'caps' → 'uppercase'" in notes
    result = p.apply({"type": "text-set", "target": "t", "text-transform": "title"})
    assert p.layer("t")["text_transform"] == "capitalize"


def test_invalid_values_are_rejected():
    p = Project(700, 200, "#000")
    with pytest.raises(VixlError):
        p.apply({"type": "text", "text": "x", "text_transform": "shouty"})
    with pytest.raises(VixlError):
        p.apply({"type": "text", "text": "x", "tracking": 5000})


def test_cli_flags():
    op = compile_command(["text", "hi", "--tracking", "4", "--text-transform", "uppercase"])
    assert op["tracking"] == 4 and op["text_transform"] == "uppercase"
    op = compile_command(["text-set", "t", "--tracking", "0"])
    assert op["tracking"] == 0


PATH = [[100, 520], [600, 240], [1100, 520]]


def path_project(path=PATH, **fields):
    p = Project(1200, 700, "#fff")
    p.apply([{"type": "text", "name": "t", "text": "JEFFREY X GUNTLY", "size": 60, "color": "#000", **fields},
             {"type": "text-layout", "target": "t", "width": 1200, "height": 700, "path": path}])
    return p


def ink(image):
    return np.asarray(image.convert("L")) < 128


def test_tracking_spaces_glyphs_along_a_text_path():
    from vixl.text import plan

    straight = [[50, 300], [1150, 300]]
    plain, tracked = (plan(p, p.layer("t")).paths for p in (path_project(straight), path_project(straight, tracking=14)))
    assert len(tracked) == len(plain) == 14  # Spaces draw nothing.
    # Each glyph's character index in "JEFFREY X GUNTLY", spaces skipped.
    for index, (_, before), (_, after) in zip((0, 1, 2, 3, 4, 5, 6, 8, 10, 11, 12, 13, 14, 15), plain, tracked):
        assert after[4] == pytest.approx(before[4] + 14 * index, abs=0.01)
        assert after[5] == pytest.approx(before[5], abs=0.01)


def test_tracked_path_text_follows_the_path_in_png_svg_and_pdf(tmp_path):
    import io

    import pypdfium2
    import resvg_py
    from PIL import Image

    p = path_project(tracking=14)
    rows, cols = np.nonzero(ink(p.render()))
    # On the path's arch, not flat at the layer's top-left corner.
    assert rows.min() > 150 and cols.min() > 80 and rows.max() - rows.min() > 200
    plain_rows, plain_cols = np.nonzero(ink(path_project().render()))
    assert cols.max() - cols.min() > plain_cols.max() - plain_cols.min() + 100
    reference = ink(p.render())
    p.export(tmp_path / "t.svg")
    p.export(tmp_path / "t.pdf")
    svg = Image.open(io.BytesIO(resvg_py.svg_to_bytes(svg_string=(tmp_path / "t.svg").read_text())))
    page = pypdfium2.PdfDocument(str(tmp_path / "t.pdf"))[0]
    pdf = page.render(scale=1200 / page.get_width()).to_pil()
    for image in (svg, pdf):
        drawn = ink(Image.alpha_composite(Image.new("RGBA", image.size, "white"), image.convert("RGBA")))
        assert (drawn & reference).sum() > 0.8 * reference.sum()


def test_tracking_widens_warped_text():
    def warped(**fields):
        p = Project(1200, 400, "#fff")
        p.apply([{"type": "text", "name": "t", "text": "ARCHED", "size": 80, "color": "#000", **fields},
                 {"type": "text-layout", "target": "t", "width": 1200, "height": 400, "warp": "arc", "amount": 0.4}])
        return ink(p.render())

    plain, tracked = np.nonzero(warped())[1], np.nonzero(warped(tracking=20))[1]
    assert tracked.max() - tracked.min() >= plain.max() - plain.min() + 20 * 5 - 2
    # Still bent: the arc lifts the ends above the middle.
    assert np.nonzero(warped(tracking=20))[0].max() - np.nonzero(warped(tracking=20))[0].min() > 100


def test_rich_spans_on_a_path_are_refused():
    p = Project(1200, 700, "#fff")
    p.apply([{"type": "text", "name": "t", "text": "BOLD plain", "size": 60, "color": "#000"},
             {"type": "rich-text", "target": "t", "spans": [{"text": "BOLD", "bold": True}, {"text": " plain"}]}])
    for layout in ({"path": PATH}, {"warp": "arc"}):
        with pytest.raises(VixlError) as error:
            p.apply({"type": "text-layout", "target": "t", "width": 1200, "height": 700, **layout})
        assert error.value.code == "invalid_operation" and "path or warped" in str(error.value)
    # Nor may spans be added to text that is already bent.
    p = path_project()
    for op in ({"type": "text-style", "target": "t", "match": "JEFFREY", "color": "#f00"},
               {"type": "rich-text", "target": "t", "spans": [{"text": "BOLD", "bold": True}]}):
        with pytest.raises(VixlError) as error:
            p.apply(op)
        assert error.value.code == "invalid_operation"


def test_documents_saved_with_rich_spans_on_a_path_still_open(tmp_path):
    p = Project(1200, 700, "#fff")
    p.apply([{"type": "text", "name": "t", "text": "BOLD plain", "size": 60, "color": "#000"},
             {"type": "rich-text", "target": "t", "spans": [{"text": "BOLD", "bold": True}, {"text": " plain"}]}])
    # Earlier versions accepted this and drew the text flat.
    p.layer("t")["text_layout"] = {"width": 1200, "height": 700, "path": PATH}
    p.save(tmp_path / "old.vixl")
    opened = Project.load(tmp_path / "old.vixl")
    assert ink(opened.render()).any()
    opened.apply({"type": "opacity", "target": "t", "value": 0.5})
    opened.apply({"type": "text-layout", "target": "t", "width": 1200, "height": 700})


def test_small_caps_keep_the_path():
    plain, small = (ink(path_project(**fields).render()) for fields in ({}, {"text_transform": "small-caps"}))
    assert (plain == small).all()

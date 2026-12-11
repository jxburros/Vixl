"""Design checks on files Vixl did not make (``vixl check-file --design``, ``vixl check --all`` on PDF/SVG)."""
import json
from pathlib import Path

import pytest

from vixl import file_design
from vixl.cli import main
from vixl.errors import VixlError
from vixl.export_checks import presets, resolve_spec

FIGMA = Path(__file__).parent / "fixtures" / "figma"


def foreign_pdf(pages, *, size=(612, 792), trim=None):
    """A PDF written by hand, the way another tool would: base-14 Helvetica, no Vixl metadata. ``pages`` is a list
    of lists of ``(text, x, y_from_top, size, (r, g, b))``; ``trim`` insets the TrimBox on every side."""
    width, height = size
    objects = ["<< /Type /Catalog /Pages 2 0 R >>", None, "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    kids = []
    for texts in pages:
        stream = f"1 1 1 rg 0 0 {width} {height} re f\n"
        for text, x, y, points, (r, g, b) in texts:
            stream += f"BT /F1 {points} Tf {r} {g} {b} rg {x} {height - y - points} Td ({text}) Tj ET\n"
        content = len(objects) + 1
        objects.append(f"<< /Length {len(stream)} >>\nstream\n{stream}endstream")
        boxes = f"/MediaBox [0 0 {width} {height}]"
        if trim:
            boxes += f" /TrimBox [{trim} {trim} {width - trim} {height - trim}] /BleedBox [0 0 {width} {height}]"
        kids.append(len(objects) + 1)
        objects.append(f"<< /Type /Page /Parent 2 0 R {boxes} /Contents {content} 0 R "
                       "/Resources << /Font << /F1 3 0 R >> >> >>")
    objects[1] = f"<< /Type /Pages /Kids [{' '.join(f'{k} 0 R' for k in kids)}] /Count {len(kids)} >>"
    out, offsets = b"%PDF-1.4\n", []
    for number, body in enumerate(objects, 1):
        offsets.append(len(out))
        out += f"{number} 0 obj\n{body}\nendobj\n".encode("latin-1")
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    out += b"".join(f"{offset:010d} 00000 n \n".encode() for offset in offsets)
    out += f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    return out


BLACK, FAINT = (0, 0, 0), (0.85, 0.85, 0.85)
SVG = b"""<svg xmlns="http://www.w3.org/2000/svg" width="1080" height="1080" viewBox="0 0 1080 1080">
<rect width="1080" height="1080" fill="#103050"/>
<text id="title" x="80" y="240" font-size="96" fill="#ffffff">Summer sale</text>
<text id="terms" x="80" y="400" font-size="40" fill="#1c4670">terms apply</text>
<text id="legal" x="80" y="900" font-size="12" fill="#ffffff">small print</text>
</svg>"""


def codes(report):
    return sorted(f"{issue['check']}.{issue['code']}" for issue in report["issues"])


def test_low_contrast_in_a_foreign_pdf_fails_and_names_the_page_and_text(tmp_path):
    path = tmp_path / "flyer.pdf"
    path.write_bytes(foreign_pdf([[("Spring fair", 72, 100, 48, BLACK)],
                                  [("Open daily", 72, 100, 48, BLACK), ("barely there", 72, 300, 20, FAINT)]]))
    report = file_design.verify(path, {"fonts_embedded": False})
    assert report["passed"] is False and report["design"]["pages"] == 2
    (issue,) = report["issues"]
    assert (issue["check"], issue["code"], issue["page"], issue["action"]) == ("contrast", "text-contrast", 2, "fix")
    assert issue["message"].startswith("Page 2: text “barely there”")
    element = issue["elements"][0]
    assert element["text"] == "barely there" and element["unit"] == "pt"
    assert abs(element["box"][0] - 72) < 2 and abs(element["box"][1] - 300) < 8
    # Nothing of the temporary document leaks: no layer ids, no generated layer names, no document advice.
    text = json.dumps(report)
    assert "lyr_" not in text and "element-text" not in text and "layer-intent" not in text


def test_a_clean_foreign_pdf_passes(tmp_path):
    path = tmp_path / "ok.pdf"
    path.write_bytes(foreign_pdf([[("Spring fair", 72, 100, 48, BLACK)]]))
    report = file_design.verify(path, {"design": {"min_text": "6pt", "safe_area": "0.25in"}})
    assert report["passed"] and report["issues"] == [] and report["design"]["measured"]


def test_text_in_the_bleed_and_small_text_are_findings(tmp_path):
    path = tmp_path / "card.pdf"
    path.write_bytes(foreign_pdf([[("Headline", 60, 80, 36, BLACK), ("cut off", 2, 200, 14, BLACK),
                                   ("near the edge", 12, 260, 14, BLACK), ("fine print", 60, 320, 4, BLACK)]],
                                 size=(270, 414), trim=9))
    report = file_design.verify(path, {"design": {"min_text": "6pt", "safe_area": "0.125in",
                                                  "no_text_in_bleed": True}})
    assert codes(report) == ["safe_area.outside", "safe_area.text-in-bleed", "text_size.small-text"]
    by_code = {issue["code"]: issue for issue in report["issues"]}
    assert "cut off" in by_code["text-in-bleed"]["message"] and "bleed" in by_code["text-in-bleed"]["message"]
    assert "near the edge" in by_code["outside"]["message"]
    assert by_code["small-text"]["actual"] == 4 and by_code["small-text"]["expected"] == 6


def test_svg_elements_are_named_by_their_ids_and_design_only_skips_delivery():
    report = file_design.verify("frame.svg", "instagram-feed", data=SVG, design_only=True)
    assert codes(report) == ["contrast.text-contrast", "text_size.small-text"]
    assert all(issue["check"] != "export" for issue in report["issues"])
    contrast = next(issue for issue in report["issues"] if issue["check"] == "contrast")
    assert contrast["elements"][0]["id"] == "terms" and "(terms)" in contrast["message"]
    # Without design_only the raster profile's delivery fields apply to the SVG as well.
    both = file_design.verify("frame.svg", "instagram-feed", data=SVG)
    assert "export.format" in codes(both)


def test_min_text_scales_with_the_reference_width():
    half = SVG.replace(b'width="1080" height="1080"', b'width="540" height="540"')
    design = {"design": {"checks": ["text_size"], "min_text": 24, "reference_width": 1080}}
    assert [i["expected"] for i in file_design.verify("a.svg", design, data=SVG, design_only=True)["issues"]] == [24]
    assert [i["expected"] for i in file_design.verify("a.svg", design, data=half, design_only=True)["issues"]] == [12]


def test_a_figma_file_json_is_checked_by_layer_name():
    data = (FIGMA / "poster.json").read_bytes()
    report = file_design.verify("poster.json", {"design": {"min_text": 200}}, data=data)
    assert report["design"]["source"] == "figma" and report["design"]["measured"]
    small = [issue for issue in report["issues"] if issue["code"] == "small-text"]
    assert small and any(element.get("id") == "Title" for issue in small for element in issue["elements"])


def test_a_raster_is_reported_as_not_measured_instead_of_passing(tmp_path):
    from vixl.project import Project

    path = tmp_path / "post.png"
    path.write_bytes(Project(200, 200, "#ffffff").export(format="PNG"))
    report = file_design.verify(path, None)
    assert report["design"]["measured"] is False and "pixels" in report["design"]["reason"]
    assert report["outcome"]["validation"] == "incomplete" and report["outcome"]["review"] == "required"


def test_every_preset_has_a_valid_design_block_and_the_new_profiles_exist():
    assert {"accessible-deck", "canva-pdf-print"} <= set(presets())
    for name in presets():
        _, fields = resolve_spec(name)
        file_design.validate(fields.get("design") or {})
        assert file_design.describe(fields.get("design"))
    assert presets()["print-letter-bleed"]["design"]["no_text_in_bleed"] is True
    assert "min_contrast" not in presets()["accessible-deck"]["design"]  # the default floor is WCAG AA
    with pytest.raises(VixlError) as error:
        resolve_spec({"design": {"min_txt": 6}})
    assert error.value.details["field"] == "spec.design.min_txt"


def run(capsys, *args):
    status = main(list(args))
    return status, capsys.readouterr().out


def test_cli_profile_runs_delivery_and_design_and_fails_the_command(tmp_path, capsys):
    path = tmp_path / "deck.pdf"
    path.write_bytes(foreign_pdf([[("Quarterly review", 80, 100, 40, BLACK), ("footnote", 80, 400, 10, BLACK)]],
                                 size=(960, 540)))
    status, out = run(capsys, "check-file", str(path), "--profile", "accessible-deck", "--json")
    report = json.loads(out)
    assert status == 1 and "text_size.small-text" in codes(report)
    assert "export.fonts-embedded" in codes(report) or any(i["check"] == "export" for i in report["issues"])
    status, out = run(capsys, "check-file", str(path), "--json")  # without --design the file is not imported
    assert "design" not in json.loads(out)
    status, out = run(capsys, "check-file", "--list", "--json")
    listed = json.loads(out)["specs"]
    assert "18pt" in listed["accessible-deck"]["design"] and "bleed" in listed["print-letter-bleed"]["design"]
    assert "formats" in listed["instagram-feed"]["delivery"]


def test_check_all_takes_pdf_and_svg_paths_and_fails_on_low_contrast(tmp_path, capsys):
    exports = tmp_path / "exports"
    exports.mkdir()
    (exports / "good.pdf").write_bytes(foreign_pdf([[("Spring fair", 72, 100, 48, BLACK)]]))
    (exports / "bad.pdf").write_bytes(foreign_pdf([[("barely there", 72, 300, 20, FAINT)]]))
    (exports / "frame.svg").write_bytes(SVG)
    common = ("--no-history", "--workspace", str(tmp_path), "--json", "--spec", '{"fonts_embedded": false}')
    status, out = run(capsys, "check", "--all", "exports/*.pdf", *common)
    result = json.loads(out)
    assert status == 1 and result["count"] == 2
    entries = {entry["path"]: entry for entry in result["documents"]}
    assert entries["exports/good.pdf"]["status"] == "passed"
    assert entries["exports/bad.pdf"]["status"] == "failed"
    assert "barely there" in entries["exports/bad.pdf"]["failing"][0]
    assert "contrast" in entries["exports/bad.pdf"]["checks_run"]
    status, out = run(capsys, "check", "--all", "exports/*.pdf", "--no-design", *common)
    assert status == 0 and json.loads(out)["passed"]
    status, out = run(capsys, "check", "--all", "exports/frame.svg", "--design-only", "--no-history", "--workspace",
                      str(tmp_path), "--json", "--spec", "instagram-feed")
    entry = json.loads(out)["documents"][0]
    assert status == 1 and entry["spec"] == "instagram-feed" and entry["by_check"] == {"contrast": 1, "text_size": 1}
    # The default glob still means Vixl documents: a design repository's PDFs are checked only when named.
    status, out = run(capsys, "check", "--all", "--no-history", "--workspace", str(tmp_path), "--json")
    assert json.loads(out)["count"] == 0


def test_the_action_passes_spec_and_design_to_the_check():
    text = (Path(__file__).parent.parent / "action.yml").read_text(encoding="utf-8")
    for expected in ("\n  spec:\n", "\n  design:\n", '--spec "$VIXL_SPEC"', "--no-design", "--design-only"):
        assert expected in text

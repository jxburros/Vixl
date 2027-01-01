"""The MCP tools expose in-place edits, one-sided resize, roll's unfilled option and stacks."""

import asyncio
import json

import numpy as np
import pytest
from PIL import Image
from mcp_client import call_tool

from vixl import Project
from vixl.interfaces import mcp_server


def call(server, name, arguments):
    async def run():
        try:
            result = await call_tool(server, name, arguments)
        except Exception as exc:  # FastMCP surfaces tool failures as ToolError
            return True, str(exc)
        content = result[0] if isinstance(result, tuple) else result
        return False, "".join(getattr(item, "text", "") for item in content)

    return asyncio.run(run())


def ok(server, name, arguments):
    failed, text = call(server, name, arguments)
    assert not failed, text
    return json.loads(text) if text.startswith("{") else text


@pytest.fixture
def server(tmp_path):
    server = mcp_server(workspace=tmp_path)
    ok(server, "vixl_document", {"action": "create", "path": "a.vixl", "width": 400, "height": 300, "background": "white"})
    return server


def layers(tmp_path):
    return {x["name"]: x for x in Project.load(tmp_path / "a.vixl").state["layers"]}


def test_shape_target_edits_in_place_and_one_sided_resize_reports_it(server, tmp_path):
    ok(server, "vixl_apply", {"operations": [
        {"type": "shape", "shape": "rectangle", "name": "bar", "width": 40, "height": 30, "fill": "#ff7f50"}]})
    ident = layers(tmp_path)["bar"]["id"]
    ok(server, "vixl_apply", {"operations": [{"type": "shape", "target": "bar", "fill": "#6b3f69"}]})
    result = ok(server, "vixl_apply", {"operations": [{"type": "resize", "target": "bar", "height": 90}]})
    bar = layers(tmp_path)
    assert list(bar) == ["bar"] and bar["bar"]["id"] == ident and bar["bar"]["fill"] == "#6b3f69"
    assert (bar["bar"]["width"], bar["bar"]["height"]) == (40, 90)
    assert any("only height" in note for note in result["normalized"])
    failed, text = call(server, "vixl_apply", {"operations": [
        {"type": "text", "target": "bar", "size": 12}]})
    assert failed and "text-set" not in text and "shape" in text  # Names the operation that edits a shape.
    schema = ok(server, "vixl_reference", {"topic": "operations", "name": ["shape", "resize", "stack"]})
    assert "in place" in schema["shape"]["properties"]["target"]["description"]
    assert "keep_aspect" in schema["resize"]["properties"] and "justify" in schema["stack"]["properties"]


def test_stack_and_hide_if_empty_through_mcp(server, tmp_path):
    ok(server, "vixl_apply", {"operations": [
        {"type": "variable", "name": "company", "value": "Acme"}]})
    ok(server, "vixl_apply", {"operations": [
        {"type": "text", "text": "Sam", "name": "first", "size": 40, "color": "black"},
        {"type": "text", "text": "${company}", "name": "company", "size": 20, "color": "black", "hide_if_empty": True}]})
    ok(server, "vixl_apply", {"operations": [
        {"type": "stack", "name": "names", "targets": ["first", "company"], "gap": 10, "width": 400, "height": 300,
         "align": "center", "justify": "center"}]})
    assert layers(tmp_path)["company"]["hide_if_empty"] is True
    full = tmp_path / "full.png"
    short = tmp_path / "short.png"
    ok(server, "vixl_export", {"path": "full.png"})
    ok(server, "vixl_export", {"path": "short.png", "variables": {"company": ""}})

    def rows(path):
        return np.nonzero((np.asarray(Image.open(path).convert("L")) < 128).any(axis=1))[0]

    top_full, bottom_full = rows(full)[[0, -1]]
    top_short, bottom_short = rows(short)[[0, -1]]
    assert bottom_short < bottom_full and top_short > top_full
    assert abs((top_short + bottom_short) / 2 - 150) < 25  # Re-centred with the company line gone.
    failed, text = call(server, "vixl_apply", {"operations": [
        {"type": "move", "target": "first", "x": 1, "y": 1}]})
    assert failed and "stack_managed" in text


def test_roll_apply_passes_check_with_unfilled_omit(server, monkeypatch):
    def fake_pair(project, pairing=None, **kwargs):  # Skip the font download; the proofing font will do.
        project.state["typography"] = {"body": "DejaVuSans.ttf", "heading": "DejaVuSans.ttf"}
        return {"origin": "cache", "heading": {"name": "DejaVuSans.ttf"}, "body": {"name": "DejaVuSans.ttf"}}

    monkeypatch.setattr("vixl.typefaces.pair_fonts", fake_pair)
    ok(server, "vixl_document", {"action": "create", "path": "b.vixl", "width": 800, "height": 800})
    rolled = ok(server, "vixl_apply", {"operations": [{
        "type": "roll", "seed": 12, "locks": {"layout": "hero-statement", "palette": "ocean"},
        "slots": {"title": "Launch", "subtitle": "A new beginning", "cta": "Learn more"}}]})["steps"][0]["result"]
    assert rolled["applied"]["layout"]["omitted"] == ["label"]
    report = ok(server, "vixl_check", {"checks": ["blanks"]})
    assert report["errors"] == 0
    ok(server, "vixl_document", {"action": "create", "path": "c.vixl", "width": 800, "height": 800})
    blank = ok(server, "vixl_apply", {"operations": [{
        "type": "roll", "seed": 12, "unfilled": "blank", "locks": {"layout": "hero-statement", "palette": "ocean"},
        "slots": {"title": "Launch"}}]})["steps"][0]["result"]
    assert "label" in blank["applied"]["unfilled_slots"]


def _bar():
    return {"type": "chart", "name": "c", "kind": "bar", "x": 10, "y": 10, "width": 300, "height": 200,
            "data": {"categories": ["a", "b"], "series": [{"name": "s", "values": [1, 2]}]}}


def test_dry_run_proposal_commits_once_and_fails_when_stale(server, tmp_path):  # #615 item 40
    operations = [{"type": "text", "text": "Hello", "size": 20}]
    proposed = ok(server, "vixl_apply", {"operations": operations, "dry_run": True})
    assert proposed["dry_run"] and proposed["proposal_id"].startswith("prop_") and proposed["head"]
    again = ok(server, "vixl_apply", {"operations": operations, "dry_run": True})
    assert again["proposal_id"] == proposed["proposal_id"]  # a hash of the operations, head and options
    assert not layers(tmp_path)
    ok(server, "vixl_apply", {"operations": [{"type": "shape", "shape": "rectangle", "width": 40, "height": 30}]})
    failed, text = call(server, "vixl_apply", {"options": {"proposal": proposed["proposal_id"]}})
    assert failed and "stale_proposal" in text and "text" not in layers(tmp_path)
    fresh = ok(server, "vixl_apply", {"operations": operations, "dry_run": True})
    assert fresh["proposal_id"] != proposed["proposal_id"]
    committed = ok(server, "vixl_apply", {"options": {"proposal": fresh["proposal_id"]}})
    assert committed["proposal"] == fresh["proposal_id"] and not committed["dry_run"]
    assert "text" in layers(tmp_path) and committed["head"] != fresh["head"]
    failed, text = call(server, "vixl_apply", {"options": {"proposal": fresh["proposal_id"]}})
    assert failed and "unknown_proposal" in text  # committed once
    failed, text = call(server, "vixl_apply", {"operations": operations, "options": {"proposal": fresh["proposal_id"]}})
    assert failed and "drop operations" in text


def test_ack_detail_and_inspect_options_reach_the_tools(server, tmp_path):  # #615 items 31, 33-36
    ack = ok(server, "vixl_apply", {"operations": [_bar()], "options": {"detail": "ack"}})
    assert {"ok", "head", "changed", "warnings"} <= set(ack) and ack["ok"] and ack["changed"] == 17
    assert "changes" not in ack
    collapsed = ok(server, "vixl_document", {"options": {"collapse": True}})
    assert collapsed["layer_count"] == 1 and collapsed["layers"][0]["children"] == 16
    page = ok(server, "vixl_document", {"options": {"offset": 2, "limit": 3, "fields": ["bounds"],
                                                    "filter": {"parent": "c", "type": "shape"}}})
    assert len(page["layers"]) == 3 and page["next_offset"] == 5 and set(page["layers"][0]) == {"id", "name", "type", "bounds"}
    ok(server, "vixl_apply", {"operations": [{"type": "text", "text": "Hi", "name": "note"}]})
    since = ok(server, "vixl_document", {"options": {"since": ack["head"]}})
    assert [(x["name"], x["change"]) for x in since["layers"]] == [("note", "added")]


def test_report_path_writes_the_full_report_inside_the_workspace(server, tmp_path):  # #615 item 39
    ok(server, "vixl_apply", {"operations": [_bar()]})
    summary = ok(server, "vixl_check", {"options": {"report_path": "reports/check.json"}})
    report = json.loads((tmp_path / "reports" / "check.json").read_text())
    assert summary["report_path"] == "reports/check.json" and summary["findings"] == len(report["issues"])
    assert len(summary["issues"]) <= 10 and len(json.dumps(summary)) < len(json.dumps(report))
    applied = ok(server, "vixl_apply", {"operations": [{"type": "text", "text": "Hi"}], "check": True,
                                        "options": {"report_path": "apply.json"}})
    full = json.loads((tmp_path / "apply.json").read_text())
    assert applied["report_path"] == "apply.json" and applied["changed"] == 1 and "changes" in full
    assert applied["check"]["findings"] == len(full["check"]["issues"])
    for bad in ("../outside.json", "report.txt"):
        failed, text = call(server, "vixl_check", {"options": {"report_path": bad}})
        assert failed and "report_path" in text
    assert not (tmp_path.parent / "outside.json").exists()

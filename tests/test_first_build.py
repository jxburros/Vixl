"""Fewer calls per first build: one brief response carries what the build needs, a document created for a
purpose returns its starting layout, and the instructions and skill teach apply + check + preview as one call."""

import asyncio
import json
from pathlib import Path

import pytest
from mcp_client import call_tool

from vixl import briefs
from vixl.checks import CHECKS
from vixl.interfaces import mcp_server
from vixl.layouts import IMAGE_KEYS, LAYOUTS, describe
from vixl.resources import catalog
from vixl.schema_docs import SIGNATURE_FIELDS, operation_variant, schema_signature

ROOT = Path(__file__).resolve().parents[1]
# A document created without a purpose returned 305-336 characters before the start block existed.
CREATE_PLAIN_BUDGET = 400
# The start block: 641 (monogram) to 1,166 (editorial-grid) characters, 784 at the median layout.
CREATE_START_BUDGET = 1_200


@pytest.fixture
def call(tmp_path):
    server = mcp_server(workspace=tmp_path)

    def run(tool, **arguments):
        async def go():
            result = await call_tool(server, tool, arguments)
            content = result[0] if isinstance(result, tuple) else result
            return json.loads(next(item.text for item in content if getattr(item, "text", None)))

        return asyncio.run(go())

    return run


def size(value):
    return len(json.dumps(value, separators=(",", ":"), ensure_ascii=False))


@pytest.mark.parametrize("brief", ["poster", "a social post for a bakery", "slide deck", "flyer", "logo", "pattern"])
def test_a_brief_response_carries_the_first_build(brief):
    guide = briefs.guide(brief, seed=3)
    kind, build = guide["kind"], guide["first_build"]
    item = briefs.KINDS[kind]
    # The loop: create and build, the one-call edit with check and preview, export.
    create_step, edit_step, export_step = build["loop"]
    assert "vixl_apply(create=<create>" in create_step and "preview=true" in create_step
    assert "check=true, preview=true" in edit_step
    assert export_step.startswith(f"vixl_export(path='{kind}.")
    # The size to create with, in pixels.
    assert guide["create"]["size"] == item["sizes"][0]
    assert build["canvas"]["width"] > 0 and build["canvas"]["height"] > 0
    # The first layout's slots, each with the registry's hint.
    if item["layouts"]:
        name = guide["create"]["layout"]["name"]
        slots = describe(name)["slots"]
        assert build["layout"]["name"] == name == item["layouts"][0]
        assert {**build["layout"]["slots"], **build["layout"].get("optional", {})} == {
            slot: spec["hint"] for slot, spec in slots.items()}
        assert all(slots[slot]["blank_if_unfilled"] for slot in build["layout"]["slots"])
        assert "seed" in build["layout"]["rolled_unless_given"]
    else:
        assert "layout" not in build and "create.layout" not in create_step
    # The fields of the kind's main operations, from the operation schema.
    shown = item["operations"][:briefs.FIRST_BUILD_OPERATIONS]
    assert list(build["operations"]) == shown
    for name in shown:
        assert build["operations"][name] == schema_signature(operation_variant(name))
    for name in item["operations"][briefs.FIRST_BUILD_OPERATIONS:]:
        assert name in build["more"]
    # Craft notes are the opening of the registry's texts, not a second copy.
    texts = catalog("guidance")
    for name, text in build.get("craft", {}).items():
        assert name in item["guidance"] and texts[name].startswith(text.rstrip("."))
        assert len(text) <= briefs.CRAFT_TEXT
    # The checks that run and the starter suite.
    assert build["checks"]["run_by_check"] == list(CHECKS) and build["checks"]["suite"] == guide["tests"]["starter_suite"]


def test_craft_notes_follow_the_guidance_registry(monkeypatch):
    from vixl import guidance

    monkeypatch.setitem(guidance.GUIDANCE, "layout", "Start from the changed text. Then align.")
    assert briefs.guide("poster", seed=1)["first_build"]["craft"]["layout"] == "Start from the changed text. Then align."


def test_a_signature_types_the_first_fields_and_names_the_rest():
    signature = schema_signature(operation_variant("layout-apply"))
    assert signature["required"] == {"name": "string"} and len(signature["fields"]) == SIGNATURE_FIELDS
    assert "title" in signature["more_fields"] and "example" not in signature and "full" not in signature
    small = schema_signature(operation_variant("look"))
    assert "more_fields" not in small and small["fields"]["amount"] == "number"


def test_the_brief_create_object_builds_checks_previews_and_exports(call, tmp_path, monkeypatch):
    monkeypatch.setenv("VIXL_OFFLINE", "1")
    guide = call("vixl_reference", topic="poster")
    create = guide["create"]
    create["layout"].update({slot: "Night market" for slot in guide["first_build"]["layout"]["slots"]
                             if slot not in IMAGE_KEYS})
    built = call("vixl_apply", create=create, preview=True)
    assert built["layout"]["name"] == create["layout"]["name"] and "check" in built
    assert set(built["check"]["checked"]["checks"]) == set(guide["first_build"]["checks"]["run_by_check"])
    exported = call("vixl_export", path="poster.png")
    assert exported["format"] == "PNG" and (tmp_path / "poster.png").is_file()


@pytest.mark.parametrize("arguments", [{"purpose": "poster"}, {"purpose": "social"}, {"size": "instagram-post"},
                                       {"purpose": "slides"}, {"purpose": "logo"}])
def test_create_with_a_purpose_returns_the_starting_layout(call, arguments, monkeypatch):
    monkeypatch.setenv("VIXL_OFFLINE", "1")
    created = call("vixl_document", action="create", path="piece.vixl", **arguments)
    start = created["start"]
    name = start["layout"]
    slots = describe(name)["slots"]
    assert name in LAYOUTS and {**start["slots"], **start.get("optional", {})} == {
        slot: spec["hint"] for slot, spec in slots.items()}
    assert start["slots"] and all(slots[slot]["blank_if_unfilled"] for slot in start["slots"])
    assert start["rolled"]["palette"] and start["rolled"]["type_scale"]
    assert start["safe_area"] and start["margin"] > 0
    assert name not in start["other_layouts"] and 0 < len(start["other_layouts"]) <= briefs.OTHER_LAYOUTS
    assert f"name: '{name}'" in start["next"] and "check=true, preview=true" in start["next"]
    # The next call as the block gives it: a sparse layout-apply takes the document's rolled choices.
    applied = call("vixl_apply", operations=[{"type": "layout-apply", "name": name,
                                              **{slot: "Open studio" for slot in start["slots"]
                                                 if slot not in IMAGE_KEYS}}])
    assert applied["layout"]["palette"] == start["rolled"]["palette"]


def test_the_start_block_points_at_a_guide_that_exists(call, monkeypatch):
    monkeypatch.setenv("VIXL_OFFLINE", "1")
    created = call("vixl_document", action="create", path="social.vixl", purpose="social")
    assert "vixl_reference('social-card')" in created["start"]["next"]
    assert "first_build" in briefs.guide("social-card")


@pytest.mark.parametrize("arguments", [{}, {"width": 800, "height": 600},
                                       {"purpose": "poster", "options": {"house_style": "off"}}])
def test_create_without_a_purpose_or_direction_does_not_grow(call, arguments, monkeypatch):
    monkeypatch.setenv("VIXL_OFFLINE", "1")
    created = call("vixl_document", action="create", path="plain.vixl", **arguments)
    assert "start" not in created and size(created) <= CREATE_PLAIN_BUDGET
    assert set(created) <= {"path", "layer_count", "head", "canvas", "seed", "creation"}


def test_starting_layout_needs_a_purpose_and_a_rolled_layout():
    canvas = {"width": 1000, "height": 2000, "safe": 50}
    assert briefs.starting_layout(None, canvas) is None
    assert briefs.starting_layout({"direction": {"layout": "hero-statement"}}, canvas) is None
    assert briefs.starting_layout({"purpose": "poster", "direction": {}}, canvas) is None
    block = briefs.starting_layout({"purpose": "poster", "direction": {"layout": "hero-statement", "margin": 0.1}}, canvas)
    assert block["margin"] == 100 and block["safe_area"] == 50 and "title" in block["slots"]


def test_the_start_block_stays_small_for_every_layout():
    canvas = {"width": 1080, "height": 1920, "safe": {"left": 60, "top": 250, "right": 60, "bottom": 250}}
    direction = {"palette": "midnight-coral", "mode": "light", "type_scale": "augmented-fourth", "density": "balanced",
                 "align": "center", "margin": 0.1}
    for name in LAYOUTS:
        block = briefs.starting_layout({"purpose": "social", "direction": {**direction, "layout": name}}, canvas)
        assert size(block) <= CREATE_START_BUDGET, name


def test_instructions_and_skill_teach_apply_check_preview_as_one_call(tmp_path):
    text = mcp_server(workspace=tmp_path).instructions
    assert "vixl_reference(BRIEF) first" in text
    assert "vixl_apply(operations=[…], check=true, preview=true)" in text
    skill = (ROOT / "skills/vixl/SKILL.md").read_text(encoding="utf-8")
    loop = skill[skill.index("## The core loop"):skill.index("## Top gotchas")]
    assert "**Apply, check and look in one call**: `vixl_apply(operations=[…], check=true, preview=true)`" in loop
    assert "first_build" in skill and "`start`" in skill
    workflow = (ROOT / "skills/vixl/references/workflow.md").read_text(encoding="utf-8")
    assert "**Apply, check and look in one call:**" in workflow and "first_build" in workflow
    # No skill page shows a bare check call followed by a bare render call as the way to finish an edit.
    for page in (ROOT / "skills/vixl").rglob("*.md"):
        assert "vixl_check() ; vixl_render()" not in page.read_text(encoding="utf-8"), page.name

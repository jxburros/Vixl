"""The fixed release-quality briefs are scored for every version and compared with the version before."""
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).parent.parent))

from evals import release_quality as quality  # noqa: E402
from vixl import __version__  # noqa: E402


def entry(version, craft=1.0, passed=True, calls=4, agent="reference"):
    return {"version": version, "agent": agent, "briefs": {"craft-poster-event": {
        "passed": passed, "tool_calls": calls, "craft_score": craft}}, "mean_craft_score": craft,
        "mean_tool_calls": calls, "passed": int(passed)}


def test_the_current_version_is_recorded_and_a_fresh_run_does_not_score_below_it():
    history = quality.load()
    recorded = [item for item in history["entries"] if item["version"] == __version__ and item["agent"] == "reference"]
    assert recorded, (f"No release-quality entry for {__version__}: run python -m evals.release_quality --record "
                      "and commit evals/quality-history.json")
    fresh = quality.measure()
    assert set(fresh["briefs"]) == set(quality.BRIEFS)
    drops, _ = quality.compare(fresh, recorded[0])
    assert not drops, drops
    before = quality.previous(history, fresh)
    if before is not None:
        assert not quality.compare(fresh, before)[0], "a score fell against the previous release"


def test_a_drop_against_the_previous_version_is_reported_and_same_version_entries_are_replaced():
    history = {"entries": [entry("0.9.0", 0.9), entry("0.10.0", 1.0), entry("0.10.0", 0.2, agent="claude")]}
    now = entry("0.11.0", 0.8)
    before = quality.previous(history, now)
    assert before["version"] == "0.10.0" and before["agent"] == "reference"  # numeric order, same agent
    drops, _ = quality.compare(now, before)
    assert drops == ["craft-poster-event: craft 1.0 -> 0.8", "mean craft 1.0 -> 0.8"]
    assert quality.compare(entry("0.11.0", 0.98), before) == ([], [])
    assert quality.compare(entry("0.11.0", passed=False), before)[0] == [
        "craft-poster-event: passed in 0.10.0, fails now"]
    assert quality.compare(now, None)[0] == []
    quality.record(history, now)
    quality.record(history, entry("0.11.0", 0.95))
    assert [(i["version"], i["agent"]) for i in history["entries"]] == [
        ("0.11.0", "reference"), ("0.10.0", "reference"), ("0.10.0", "claude"), ("0.9.0", "reference")]
    assert "Drops" in quality.markdown(now, before, drops, [])


def test_the_history_file_is_valid_json_with_one_entry_per_version_and_agent():
    data = json.loads(quality.HISTORY.read_text(encoding="utf-8"))
    keys = [(item["version"], item["agent"], item.get("model")) for item in data["entries"]]
    assert len(keys) == len(set(keys))

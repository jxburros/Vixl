"""Grouping an agent's calls by purpose and ranking the sequences that could become one call (plan stage 1.2)."""
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).parent.parent))

from evals import call_breakdown as breakdown  # noqa: E402


def step(tool, output="", error=False, **data):
    return {"tool": f"vixl_{tool}", "input": data, "error": error, "output": output}


RUN = [step("reference"), step("reference", topic="poster"), step("document", action="create", path="a.vixl"),
       step("apply", operations=[{}]), step("check"), step("apply", operations=[{}]),
       step("apply", operations=[{}], check=True, output='{"passed": false, "by_action": {"fix": [0]}}'),
       step("apply", operations=[{}], check=True), step("render"), step("document", action="inspect"),
       step("export", path="a.png", error=True), step("export", path="a.png")]


def test_calls_are_grouped_by_purpose_and_an_apply_after_findings_is_a_fix():
    kinds = [breakdown.purpose(s, RUN[i - 1] if i else None) for i, s in enumerate(RUN)]
    assert kinds == ["reference", "reference", "create", "apply", "check", "fix", "apply", "fix", "render", "inspect",
                     "export", "export"]
    report = breakdown.analyse({"a": RUN, "b": RUN})
    assert report["runs"] == 2 and report["calls"] == 24 and report["median_calls"] == 12 and report["errors"] == 2
    assert report["purposes"]["fix"] == {"calls": 4, "share": 0.167}
    assert sum(row["calls"] for row in report["purposes"].values()) == 24


def test_sequences_are_ranked_by_the_calls_they_would_save():
    report = breakdown.analyse({"a": RUN, "b": RUN})
    top = report["sequences_by_purpose"]
    assert len(top) == breakdown.TOP and top == sorted(top, key=lambda row: -row["saves"])
    assert all(row["saves"] == row["count"] * (len(row["sequence"]) - 1) for row in top)
    assert any("create" in row["sequence"] for row in top)
    assert any("apply(check)" in row["sequence"] for row in report["sequences_by_call"])
    assert "Call-reduction targets" in breakdown.markdown(report)


def test_traces_are_read_from_results_files_and_run_folders(tmp_path):
    (tmp_path / "results.json").write_text(json.dumps({"results": [{"task": "t1", "trace": RUN}]}))
    folder = tmp_path / "runs" / "T01" / "claude-V" / "src"
    folder.mkdir(parents=True)
    (folder / "trace.json").write_text(json.dumps(RUN[:3]))
    runs = breakdown.traces([tmp_path])
    assert sorted(len(steps) for steps in runs.values()) == [3, 12]
    assert breakdown.main([str(tmp_path / "results.json"), "--json"]) == 0

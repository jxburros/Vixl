"""Quality per release: a small fixed set of briefs scored on every version, compared with the version before.

    python -m evals.release_quality                 # run the set offline and compare with the previous release
    python -m evals.release_quality --record        # also store this version's scores in evals/quality-history.json
    python -m evals.release_quality --check         # exit 1 when a score fell (CI and the release checklist)
    python -m evals.release_quality --agent claude --judge --record   # a live run (spends API credits)

The full tool comparison runs rarely, so a drop in craft between two releases used to go unnoticed until the next
one. This keeps one record per version and agent: for each brief whether it passed, its craft score (the
composition checks on the finished document, 0-1), its tool calls and, with ``--judge``, the rubric mean.
``reference`` entries replay the scripted solutions, so they move only when a default, a layout or a check
changes what a finished page looks like; ``claude`` entries are a model doing the briefs and also move with the
guidance. The comparison is always against the newest earlier version recorded for the same agent.

``tests/test_release_quality.py`` fails when the current version has no reference entry or a fresh run scores
below it, so a release cannot ship without recording its scores.
"""

import argparse
import datetime
import json
from pathlib import Path
import sys

HISTORY = Path(__file__).parent / "quality-history.json"
# Sparse briefs that say what to make and nothing about how it should look, plus four everyday first builds.
BRIEFS = ("craft-poster-event", "craft-menu-prices", "craft-report-cover", "craft-social-quote",
          "layout-filled", "story-list", "youtube-thumbnail", "deck-pptx")
TOLERANCE = 0.05  # a craft or judge score may fall this much before it counts as a drop
CALL_GROWTH = 1.25  # a live run needing this many times the calls is reported


def version_key(version):
    return tuple(int(part) if part.isdigit() else 0 for part in version.split("."))


def load(path=HISTORY):
    if not Path(path).is_file():
        return {"description": "Scores of the fixed release-quality briefs per version (evals/release_quality.py).",
                "entries": []}
    return json.loads(Path(path).read_text(encoding="utf-8"))


def measure(agent_name="reference", model=None, effort=None, judge=None):
    """Run the fixed briefs and return this version's entry."""
    from evals.harness import ClaudeAgent, ReferenceAgent, load_tasks, run
    from vixl import __version__

    tasks = [task for task in load_tasks() if task["id"] in BRIEFS]
    missing = sorted(set(BRIEFS) - {task["id"] for task in tasks})
    if missing:
        raise SystemExit(f"Missing eval tasks: {', '.join(missing)}")
    agent = ClaudeAgent(model, effort, 40) if agent_name == "claude" else ReferenceAgent()
    results, summary = run(tasks, agent, judge=judge)
    briefs = {}
    for result in sorted(results, key=lambda r: r["task"]):
        row = {"passed": bool(result["passed"]), "tool_calls": result["tool_calls"]}
        if result.get("craft_score") is not None:
            row["craft_score"] = result["craft_score"]
        if isinstance(result.get("judge"), dict) and "mean" in result["judge"]:
            row["judge"] = result["judge"]["mean"]
        briefs[result["task"]] = row
    entry = {"version": __version__, "agent": agent_name, "date": datetime.date.today().isoformat(), "briefs": briefs,
             "passed": summary["passed"], "mean_tool_calls": summary["mean_tool_calls"]}
    if agent_name == "claude":
        entry.update(model=model, effort=effort)
    for key in ("mean_craft_score", "mean_judge_score"):
        if key in summary:
            entry[key] = summary[key]
    return entry


def previous(history, entry):
    """The newest entry of an earlier version for the same agent (and model, for live runs)."""
    earlier = [item for item in history["entries"]
               if item["agent"] == entry["agent"] and item.get("model") == entry.get("model")
               and version_key(item["version"]) < version_key(entry["version"])]
    return max(earlier, key=lambda item: version_key(item["version"]), default=None)


def compare(entry, before):
    """``(drops, notes)`` of ``entry`` against ``before``: drops fail ``--check``, notes are reported."""
    drops, notes = [], []
    if before is None:
        return drops, ["no earlier version recorded for this agent: nothing to compare"]
    for name, row in entry["briefs"].items():
        old = before["briefs"].get(name)
        if old is None:
            notes.append(f"{name}: new brief")
            continue
        if old["passed"] and not row["passed"]:
            drops.append(f"{name}: passed in {before['version']}, fails now")
        for key, label in (("craft_score", "craft"), ("judge", "judge")):
            if key in old and key in row and row[key] < old[key] - TOLERANCE:
                drops.append(f"{name}: {label} {old[key]} -> {row[key]}")
            elif key in old and key in row and row[key] > old[key] + TOLERANCE:
                notes.append(f"{name}: {label} {old[key]} -> {row[key]} (better)")
        if entry["agent"] != "reference" and row["tool_calls"] > old["tool_calls"] * CALL_GROWTH:
            notes.append(f"{name}: tool calls {old['tool_calls']} -> {row['tool_calls']}")
    for key, label in (("mean_craft_score", "mean craft"), ("mean_judge_score", "mean judge")):
        if key in before and key in entry and entry[key] < before[key] - TOLERANCE / 2:
            drops.append(f"{label} {before[key]} -> {entry[key]}")
    return drops, notes


def record(history, entry):
    """Replace the entry of the same version, agent and model, or add it; newest version first."""
    same = lambda item: (item["version"], item["agent"], item.get("model")) == (  # noqa: E731
        entry["version"], entry["agent"], entry.get("model"))
    history["entries"] = [item for item in history["entries"] if not same(item)] + [entry]
    history["entries"].sort(key=lambda item: (version_key(item["version"]), item["agent"]), reverse=True)
    return history


def markdown(entry, before, drops, notes):
    title = f"## Release quality: {entry['version']} ({entry['agent']}"
    title += f", {entry['model']})" if entry.get("model") else ")"
    lines = [title, "", f"Compared with {before['version']}." if before else "No earlier version to compare with.", "",
             "| Brief | Passed | Craft | Judge | Calls | Before (craft · calls) |", "| --- | --- | ---: | ---: | ---: | --- |"]
    for name, row in entry["briefs"].items():
        old = (before or {}).get("briefs", {}).get(name)
        was = f"{old.get('craft_score', '–')} · {old['tool_calls']}" if old else "–"
        lines.append(f"| {name} | {'yes' if row['passed'] else 'no'} | {row.get('craft_score', '–')} | "
                     f"{row.get('judge', '–')} | {row['tool_calls']} | {was} |")
    lines += ["", f"Mean craft {entry.get('mean_craft_score', '–')}, mean calls {entry['mean_tool_calls']}."]
    if drops:
        lines += ["", "**Drops:**", *[f"- {item}" for item in drops]]
    if notes:
        lines += ["", "Notes:", *[f"- {item}" for item in notes]]
    return "\n".join(lines) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--agent", choices=["reference", "claude"], default="reference")
    parser.add_argument("--model", default="claude-opus-5-5")
    parser.add_argument("--effort", choices=["low", "medium", "high", "xhigh", "max"])
    parser.add_argument("--judge", action="store_true", help="add a model's rubric score per craft brief (API)")
    parser.add_argument("--record", action="store_true", help="store this version's entry in the history file")
    parser.add_argument("--check", action="store_true", help="exit 1 when a score fell against the previous version")
    parser.add_argument("--history", default=str(HISTORY))
    args = parser.parse_args(argv)
    judge = None
    if args.judge:
        from evals.judge import Judge

        judge = Judge(args.model, None)
    entry = measure(args.agent, args.model, args.effort, judge)
    history = load(args.history)
    before = previous(history, entry)
    drops, notes = compare(entry, before)
    print(markdown(entry, before, drops, notes))
    if args.record:
        Path(args.history).write_text(json.dumps(record(history, entry), indent=2) + "\n", encoding="utf-8")
        print(f"Recorded {entry['version']} ({entry['agent']}) in {args.history}")
    return 1 if args.check and drops else 0


if __name__ == "__main__":
    sys.exit(main())

"""Where an agent's calls go: tool calls grouped by purpose, and the call sequences that could become one call.

    python -m evals.call_breakdown PATH [PATH ...]     # results.json of evals.run, or trace.json files / run folders
    python -m evals.call_breakdown runs-2026-12-11-0.37.0 --json

Reads the traces the harness records (``evals.run`` writes them into ``results.json``; ``evals.craft_rerun`` keeps
one ``src/trace.json`` per brief and round) and answers the two questions of a call-reduction pass:

- **Purpose.** Every call is one of ``reference`` (reading guidance or fields), ``inspect`` (looking at the
  document's data), ``create``, ``apply``, ``fix`` (an apply that follows a check or an apply that reported
  findings), ``check``, ``render``, ``export``, ``job`` or ``other``; a call that returned an error is counted
  under ``error`` as well.
- **Sequences.** The most common runs of two to four consecutive calls, by purpose and by tool and action, ranked
  by the calls they would save if each run became one call.
"""

import argparse
from collections import Counter
import json
from pathlib import Path
import sys

PURPOSES = ("reference", "inspect", "create", "apply", "fix", "check", "render", "export", "job", "other")
INSPECT_ACTIONS = ("inspect", "list", "open", "get", "info", "layers", "status", "measure", "find")
FINDINGS = ('"fix"', "needs a fix", '"passed": false', "passed: false")
TOP = 5


def _short(tool):
    return tool.split("__")[-1].removeprefix("vixl_")


def purpose(step, previous=None):
    """The purpose of one trace step, given the step before it."""
    tool = _short(step.get("tool", ""))
    data = step.get("input") if isinstance(step.get("input"), dict) else {}
    action = str(data.get("action") or (data.get("options") or {}).get("action") or "")
    if tool == "reference":
        return "reference"
    if tool == "document":
        if action == "create" or "create" in data:
            return "create"
        return "inspect" if action in INSPECT_ACTIONS or not action else "other"
    if tool == "apply":
        if data.get("workflow"):
            return "apply"
        after_check = previous is not None and (
            _short(previous.get("tool", "")) == "check"
            or (_short(previous.get("tool", "")) == "apply" and any(m in str(previous.get("output", "")) for m in FINDINGS)))
        return "fix" if after_check else "apply"
    return tool if tool in ("check", "render", "export", "job") else "other"


def label(step):
    """Tool plus the detail that tells calls apart: the action, the workflow or the reference topic."""
    tool = _short(step.get("tool", ""))
    data = step.get("input") if isinstance(step.get("input"), dict) else {}
    detail = data.get("action") or data.get("workflow") or (data.get("topic") if tool == "reference" else None)
    if tool == "apply" and not detail:
        detail = "+".join(flag for flag in ("check", "preview") if data.get(flag)) or None
    return f"{tool}({detail})" if detail else tool


def traces(paths):
    """``{name: [steps]}`` from results.json files, trace.json files and folders that hold them."""
    found = {}
    for raw in paths:
        path = Path(raw)
        files = [path] if path.is_file() else sorted(path.rglob("trace.json")) + sorted(path.rglob("results.json"))
        for file in files:
            data = json.loads(file.read_text(encoding="utf-8"))
            if isinstance(data, dict) and "results" in data:
                for result in data["results"]:
                    found[f"{file}:{result['task']}"] = result.get("trace", [])
            elif isinstance(data, list):
                found[str(file)] = data
    return found


def analyse(runs):
    """The breakdown of ``{name: [steps]}``: per-purpose counts and shares, per-run medians, ranked sequences."""
    by_purpose, errors, per_run = Counter(), 0, []
    by_kind, by_label = Counter(), Counter()
    for steps in runs.values():
        kinds = [purpose(step, steps[i - 1] if i else None) for i, step in enumerate(steps)]
        by_purpose.update(kinds)
        errors += sum(1 for step in steps if step.get("error"))
        per_run.append(len(steps))
        labels = [label(step) for step in steps]
        for size in (2, 3, 4):
            for sequence, counter in ((kinds, by_kind), (labels, by_label)):
                seen = Counter(tuple(sequence[i:i + size]) for i in range(len(sequence) - size + 1))
                counter.update(seen)
    total = sum(by_purpose.values())
    ordered = sorted(per_run)

    def ranked(counter):
        # A run of n calls that became one call saves n - 1 calls each time it occurs.
        rows = [{"sequence": list(seq), "count": count, "saves": count * (len(seq) - 1)}
                for seq, count in counter.items() if count >= 2 and len(set(seq)) > 1]
        return sorted(rows, key=lambda row: (-row["saves"], -row["count"], row["sequence"]))[:TOP]

    return {
        "runs": len(runs), "calls": total, "errors": errors,
        "median_calls": ordered[len(ordered) // 2] if ordered else 0,
        "purposes": {name: {"calls": by_purpose[name], "share": round(by_purpose[name] / total, 3) if total else 0}
                     for name in PURPOSES if by_purpose[name]},
        "sequences_by_purpose": ranked(by_kind), "sequences_by_call": ranked(by_label),
    }


def markdown(report):
    lines = [f"## Call breakdown: {report['runs']} run(s), {report['calls']} calls "
             f"(median {report['median_calls']} per run, {report['errors']} errors)", "",
             "| Purpose | Calls | Share |", "| --- | ---: | ---: |"]
    lines += [f"| {name} | {row['calls']} | {row['share']:.0%} |" for name, row in
              sorted(report["purposes"].items(), key=lambda item: -item[1]["calls"])]
    for key, title in (("sequences_by_purpose", "Call-reduction targets (by purpose)"),
                       ("sequences_by_call", "Call-reduction targets (by call)")):
        lines += ["", f"### {title}", "", "| Rank | Sequence | Times | Calls saved as one call |", "| ---: | --- | ---: | ---: |"]
        lines += [f"| {rank} | {' → '.join(row['sequence'])} | {row['count']} | {row['saves']} |"
                  for rank, row in enumerate(report[key], 1)]
    return "\n".join(lines) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("paths", nargs="+", help="results.json, trace.json files, or folders holding them")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    runs = traces(args.paths)
    if not runs:
        parser.error("No traces found")
    report = analyse(runs)
    print(json.dumps(report, indent=2) if args.json else markdown(report))
    return 0


if __name__ == "__main__":
    sys.exit(main())

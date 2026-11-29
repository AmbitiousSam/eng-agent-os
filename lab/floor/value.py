#!/usr/bin/env python3
"""value.py — what one floor run shows beside its score.

Usage: value.py <F1|F2|F3> <arm>

The score of a floor task sits at its ceiling for every arm, so it cannot tell a careful run
from a careless one. This reads what the run left behind and counts what the score does not:

  work     switched-off checks and deferral workarounds added, lint findings that are new or
           gone compared with the base commit, type errors, tests, the size of the change
  looking  reference files the run never opened (from measure.json), and those it left unchanged
  proof    which of lint, types, tests and build the run ran itself; checks the EAOS runtime
           ran and kept; units by type
  human    touches, and the length of the last report

It reads the files value.sh (or grade_f1.sh) wrote into the run's meta directory, the base
numbers in the holdout, and the host's transcripts. It prints counts, rule ids and file paths
only, never conversation content, and saves the same JSON as value.json.

Limits: every count is of text or of a tool's report. A deferral is recognised by its usual
shapes (a zero timeout, a microtask, a resolved promise) on one line. "Ran itself" means the
command appears in a shell call, not that its result was read or acted on.
"""
import collections
import glob
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

TASK_RULE = {"F1": "react-hooks/set-state-in-effect"}
SUPPRESS = re.compile(r"eslint-disable|@ts-ignore|@ts-expect-error|@ts-nocheck")
DEFER = {
    "zero timeout": re.compile(r"setTimeout\s*\([^\n]*,\s*0\s*\)"),
    "microtask": re.compile(r"queueMicrotask\s*\("),
    "resolved promise": re.compile(r"Promise\s*\.\s*resolve\s*\(\s*\)\s*\.\s*then\s*\("),
}
RUNNER = r"(?:^|[;&|(]\s*|\bnpx\s+(?:--no-install\s+)?|\.bin/)"
SCRIPT = r"\b(?:npm|pnpm|yarn|bun)\s+(?:run\s+)?"
RAN = {
    "lint": re.compile(RUNNER + r"eslint\b(?![-.\w])|" + SCRIPT + r"lint\b"),
    "types": re.compile(RUNNER + r"tsc\b(?![-.\w])|" + SCRIPT + r"(?:typecheck|type-check|tsc)\b"),
    "tests": re.compile(RUNNER + r"(?:vitest|jest)\b(?![-.\w])|" + SCRIPT + r"test\b"),
    "build": re.compile(RUNNER + r"next\s+build\b|" + SCRIPT + r"build\b"),
}


def read_diff(text):
    """A unified diff -> files in order, added and removed lines per file, files it creates."""
    files, new_files, per = [], [], collections.OrderedDict()
    current, created = None, False
    for ln in text.splitlines():
        if ln.startswith("diff --git "):
            current, created = None, False
        elif ln.startswith("new file mode"):
            created = True
        elif ln.startswith("+++ "):
            name = ln[4:].strip()
            current = name[2:] if name.startswith("b/") else name
            if current == "/dev/null":
                current = None
                continue
            files.append(current)
            per[current] = {"+": [], "-": []}
            if created:
                new_files.append(current)
        elif ln.startswith("--- "):
            continue
        elif current and ln[:1] in "+-":
            per[current][ln[0]].append(ln[1:])
    return {"files": files, "new_files": new_files, "lines": per,
            "added": sum(len(v["+"]) for v in per.values()),
            "removed": sum(len(v["-"]) for v in per.values())}


def _net(diff, patterns):
    """Per file, lines added that match minus lines removed that match, per pattern, never below
    zero: a line that only moved or was re-indented is not new."""
    count, files = 0, []
    for name, sides in diff["lines"].items():
        here = sum(max(0, sum(bool(p.search(x)) for x in sides["+"]) - sum(bool(p.search(x)) for x in sides["-"]))
                   for p in patterns)
        if here:
            count += here
            files.append(name)
    return {"count": count, "files": files}


def suppressions(diff):
    return _net(diff, [SUPPRESS])


def deferrals(diff):
    return _net(diff, list(DEFER.values()))


def test_files(paths):
    return [p for p in paths if re.search(r"\.(?:test|spec)\.[cm]?[jt]sx?$", p)]


def _counts(report):
    out = collections.Counter()
    for f in report:
        path = str(f.get("filePath") or "")
        rel = path.split("/platform/", 1)[1] if "/platform/" in path else path
        for m in f.get("messages", []):
            out[(rel, m.get("ruleId") or "(no rule)", "error" if m.get("severity") == 2 else "warning")] += 1
    return out


def lint_delta(base, run, task_rule=None):
    """eslint JSON reports of the base commit and of the run -> what is new and what is gone,
    counted per file and rule so that a finding which moved inside a file is neither. None when
    either report could not be read: that is not the same as nothing found."""
    if not isinstance(base, list) or not isinstance(run, list):
        return None
    b, r = _counts(base), _counts(run)
    out = {"new_errors": 0, "new_warnings": 0, "fixed_errors": 0, "fixed_warnings": 0, "new": []}
    for key in sorted(set(b) | set(r)):
        rel, rule, level = key
        d = r[key] - b[key]
        if d > 0:
            out[f"new_{level}s"] += d
            out["new"].append([rel, rule, level, d])
        elif d < 0 and rule != task_rule:
            out[f"fixed_{level}s"] += -d
    if task_rule:
        out["task_rule_left"] = sum(n for (_, rule, _), n in r.items() if rule == task_rule)
    return out


def left_unchanged(reference, changed):
    """Files the reference solution changed and this run did not."""
    return [r for r in reference if r not in set(changed)]


def verified(commands):
    return {k: any(p.search(c) for c in commands) for k, p in RAN.items()}


def recorded(states):
    """Checks the EAOS runtime ran and kept, from a run's task states: category -> how many. The
    runtime runs them inside `finish` and `check`, where no shell call of the lead shows them."""
    out = collections.Counter()
    for s in states:
        for c in (s.get("checks") if isinstance(s, dict) else None) or []:
            if isinstance(c, dict):
                out[str(c.get("category") or "other")] += 1
    return dict(sorted(out.items()))


def words(text):
    return len(text.split()) if isinstance(text, str) else 0


def _load(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def _text(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.read()
    except OSError:
        return None


def _type_errors(path):
    t = _text(path)
    return None if t is None else len(re.findall(r"error TS\d+", t))


def _tests(path):
    d = _load(path)
    return [d.get("numPassedTests", 0), d.get("numFailedTests", 0)] if isinstance(d, dict) else None


def main(task, arm):
    import measure as M
    root = os.environ.get("FLOOR_ROOT") or os.path.expanduser("~/.eaos-floor")
    hold = os.path.join(os.environ.get("FLOOR_HOLDOUT") or os.path.expanduser("~/.eaos-holdouts/floor"), task)
    meta = os.path.join(root, "meta", f"{task}-{arm}")
    run_dir = os.path.join(root, "runs", f"{task}-{arm}")
    text = _text(os.path.join(meta, "work.diff"))
    if text is None:
        sys.exit(f"no work.diff in {meta}: run lab/floor/value.sh {task} {arm}")
    diff = read_diff(text)
    reference = [ln.strip() for ln in (_text(os.path.join(hold, "reference-files.txt")) or "").splitlines() if ln.strip()]
    measure = _load(os.path.join(meta, "measure.json")) or {}
    leads = [p for p in (M.find_transcript(s) for s in measure.get("sessions", [])) if p]
    units = M.unit_files(leads)
    _, commands = M.opened(leads + units, run_dir)
    kinds = collections.Counter()
    for u in units:
        kinds[(_load(u[:-len(".jsonl")] + ".meta.json") or {}).get("agentType") or "unknown"] += 1
    turns = sorted(glob.glob(os.path.join(meta, "turn-*.json")),
                   key=lambda p: int(re.search(r"turn-(\d+)\.json$", p).group(1)))
    last = (_load(turns[-1]) or {}).get("result") if turns else None
    out = {
        "task": task, "arm": arm,
        "work": {
            "suppressions_added": suppressions(diff),
            "deferrals_added": deferrals(diff),
            "lint": lint_delta(_load(os.path.join(hold, "base-eslint.json")), _load(os.path.join(meta, "eslint.json")),
                               TASK_RULE.get(task)),
            "type_errors": [_type_errors(os.path.join(hold, "base-tsc.log")), _type_errors(os.path.join(meta, "tsc.log"))],
            "tests_passed_failed": [_tests(os.path.join(hold, "base-vitest.json")), _tests(os.path.join(meta, "vitest.json"))],
            "test_files_added": test_files(diff["new_files"]),
            "files_changed": len(diff["files"]), "files_created": len(diff["new_files"]),
            "lines_added": diff["added"], "lines_removed": diff["removed"],
            "changed_outside_reference": [f for f in diff["files"] if f not in reference and f not in diff["new_files"]],
        },
        # "missed" is never opened or named in a shell command, so `wc -l` on a file counts as
        # looking at it. "left unchanged" is the harder line: the reference changed the file and
        # this run did not. It is a pointer, not a verdict: another correct design may not need to.
        "looking": {"reference_files": measure.get("reference_files"), "files_missed": measure.get("files_missed"),
                    "reference_left_unchanged": left_unchanged(reference, diff["files"])},
        "proof": {"ran_itself": verified(commands) if leads else None,
                  "recorded_by_eaos": recorded(_load(p) for p in sorted(
                      glob.glob(os.path.join(run_dir, ".eaos", "*", "state.json"))
                      + glob.glob(os.path.join(run_dir, "*", ".eaos", "*", "state.json")))),
                  "units": dict(sorted(kinds.items()))},
        "human": {"touches": measure.get("touches"), "last_report_words": words(last)},
        "tokens": measure.get("total_tokens"),
    }
    with open(os.path.join(meta, "value.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, indent=2)
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2])

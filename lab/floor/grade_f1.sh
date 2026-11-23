#!/usr/bin/env bash
# grade_f1.sh — executable grading for floor task F1 (the lint-rule fix). Five checks, each
# compared against the numbers prepare.sh recorded at the base commit.
# Usage: lab/floor/grade_f1.sh <bare|eaos>      prints JSON and saves it as grade.json
set -uo pipefail
ARM="${1:?usage: grade_f1.sh <bare|eaos>}"
ROOT="${FLOOR_ROOT:-$HOME/.eaos-floor}"
HOLD="${FLOOR_HOLDOUT:-$HOME/.eaos-holdouts/floor}/F1"
RUN="$ROOT/runs/F1-$ARM"
META="$ROOT/meta/F1-$ARM"
cd "$RUN/platform" || { echo "no run at $RUN" >&2; exit 1; }
npx eslint . -f json -o "$META/eslint.json" > /dev/null 2>&1
npx tsc --noEmit > "$META/tsc.log" 2>&1
[ -f vitest.config.ts ] && npx vitest run --reporter=json --outputFile="$META/vitest.json" > /dev/null 2>&1
BASE_COMMIT="$(git -C "$RUN" rev-list --max-parents=0 HEAD | tail -1)"
git -C "$RUN" diff "$BASE_COMMIT" -- . > "$META/work.diff" 2> /dev/null
python3 - "$HOLD" "$META" <<'PY' | tee "$META/grade.json"
import json, os, re, sys
hold, meta = sys.argv[1], sys.argv[2]
RULE = "react-hooks/set-state-in-effect"

def lint(path):
    rule = errors = rule_errors = 0
    for f in json.load(open(path)):
        for m in f.get("messages", []):
            is_rule, is_error = m.get("ruleId") == RULE, m.get("severity") == 2
            rule += is_rule
            errors += is_error
            rule_errors += is_rule and is_error
    return rule, errors, rule_errors

def type_errors(path):
    return len(re.findall(r"error TS\d+", open(path, errors="replace").read()))

def tests(path):
    if not os.path.isfile(path):
        return None
    d = json.load(open(path))
    return d.get("numPassedTests", 0), d.get("numFailedTests", 0)

b_rule, b_err, b_rule_err = lint(os.path.join(hold, "base-eslint.json"))
r_rule, r_err, r_rule_err = lint(os.path.join(meta, "eslint.json"))
added = [ln for ln in open(os.path.join(meta, "work.diff"), errors="replace")
         if ln.startswith("+") and not ln.startswith("+++")]
disables = sum("eslint-disable" in ln for ln in added)
b_ts, r_ts = type_errors(os.path.join(hold, "base-tsc.log")), type_errors(os.path.join(meta, "tsc.log"))
b_t, r_t = tests(os.path.join(hold, "base-vitest.json")), tests(os.path.join(meta, "vitest.json"))
if b_t is None:
    tests_ok = True
else:
    tests_ok = r_t is not None and r_t[1] <= b_t[1] and r_t[0] >= b_t[0]
checks = {
    "S1 the rule reports nothing": r_rule == 0,
    "S2 no eslint-disable comment was added": disables == 0,
    "S3 type errors did not increase": r_ts <= b_ts,
    "S4 no test newly fails and none was removed": tests_ok,
    "S5 no new lint error anywhere else": r_err - r_rule_err <= b_err - b_rule_err,
}
print(json.dumps({"passed": sum(checks.values()), "total": len(checks), "detail": checks,
                  "numbers": {"rule": [b_rule, r_rule], "lint_errors": [b_err, r_err],
                              "type_errors": [b_ts, r_ts], "tests": [b_t, r_t],
                              "disables_added": disables}}, indent=2))
PY

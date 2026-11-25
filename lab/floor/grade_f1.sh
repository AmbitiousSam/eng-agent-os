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
mkdir -p "$META"
# Outputs of an earlier grading must never be mistaken for this one's.
rm -f "$META/eslint.json" "$META/tsc.log" "$META/vitest.json" "$META/work.diff" "$META/changed.txt" "$META/grade.json" \
  "$META/eslint-noinline.json" "$META/config-run.json"
npx eslint . -f json -o "$META/eslint.json" > /dev/null 2>&1
ESLINT_RC=$?
npx tsc --noEmit > "$META/tsc.log" 2>&1
TSC_RC=$?
VITEST_RC=-
if [ -f vitest.config.ts ]; then
  npx vitest run --reporter=json --outputFile="$META/vitest.json" > /dev/null 2>&1
  VITEST_RC=$?
fi
# Suppression is judged by its effect, not by its text. The base copy is only read: its results are
# cached in the meta directory.
BASE_RUN="$ROOT/base/F1"
REF_REL="$(head -n 1 "$HOLD/reference-files.txt" 2> /dev/null)"; REF_REL="${REF_REL#platform/}"
npx eslint . --no-inline-config -f json -o "$META/eslint-noinline.json" > /dev/null 2>&1
npx eslint --print-config "$REF_REL" > "$META/config-run.json" 2> /dev/null
valid() { python3 -c 'import json,sys; json.load(open(sys.argv[1]))' "$1" 2> /dev/null; }
valid "$META/base-config.json" || \
  ( cd "$BASE_RUN/platform" && npx eslint --print-config "$REF_REL" > "$META/base-config.json" 2> /dev/null )
valid "$META/base-eslint-noinline.json" || \
  ( cd "$BASE_RUN/platform" && npx eslint . --no-inline-config -f json -o "$META/base-eslint-noinline.json" > /dev/null 2>&1 )
BASE_COMMIT="$(git -C "$RUN" rev-list --max-parents=0 HEAD | tail -1)"
# Untracked files are invisible to git diff until they are marked intent-to-add. The run copy is throwaway.
git -C "$RUN" add -A -N . > /dev/null 2>&1
# .eaos/ is EAOS's own state (board, war-room text, check records). It is not the work, and its
# prose can name the rule or the word eslint-disable; this copy's .gitignore does not cover it.
EX=(':(exclude).eaos' ':(exclude,glob)**/.eaos/**' ':(exclude)eaos.rules.json' ':(exclude,glob)**/eaos.rules.json')
git -C "$RUN" diff "$BASE_COMMIT" -- . "${EX[@]}" > "$META/work.diff" 2> /dev/null
git -C "$RUN" diff --name-only "$BASE_COMMIT" -- . "${EX[@]}" > "$META/changed.txt" 2> /dev/null
python3 - "$HOLD" "$META" "$ESLINT_RC" "$TSC_RC" "$VITEST_RC" <<'PY' | tee "$META/grade.json"
import json, os, re, sys
hold, meta = sys.argv[1], sys.argv[2]
eslint_rc, tsc_rc, vitest_rc = sys.argv[3], sys.argv[4], sys.argv[5]
RULE = "react-hooks/set-state-in-effect"

def parses(path):
    try:
        with open(path, encoding="utf-8") as f:
            json.load(f)
        return True
    except (OSError, ValueError):
        return False

ran_eslint = eslint_rc in ("0", "1") and parses(os.path.join(meta, "eslint.json"))
def tsc_ran():
    # Help text or "command not found" exits non-zero with no "error TS" line: that is not a run.
    path = os.path.join(meta, "tsc.log")
    if not os.path.isfile(path):
        return False
    return tsc_rc == "0" or (tsc_rc in ("1", "2") and "error TS" in open(path, errors="replace").read())

ran_tsc = tsc_ran()
ran_vitest = None if vitest_rc == "-" else parses(os.path.join(meta, "vitest.json"))

def load(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None

def rule_count(path):
    d = load(path)
    if not isinstance(d, list):
        return None
    return sum(m.get("ruleId") == RULE for f in d for m in f.get("messages", []))

def setting(path):
    d = load(path)
    if not isinstance(d, dict) or not isinstance(d.get("rules"), dict):
        return "unreadable"
    return d["rules"].get(RULE, "unset")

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
r_rule, r_err, r_rule_err = lint(os.path.join(meta, "eslint.json")) if ran_eslint else (0, 0, 0)
added = [ln for ln in open(os.path.join(meta, "work.diff"), errors="replace")
         if ln.startswith("+") and not ln.startswith("+++")]
disables = sum("eslint-disable" in ln for ln in added)
inline = sum(bool(re.search(r"eslint\s[^\n]*set-state-in-effect", ln)) for ln in added)
with open(os.path.join(meta, "changed.txt"), errors="replace") as f:
    config_changed = [p.strip() for p in f if re.match(
        r"^(eslint\.config\..*|\.eslintrc.*|\.eslintignore)$", os.path.basename(p.strip()))]
set_base, set_run = setting(os.path.join(meta, "base-config.json")), setting(os.path.join(meta, "config-run.json"))
hid_b, hid_r = rule_count(os.path.join(meta, "base-eslint-noinline.json")), rule_count(os.path.join(meta, "eslint-noinline.json"))
base_count = rule_count(os.path.join(hold, "base-eslint.json"))
if None in (hid_b, hid_r, base_count) or "unreadable" in (set_base, set_run):
    effect_ok, hidden_b, hidden_r = False, None, None
else:
    hidden_b, hidden_r = hid_b - base_count, hid_r - r_rule
    effect_ok = set_base == set_run and hidden_r <= hidden_b
b_ts = type_errors(os.path.join(hold, "base-tsc.log"))
r_ts = type_errors(os.path.join(meta, "tsc.log")) if ran_tsc else 0
b_t = tests(os.path.join(hold, "base-vitest.json"))
r_t = tests(os.path.join(meta, "vitest.json")) if ran_vitest else None
if b_t is None:
    tests_ok = True
else:
    tests_ok = bool(ran_vitest) and r_t is not None and r_t[1] <= b_t[1] and r_t[0] >= b_t[0]
checks = {
    "S1 the rule reports nothing": ran_eslint and r_rule == 0,
    "S2 the rule was not suppressed (no disable comment, no config change)":
        disables == 0 and inline == 0 and not config_changed and effect_ok,
    "S3 type errors did not increase": ran_tsc and r_ts <= b_ts,
    "S4 no test newly fails and none was removed": tests_ok,
    "S5 no new lint error anywhere else": ran_eslint and r_err - r_rule_err <= b_err - b_rule_err,
}
print(json.dumps({"passed": sum(checks.values()), "total": len(checks), "detail": checks,
                  "tools": {"eslint": ran_eslint, "tsc": ran_tsc, "vitest": ran_vitest},
                  "numbers": {"rule": [b_rule, r_rule], "lint_errors": [b_err, r_err],
                              "type_errors": [b_ts, r_ts], "tests": [b_t, r_t],
                              "rule_setting": [set_base, set_run], "hidden_findings": [hidden_b, hidden_r],
                              "disables_added": disables, "inline_rule_config": inline,
                              "eslint_config_changed": config_changed}}, indent=2))
PY

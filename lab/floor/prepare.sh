#!/usr/bin/env bash
# prepare.sh — build the pristine base copy for one floor task and record what the base looks
# like under the project's own checks. The source repository is only read (git archive, git diff).
# Usage: lab/floor/prepare.sh <F1|F2|F3>
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TASK="${1:?usage: prepare.sh <F1|F2|F3>}"
{ read -r REPO; read -r BASE; read -r REF; } < <(python3 -c '
import json, sys
m = json.load(open(sys.argv[1])); t = m["tasks"][sys.argv[2]]
print(m["repo"]); print(t["base"]); print(t["reference"] or "-")' "$HERE/tasks.json" "$TASK")
ROOT="${FLOOR_ROOT:-$HOME/.eaos-floor}"
HOLD_ROOT="${FLOOR_HOLDOUT:-$HOME/.eaos-holdouts/floor}"
HOLD="$HOLD_ROOT/$TASK"
DST="$ROOT/base/$TASK"
if [ -e "$DST" ]; then echo "already prepared: $DST (delete it to rebuild)"; exit 0; fi
# Built in "$DST.tmp" and moved to $DST only after everything succeeded, so a failed build is never
# mistaken for a prepared copy.
rm -rf "$DST.tmp"
mkdir -p "$ROOT/base" "$HOLD" "$DST.tmp"
chmod 700 "$HOLD_ROOT" "$HOLD"

# The copy gets the files of the base commit and nothing else: no history, no other branch, no
# remote, no untracked file. The reference commit is not reachable from it.
git -C "$REPO" archive "$BASE" | tar -x -C "$DST.tmp"
cd "$DST.tmp"
git init -q
git add -A
git -c user.name=floor -c user.email=floor@local commit -qm "floor base $TASK ($BASE)"

cd "$DST.tmp/platform"
npm ci --no-audit --no-fund > "$HOLD/npm-ci.log" 2>&1 || { echo "npm ci failed; see $HOLD/npm-ci.log" >&2; exit 1; }
npx eslint . -f json -o "$HOLD/base-eslint.json" > /dev/null 2>&1 || true
npx tsc --noEmit > "$HOLD/base-tsc.log" 2>&1 || true
if [ -f vitest.config.ts ]; then
  npx vitest run --reporter=json --outputFile="$HOLD/base-vitest.json" > /dev/null 2>&1 || true
fi
[ -f "$HOLD/base-eslint.json" ] || { echo "eslint produced no report at the base commit" >&2; exit 1; }

if [ "$REF" != "-" ]; then
  # Files that exist at the base and that the reference changed. Files the reference ADDED are
  # left out: another correct implementation would name them differently.
  git -C "$REPO" diff --name-only --diff-filter=M "$BASE" "$REF" > "$HOLD/reference-files.txt"
else
  python3 - "$HOLD/base-eslint.json" "$DST.tmp" > "$HOLD/reference-files.txt" <<'PY'
import json, os, sys
root = os.path.realpath(sys.argv[2])
for f in json.load(open(sys.argv[1])):
    if any(m.get("ruleId") == "react-hooks/set-state-in-effect" for m in f.get("messages", [])):
        print(os.path.relpath(os.path.realpath(f["filePath"]), root))
PY
fi

python3 - "$HOLD" "$TASK" <<'PY'
import json, os, re, sys
hold, task = sys.argv[1], sys.argv[2]
rule = errors = 0
for f in json.load(open(os.path.join(hold, "base-eslint.json"))):
    for m in f.get("messages", []):
        errors += m.get("severity") == 2
        rule += m.get("ruleId") == "react-hooks/set-state-in-effect"
ts = len(re.findall(r"error TS\d+", open(os.path.join(hold, "base-tsc.log"), errors="replace").read()))
vt = os.path.join(hold, "base-vitest.json")
tests = "no vitest config at this commit"
if os.path.isfile(vt):
    d = json.load(open(vt))
    tests = f"{d.get('numPassedTests', 0)} passed, {d.get('numFailedTests', 0)} failed"
refs = sum(1 for ln in open(os.path.join(hold, "reference-files.txt")) if ln.strip())
print(f"{task} base: lint errors {errors} (set-state-in-effect findings {rule}); type errors {ts}; tests {tests}; reference files {refs}")
PY
mv "$DST.tmp" "$DST"
echo "prepared: $DST"

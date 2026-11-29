#!/usr/bin/env bash
# value.sh — collect what value.py reads for one floor run, then run it.
# Usage: lab/floor/value.sh <F1|F2|F3> <arm> [--fresh]
#   Runs eslint, tsc and vitest in the run's copy and saves their reports and the run's diff in
#   the meta directory. A report that is already there is kept (grade_f1.sh writes the same
#   files) unless --fresh is given. eslint, tsc and vitest together peak near 2 GB: run one arm
#   at a time.
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TASK="${1:?usage: value.sh <F1|F2|F3> <arm> [--fresh]}"
ARM="${2:?usage: value.sh <F1|F2|F3> <arm> [--fresh]}"
FRESH="${3:-}"
ROOT="${FLOOR_ROOT:-$HOME/.eaos-floor}"
RUN="$ROOT/runs/$TASK-$ARM"
META="$ROOT/meta/$TASK-$ARM"
cd "$RUN/platform" || { echo "no run at $RUN" >&2; exit 1; }
mkdir -p "$META"
[ "$FRESH" = "--fresh" ] && rm -f "$META/eslint.json" "$META/tsc.log" "$META/vitest.json" "$META/work.diff" "$META/changed.txt"
[ -s "$META/eslint.json" ] || npx eslint . -f json -o "$META/eslint.json" > /dev/null 2>&1
# an empty tsc.log is a clean run, so only its absence means "not run yet"
[ -e "$META/tsc.log" ] || npx tsc --noEmit > "$META/tsc.log" 2>&1
if [ -f vitest.config.ts ] && [ ! -s "$META/vitest.json" ]; then
  npx vitest run --reporter=json --outputFile="$META/vitest.json" > /dev/null 2>&1
fi
if [ ! -e "$META/work.diff" ]; then
  BASE_COMMIT="$(git -C "$RUN" rev-list --max-parents=0 HEAD | tail -1)"
  # Untracked files are invisible to git diff until they are marked intent-to-add. The run copy is throwaway.
  git -C "$RUN" add -A -N . > /dev/null 2>&1
  # EAOS's own state and rules file are not the work.
  EX=(':(exclude).eaos' ':(exclude,glob)**/.eaos/**' ':(exclude)eaos.rules.json' ':(exclude,glob)**/eaos.rules.json')
  git -C "$RUN" diff "$BASE_COMMIT" -- . "${EX[@]}" > "$META/work.diff" 2> /dev/null
  git -C "$RUN" diff --name-only "$BASE_COMMIT" -- . "${EX[@]}" > "$META/changed.txt" 2> /dev/null
fi
[ -s "$META/measure.json" ] || python3 "$HERE/measure.py" "$TASK" "$ARM" > /dev/null
python3 "$HERE/value.py" "$TASK" "$ARM"

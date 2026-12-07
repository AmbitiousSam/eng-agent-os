#!/usr/bin/env bash
# queue-run.sh — one floor run through the queue: the task's prompt is queued with
# `eaos queue add` and worked by `eaos run` (lean headless sessions, ship at close).
# Usage: lab/floor/queue-run.sh <F1|F2|P1> <arm, e.g. eaosrun-lean> [answer text]
#   With a third argument the waiting ask gets that answer (`eaos queue answer`), then the run
#   goes on: every answer is one touch, as with run.sh.
# After each call the turn files of the runner's sessions are copied into $META as
# turn-1.json, turn-2.json, ... so measure.py reads this run like any other.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TASK="${1:?usage: queue-run.sh <task> <arm> [answer]}"
ARM="${2:?usage: queue-run.sh <task> <arm> [answer]}"
ANSWER="${3:-}"
MODEL="${FLOOR_MODEL:-sonnet}"
ROOT="${FLOOR_ROOT:-$HOME/.eaos-floor}"
RUN="$ROOT/runs/$TASK-$ARM"
META="$ROOT/meta/$TASK-$ARM"
E="${EAOS_BIN:-$HOME/.claude/eaos/bin/eaos}"

if [ -z "$ANSWER" ]; then
  [ -d "$ROOT/base/$TASK" ] || { echo "run lab/floor/prepare.sh $TASK first" >&2; exit 1; }
  [ -e "$RUN" ] && { echo "run exists: $RUN (delete it and $META to redo)" >&2; exit 1; }
  mkdir -p "$ROOT/runs" "$META"
  cp -cR "$ROOT/base/$TASK" "$RUN" 2> /dev/null || { rm -rf "$RUN"; cp -R "$ROOT/base/$TASK" "$RUN"; }
  ( cd "$RUN" && "$E" queue add "$(cat "$HERE/prompts/$TASK.md")" )
else
  [ -d "$RUN" ] || { echo "no run to answer: $RUN" >&2; exit 1; }
  Q="$(cd "$RUN" && ls .eaos/queue | grep -E '^Q-[0-9]+\.json$' | tail -1)"
  ( cd "$RUN" && "$E" queue answer "${Q%.json}" "$ANSWER" )
fi
set +e
( cd "$RUN" && "$E" run --unattended --model "$MODEL" --permission-mode bypassPermissions < /dev/null )
RC=$?
set -e
n=0
for f in $(cd "$RUN/.eaos/queue" && ls -d Q-*/ | sort); do
  for t in $(ls "$RUN/.eaos/queue/$f" | grep -E '^turn-[0-9]+\.json$' | sort -t- -k2 -n); do
    n=$((n + 1))
    cp "$RUN/.eaos/queue/$f$t" "$META/turn-$n.json"
  done
done
[ -f "$META/turn-1.json" ] && python3 -c 'import json,sys; print(json.load(open(sys.argv[1])).get("session_id") or "")' \
  "$META/turn-1.json" > "$META/session"      # measure.py reads the first session id here
echo "eaos run exit $RC; $n turn file(s) in $META"
exit $RC

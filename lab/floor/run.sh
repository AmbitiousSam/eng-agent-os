#!/usr/bin/env bash
# run.sh — one headless turn of one floor run. The first call starts the run; a call with a
# third argument sends that reply into the same run (every reply is one touch; see README.md).
# Usage: lab/floor/run.sh <F1|F2|F3> <bare|eaos> ["reply text"]
#   FLOOR_MODEL (default sonnet) is the model alias for every turn of every arm.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TASK="${1:?usage: run.sh <F1|F2|F3> <bare|eaos> [reply]}"
ARM="${2:?usage: run.sh <F1|F2|F3> <bare|eaos> [reply]}"
REPLY="${3:-}"
case "$ARM" in bare|eaos*) ;; *) echo "arm must be bare or start with eaos" >&2; exit 2 ;; esac
MODEL="${FLOOR_MODEL:-sonnet}"
ROOT="${FLOOR_ROOT:-$HOME/.eaos-floor}"
RUN="$ROOT/runs/$TASK-$ARM"
META="$ROOT/meta/$TASK-$ARM"

if [ -z "$REPLY" ]; then
  [ -d "$ROOT/base/$TASK" ] || { echo "run lab/floor/prepare.sh $TASK first" >&2; exit 1; }
  [ -e "$RUN" ] && { echo "run exists: $RUN (delete it and $META to redo)" >&2; exit 1; }
  mkdir -p "$ROOT/runs" "$META"
  cp -cR "$ROOT/base/$TASK" "$RUN" 2> /dev/null || { rm -rf "$RUN"; cp -R "$ROOT/base/$TASK" "$RUN"; }
  SID="$(python3 -c 'import uuid; print(uuid.uuid4())')"
  echo "$SID" > "$META/session"
  PROMPT="$(cat "$HERE/prompts/$TASK.md")"
  [ "$ARM" != "bare" ] && PROMPT="/agentic-os $PROMPT"
  OUT="$META/turn-1.json"
  ( cd "$RUN" && claude -p "$PROMPT" --session-id "$SID" --model "$MODEL" \
      --permission-mode bypassPermissions --output-format json < /dev/null > "$OUT" )
else
  [ -d "$RUN" ] || { echo "no run to reply to: $RUN" >&2; exit 1; }
  N=$(( $(ls "$META"/turn-*.json | wc -l) + 1 ))
  LAST="$META/turn-$((N-1)).json"
  SID="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1])).get("session_id") or "")' "$LAST")"
  [ -n "$SID" ] || SID="$(cat "$META/session")"
  OUT="$META/turn-$N.json"
  ( cd "$RUN" && claude -p "$REPLY" --resume "$SID" --model "$MODEL" \
      --permission-mode bypassPermissions --output-format json < /dev/null > "$OUT" )
fi
echo "=== $TASK $ARM: turn $(ls "$META"/turn-*.json | wc -l | tr -d ' ') ended; final message follows ==="
python3 -c 'import json,sys; print(json.load(open(sys.argv[1])).get("result", ""))' "$OUT"

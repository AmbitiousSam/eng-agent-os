#!/usr/bin/env bash
# run.sh — one headless turn of one floor run. The first call starts the run; a call with a
# third argument sends that reply into the same run (every reply is one touch; see README.md).
# Usage: lab/floor/run.sh <F1|F2|F3> <bare|eaos|delegate> ["reply text"]
#   An arm is named by its first word; anything may follow it (bare-lean, eaos13-lean).
#   An arm starting with "delegate" is the bare host plus one builder unit and one sentence
#   telling the lead to hand the whole task over. No EAOS. The unit is agents/<arm>.json when
#   that file exists, otherwise agents/delegate.json.
#   FLOOR_MODEL (default sonnet) is the model alias for every turn of every arm.
#   FLOOR_LEAN=1 starts the lead with five tools and no MCP servers (plugins, skills and hooks
#   stay on). Measured 2026-12-05: a lead response then starts at about 20k tokens, not 53k,
#   because 22 built-in host tools the lead never calls are not sent. The two flags go together:
#   limiting the tools with MCP servers on sends every MCP tool definition whole (136k).
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TASK="${1:?usage: run.sh <F1|F2|F3> <bare|eaos> [reply]}"
ARM="${2:?usage: run.sh <F1|F2|F3> <bare|eaos> [reply]}"
REPLY="${3:-}"
case "$ARM" in bare*|eaos*|delegate*) ;; *) echo "arm must start with bare, eaos or delegate" >&2; exit 2 ;; esac
EXTRA=()
AGENTS="$HERE/agents/$ARM.json"
case "$ARM" in delegate*) [ -f "$AGENTS" ] || AGENTS="$HERE/agents/delegate.json" ;; esac
# Any arm may carry its own unit definitions (agents/<arm>.json), for example an EAOS arm whose
# checker runs on another model than the lead.
[ -f "$AGENTS" ] && EXTRA=(--agents "$AGENTS")
if [ "${FLOOR_LEAN:-0}" = "1" ]; then
  EXTRA+=(--tools "Task,Bash,Read,Edit,Write" --strict-mcp-config --mcp-config '{"mcpServers":{}}')
fi
HANDOVER="Hand this whole task to the builder agent in one Agent call, with the task text word for word. Run it in the foreground and wait for it; do not run it in the background. Do not read, search or edit files yourself. When it returns, report to me what was done.

Task: "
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
  case "$ARM" in
    bare*) ;;
    delegate*) PROMPT="$HANDOVER$PROMPT" ;;
    *) PROMPT="/agentic-os $PROMPT" ;;
  esac
  OUT="$META/turn-1.json"
  ( cd "$RUN" && claude -p "$PROMPT" --session-id "$SID" --model "$MODEL" \
      --permission-mode bypassPermissions --output-format json ${EXTRA[@]+"${EXTRA[@]}"} < /dev/null > "$OUT" )
else
  [ -d "$RUN" ] || { echo "no run to reply to: $RUN" >&2; exit 1; }
  N=$(( $(ls "$META"/turn-*.json | wc -l) + 1 ))
  LAST="$META/turn-$((N-1)).json"
  SID="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1])).get("session_id") or "")' "$LAST")"
  [ -n "$SID" ] || SID="$(cat "$META/session")"
  OUT="$META/turn-$N.json"
  ( cd "$RUN" && claude -p "$REPLY" --resume "$SID" --model "$MODEL" \
      --permission-mode bypassPermissions --output-format json ${EXTRA[@]+"${EXTRA[@]}"} < /dev/null > "$OUT" )
fi
echo "=== $TASK $ARM: turn $(ls "$META"/turn-*.json | wc -l | tr -d ' ') ended; final message follows ==="
python3 -c 'import json,sys; print(json.load(open(sys.argv[1])).get("result", ""))' "$OUT"

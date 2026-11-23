#!/usr/bin/env bash
# host_probe.sh — confirm, on THIS install, the Claude Code facts the token-economy spec rests on.
# Runs two short headless sessions in a throwaway EAOS project. Prints where to find them.
# Usage: lab/scripts/host_probe.sh [model-alias]        (default: sonnet)
set -euo pipefail
MODEL="${1:-sonnet}"
EAOS="$HOME/.claude/eaos/bin/eaos"
[ -f "$EAOS" ] || { echo "EAOS is not installed at $EAOS" >&2; exit 1; }
DIR="$(mktemp -d "${TMPDIR:-/tmp}/eaos-probe.XXXXXX")"
cd "$DIR"
git init -q
echo probe > README.md
git add -A
git -c user.name=probe -c user.email=probe@local commit -qm init
SID1="$(python3 -c 'import uuid; print(uuid.uuid4())')"
SID2="$(python3 -c 'import uuid; print(uuid.uuid4())')"

PROMPT1='This is a capability probe. Do exactly these steps and nothing else.
1. Run in Bash: python3 ~/.claude/eaos/bin/eaos init && python3 ~/.claude/eaos/bin/eaos task new "host probe"
2. Use the Agent tool to start ONE general-purpose subagent with model "haiku", in the foreground, and wait for it. Its whole prompt, verbatim: "Use the Agent tool to start ONE general-purpose subagent with model haiku, in the foreground, whose whole prompt is: Reply with the single word PONG. Wait for it, then reply with exactly what it said. If you have no Agent tool, reply NO-AGENT-TOOL."
3. Use SendMessage to ask that same subagent: "Which single word did you report to me before?" and wait for the answer. If you have no SendMessage tool, skip this step.
4. Reply with exactly three lines:
OUTER=<what the subagent first returned>
FOLLOWUP=<its answer to step 3, or NO-SENDMESSAGE>
DONE'

claude -p "$PROMPT1" --session-id "$SID1" --model "$MODEL" \
  --permission-mode bypassPermissions --output-format json < /dev/null > "$DIR/turn1.json" || true
claude -p "Reply with only the last line of your previous answer, nothing else." --resume "$SID1" --model "$MODEL" \
  --permission-mode bypassPermissions --output-format json < /dev/null > "$DIR/turn2.json" || true
claude -p "/agentic-os Reply with the single word READY and do nothing else. Toy stakes." \
  --session-id "$SID2" --model "$MODEL" \
  --permission-mode bypassPermissions --output-format json < /dev/null > "$DIR/turn3.json" || true

echo "probe dir: $DIR"
echo "session 1: $SID1"
echo "session 2: $SID2"
echo "next:      python3 lab/scripts/host_probe_report.py $DIR $SID1 $SID2"

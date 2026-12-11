#!/usr/bin/env bash
# test_eaos_hooks.sh — bash tests for runtime/eaos-hook.sh (M-007 hooks-as-accelerators)
# and runtime/install-eaos-hooks.sh. Feeds crafted hook-JSON on stdin against a real
# `eaos init`/`task new` in a tempdir, exactly the way Claude Code invokes the hook.
# Exit 0 = all scenarios passed, 1 = at least one failed.
set -uo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
EAOS="$REPO_ROOT/eaos/runtime/eaos"
HOOK="$REPO_ROOT/eaos/runtime/eaos-hook.sh"
INSTALL="$REPO_ROOT/eaos/runtime/install-eaos-hooks.sh"

pass_count=0
fail_count=0

ok() { pass_count=$((pass_count + 1)); printf "  \033[0;32mok\033[0m  - %s\n" "$*"; }
bad() { fail_count=$((fail_count + 1)); printf "  \033[0;31mFAIL\033[0m - %s\n" "$*"; }

assert_eq() {  # assert_eq <label> <expected> <actual>
  if [ "$2" = "$3" ]; then ok "$1"; else bad "$1 (expected '$2', got '$3')"; fi
}

assert_contains() {  # assert_contains <label> <haystack> <needle>
  case "$2" in
    *"$3"*) ok "$1" ;;
    *) bad "$1 (expected to find '$3' in: $2)" ;;
  esac
}

assert_empty() {  # assert_empty <label> <value>
  if [ -z "$2" ]; then ok "$1"; else bad "$1 (expected empty, got: $2)"; fi
}

# A fresh tempdir with `eaos init` already run. Isolates CLAUDE_HOME to an empty dir so
# eaos-hook.sh always falls back to THIS checkout's runtime/eaos — never a real
# ~/.claude install that happens to exist on the dev machine. Sets globals PROJ and
# (exported) CLAUDE_HOME directly rather than via command substitution — `export`
# inside a `$(...)` subshell would never reach the parent shell.
new_project() {
  PROJ="$(mktemp -d)"
  CLAUDE_HOME="$PROJ/fake-claude-home"
  export CLAUDE_HOME
  mkdir -p "$CLAUDE_HOME"
  # reserve 0: these scenarios exercise the hard cap; the verifier reserve has its own CLI tests
  ( cd "$PROJ" && python3 "$EAOS" init --max-spawns "${1:-2}" --reserve-verifier 0 --reserve-loopbacks 0 >/dev/null )
}

new_task() {  # new_task <project-dir> [title]
  ( cd "$1" && python3 "$EAOS" task new "${2:-Hook test task}" )
}

run_hook() {  # run_hook <mode> <json>   -> sets HOOK_RC HOOK_OUT HOOK_ERR
  local mode="$1" json="$2"
  local out err rc
  out="$(printf '%s' "$json" | CLAUDE_HOME="$CLAUDE_HOME" bash "$HOOK" "$mode" 2>/tmp/eaos_hook_test_stderr.$$)"
  rc=$?
  err="$(cat /tmp/eaos_hook_test_stderr.$$)"
  rm -f "/tmp/eaos_hook_test_stderr.$$"
  HOOK_RC="$rc"; HOOK_OUT="$out"; HOOK_ERR="$err"
}

spawns_of() {  # spawns_of <project-dir> <task-id>
  ( cd "$1" && python3 "$EAOS" status "$2" ) | sed -n 's/^Spawns: \([0-9]*\)\/.*/\1/p'
}

pretool_json() {  # pretool_json <cwd> <tool_name> <subagent_type> <tool_use_id>
  printf '{"tool_name":"%s","tool_input":{"subagent_type":"%s"},"cwd":"%s","tool_use_id":"%s"}' \
    "$2" "$3" "$1" "$4"
}

echo "=== (a) pretool with Task input -> spawn recorded, exit 0 ==="
new_project 5
TID="$(new_task "$PROJ")"
run_hook pretool "$(pretool_json "$PROJ" Task developer "tu-a")"
assert_eq "(a) exit code 0" "0" "$HOOK_RC"
assert_eq "(a) spawn recorded" "1" "$(spawns_of "$PROJ" "$TID")"
rm -rf "$PROJ"

echo "=== (b) same tool_use_id twice -> one spawn (idempotency) ==="
new_project 5
TID="$(new_task "$PROJ")"
run_hook pretool "$(pretool_json "$PROJ" Task developer "tu-b")"
assert_eq "(b) first call exit 0" "0" "$HOOK_RC"
run_hook pretool "$(pretool_json "$PROJ" Task developer "tu-b")"
assert_eq "(b) replay exit 0" "0" "$HOOK_RC"
assert_eq "(b) still one spawn" "1" "$(spawns_of "$PROJ" "$TID")"
rm -rf "$PROJ"

echo "=== (c) cap exceeded -> exit 2, stderr has BUDGET EXCEEDED ==="
new_project 1
TID="$(new_task "$PROJ")"
run_hook pretool "$(pretool_json "$PROJ" Task developer "tu-c1")"
assert_eq "(c) first spawn under cap exits 0" "0" "$HOOK_RC"
run_hook pretool "$(pretool_json "$PROJ" Task qa "tu-c2")"
assert_eq "(c) over-cap spawn exits 2" "2" "$HOOK_RC"
assert_contains "(c) stderr mentions BUDGET EXCEEDED" "$HOOK_ERR" "BUDGET EXCEEDED"
assert_eq "(c) rejected spawn not recorded" "1" "$(spawns_of "$PROJ" "$TID")"
rm -rf "$PROJ"

echo "=== (d) no CURRENT -> exit 0, silent ==="
new_project 5
# no task new -> .eaos/CURRENT never created
run_hook pretool "$(pretool_json "$PROJ" Task developer "tu-d")"
assert_eq "(d) exit code 0" "0" "$HOOK_RC"
assert_empty "(d) stdout silent" "$HOOK_OUT"
assert_empty "(d) stderr silent" "$HOOK_ERR"
rm -rf "$PROJ"

echo "=== (e) non-Task tool -> exit 0, no spawn ==="
new_project 5
TID="$(new_task "$PROJ")"
run_hook pretool "$(printf '{"tool_name":"Bash","tool_input":{"command":"ls"},"cwd":"%s","tool_use_id":"tu-e"}' "$PROJ")"
assert_eq "(e) exit code 0" "0" "$HOOK_RC"
assert_empty "(e) stdout silent" "$HOOK_OUT"
assert_empty "(e) stderr silent" "$HOOK_ERR"
assert_eq "(e) no spawn recorded" "0" "$(spawns_of "$PROJ" "$TID")"
rm -rf "$PROJ"

echo "=== (f) stop with drift (edited state) -> exit 2, audit text ==="
new_project 5
TID="$(new_task "$PROJ")"
run_hook pretool "$(pretool_json "$PROJ" Task developer "tu-f")"
assert_eq "(f) setup spawn exits 0" "0" "$HOOK_RC"
# Introduce drift the way the spec asks: hand-edit state.json so recorded spawns no
# longer match the warroom log eaos itself wrote — a real bookkeeping bypass, not a
# contrived audit-internal fixture.
python3 - "$PROJ/.eaos/$TID/state.json" <<'PYEOF'
import json, sys
p = sys.argv[1]
with open(p) as f:
    s = json.load(f)
s["spawns"]["count"] = 9
with open(p, "w") as f:
    json.dump(s, f)
PYEOF
run_hook stop "$(printf '{"cwd":"%s"}' "$PROJ")"
assert_eq "(f) stop exit code 2" "2" "$HOOK_RC"
assert_contains "(f) stderr names the task" "$HOOK_ERR" "$TID"
assert_contains "(f) stderr says reconcile" "$HOOK_ERR" "reconcile before finishing"
assert_contains "(f) stderr includes audit detail" "$HOOK_ERR" "spawns_vs_warroom"
DRIFT_PROJ="$PROJ"; DRIFT_TID="$TID"   # reused by (g), cleaned up after

echo "=== (g) stop with stop_hook_active=true -> exit 0 (loop guard wins over drift) ==="
run_hook stop "$(printf '{"cwd":"%s","stop_hook_active":true}' "$DRIFT_PROJ")"
assert_eq "(g) exit code 0 despite drift" "0" "$HOOK_RC"
assert_empty "(g) stdout silent" "$HOOK_OUT"
assert_empty "(g) stderr silent" "$HOOK_ERR"
rm -rf "$DRIFT_PROJ"

echo "=== (h) install-eaos-hooks.sh merge is idempotent; --uninstall removes only ours ==="
HDIR="$(mktemp -d)"
export CLAUDE_HOME="$HDIR"
mkdir -p "$CLAUDE_HOME/eaos/bin"
cp "$HOOK" "$CLAUDE_HOME/eaos/bin/eaos-hook.sh"
cat > "$CLAUDE_HOME/settings.json" <<'EOF'
{
  "hooks": {
    "PreToolUse": [
      {
        "matcher": "Bash",
        "hooks": [{"type": "command", "command": "/usr/local/bin/pre-existing-hook.sh"}]
      }
    ]
  },
  "unrelatedTopLevelKey": true
}
EOF
bash "$INSTALL" >/tmp/eaos_install_test.$$ 2>&1
install_rc1=$?
assert_eq "(h) first install exits 0" "0" "$install_rc1"
n_pretool="$(python3 -c "
import json
d = json.load(open('$CLAUDE_HOME/settings.json'))
print(sum(1 for e in d['hooks']['PreToolUse'] for h in e.get('hooks', [])
          if 'eaos-hook.sh' in h.get('command', '')))
")"
assert_eq "(h) two PreToolUse eaos-hook.sh entries after install (spawn budget + guard)" "2" "$n_pretool"
n_stop="$(python3 -c "
import json
d = json.load(open('$CLAUDE_HOME/settings.json'))
print(sum(1 for e in d['hooks'].get('Stop', []) for h in e.get('hooks', [])
          if 'eaos-hook.sh' in h.get('command', '')))
")"
assert_eq "(h) one Stop eaos-hook.sh entry after install" "1" "$n_stop"
pre_existing_intact="$(python3 -c "
import json
d = json.load(open('$CLAUDE_HOME/settings.json'))
cmds = [h.get('command') for e in d['hooks']['PreToolUse'] for h in e.get('hooks', [])]
print('yes' if '/usr/local/bin/pre-existing-hook.sh' in cmds else 'no')
")"
assert_eq "(h) pre-existing unrelated hook untouched" "yes" "$pre_existing_intact"
assert_eq "(h) unrelated top-level key untouched" "true" "$(python3 -c "
import json; print(str(json.load(open('$CLAUDE_HOME/settings.json'))['unrelatedTopLevelKey']).lower())
")"

# Re-run: must NOT duplicate.
bash "$INSTALL" >/tmp/eaos_install_test2.$$ 2>&1
n_pretool_again="$(python3 -c "
import json
d = json.load(open('$CLAUDE_HOME/settings.json'))
print(sum(1 for e in d['hooks']['PreToolUse'] for h in e.get('hooks', [])
          if 'eaos-hook.sh' in h.get('command', '')))
")"
assert_eq "(h) re-install does not duplicate PreToolUse entries" "2" "$n_pretool_again"

# --uninstall: removes only ours.
bash "$INSTALL" --uninstall >/tmp/eaos_uninstall_test.$$ 2>&1
uninstall_rc=$?
assert_eq "(h) uninstall exits 0" "0" "$uninstall_rc"
still_has_ours="$(python3 -c "
import json
d = json.load(open('$CLAUDE_HOME/settings.json'))
hooks = d.get('hooks', {})
cmds = [h.get('command') for e in hooks.get('PreToolUse', []) for h in e.get('hooks', [])]
cmds += [h.get('command') for e in hooks.get('Stop', []) for h in e.get('hooks', [])]
print('yes' if any('eaos-hook.sh' in (c or '') for c in cmds) else 'no')
")"
assert_eq "(h) our entries gone after uninstall" "no" "$still_has_ours"
pre_existing_after_uninstall="$(python3 -c "
import json
d = json.load(open('$CLAUDE_HOME/settings.json'))
cmds = [h.get('command') for e in d['hooks']['PreToolUse'] for h in e.get('hooks', [])]
print('yes' if '/usr/local/bin/pre-existing-hook.sh' in cmds else 'no')
")"
assert_eq "(h) pre-existing unrelated hook survives uninstall" "yes" "$pre_existing_after_uninstall"

# Re-uninstall: idempotent no-op, still exits 0.
bash "$INSTALL" --uninstall >/tmp/eaos_uninstall_test2.$$ 2>&1
assert_eq "(h) repeat uninstall exits 0 (no-op)" "0" "$?"

# install + (no-op re-install) + uninstall + (no-op) = exactly TWO real changes, so
# exactly two backups — a one-second-resolution name would have collapsed them (medium-2).
n_backups="$(ls "$HDIR"/settings.json.bak-* 2>/dev/null | wc -l | tr -d ' ')"
assert_eq "(h) one backup per real change, none collide" "2" "$n_backups"

rm -f /tmp/eaos_install_test.$$ /tmp/eaos_install_test2.$$ /tmp/eaos_uninstall_test.$$ /tmp/eaos_uninstall_test2.$$
rm -rf "$HDIR"

echo "=== (i) hostile tool_input never reaches a shell (round 4 medium-5) ==="
new_project 5
TID="$(new_task "$PROJ")"
CANARY="$PROJ/canary-was-executed"
hostile="\$(touch $CANARY); \`touch $CANARY\`; x'; touch $CANARY; 'y"
hostile_json="$(python3 -c '
import json, sys
print(json.dumps({"tool_name": "Task", "tool_input": {"subagent_type": sys.argv[1]},
                  "cwd": sys.argv[2], "tool_use_id": "tu-i"}))
' "$hostile" "$PROJ")"
run_hook pretool "$hostile_json"
assert_eq "(i) exit code 0" "0" "$HOOK_RC"
if [ -e "$CANARY" ]; then bad "(i) canary file was created — injection executed"; \
else ok "(i) canary not created — hostile text never executed"; fi
assert_eq "(i) spawn still recorded" "1" "$(spawns_of "$PROJ" "$TID")"
stored="$(grep -c 'touch' "$PROJ/.eaos/$TID/warroom.md")"
if [ "$stored" -ge 1 ]; then ok "(i) hostile text stored literally in warroom"; \
else bad "(i) hostile agent name missing from warroom"; fi
rm -rf "$PROJ"

echo "=== (j) lock contention is infrastructure -> both modes fail OPEN (round 4 HIGH-2) ==="
new_project 5
TID="$(new_task "$PROJ")"
echo 999999 > "$PROJ/.eaos/.lock"          # fresh lock held by "another process"
run_hook pretool "$(pretool_json "$PROJ" Task developer "tu-j")"
assert_eq "(j) pretool exit 0 under held lock" "0" "$HOOK_RC"
assert_empty "(j) pretool stderr silent" "$HOOK_ERR"
run_hook stop "$(printf '{"cwd":"%s","session_id":"sj"}' "$PROJ")"
assert_eq "(j) stop exit 0 under held lock (incomplete audit is not drift)" "0" "$HOOK_RC"
assert_empty "(j) stop stderr silent" "$HOOK_ERR"
rm -f "$PROJ/.eaos/.lock"
assert_eq "(j) nothing recorded while locked" "0" "$(spawns_of "$PROJ" "$TID")"
rm -rf "$PROJ"

echo "=== (k) two sessions, one checkout -> each hook fire lands on ITS task (round 4 HIGH-4) ==="
new_project 5
T1="$(cd "$PROJ" && python3 "$EAOS" task new "alpha migration" --session s1)"
T2="$(cd "$PROJ" && python3 "$EAOS" task new "beta dashboard" --session s2 | tail -1)"
assert_eq "(k) global CURRENT points at the latest task" "$T2" "$(cat "$PROJ/.eaos/CURRENT")"
( cd "$PROJ" && python3 "$EAOS" phase "$T1" DESIGN >/dev/null && python3 "$EAOS" phase "$T2" DESIGN >/dev/null )
run_hook pretool "$(printf '{"tool_name":"Task","tool_input":{"subagent_type":"developer"},"cwd":"%s","tool_use_id":"tu-k1","session_id":"s1"}' "$PROJ")"
assert_eq "(k) session one hook exit 0" "0" "$HOOK_RC"
assert_eq "(k) session one spawn on T1" "1" "$(spawns_of "$PROJ" "$T1")"
assert_eq "(k) nothing on T2" "0" "$(spawns_of "$PROJ" "$T2")"
run_hook pretool "$(printf '{"tool_name":"Task","tool_input":{"subagent_type":"qa"},"cwd":"%s","tool_use_id":"tu-k2","session_id":"s2"}' "$PROJ")"
assert_eq "(k) session two spawn on T2" "1" "$(spawns_of "$PROJ" "$T2")"
# a THIRD session with no mapping and two active tasks: ambiguous -> fail open, no guess
run_hook pretool "$(printf '{"tool_name":"Task","tool_input":{"subagent_type":"dev"},"cwd":"%s","tool_use_id":"tu-k3","session_id":"s3"}' "$PROJ")"
assert_eq "(k) unmapped session exit 0" "0" "$HOOK_RC"
assert_eq "(k) unmapped session recorded nothing on T1" "1" "$(spawns_of "$PROJ" "$T1")"
assert_eq "(k) unmapped session recorded nothing on T2" "1" "$(spawns_of "$PROJ" "$T2")"
# stop for s1 audits T1 (drift injected on T1 only), stop for s2 stays clean
python3 - "$PROJ/.eaos/$T1/state.json" <<'PYEND'
import json, sys
p = sys.argv[1]
s = json.load(open(p)); s["spawns"]["count"] = 9
json.dump(s, open(p, "w"))
PYEND
run_hook stop "$(printf '{"cwd":"%s","session_id":"s2"}' "$PROJ")"
assert_eq "(k) stop for s2 clean (its task is fine)" "0" "$HOOK_RC"
run_hook stop "$(printf '{"cwd":"%s","session_id":"s1"}' "$PROJ")"
assert_eq "(k) stop for s1 blocks on T1 drift" "2" "$HOOK_RC"
assert_contains "(k) stop for s1 names T1" "$HOOK_ERR" "$T1"
rm -rf "$PROJ"

echo "=== (l) posttool binds the session the moment 'eaos task new' runs ==="
new_project 5
TL="$(new_task "$PROJ")"                    # created WITHOUT --session (as the model does)
post_json="$(python3 -c '
import json, sys
print(json.dumps({"tool_name": "Bash", "session_id": "sl", "cwd": sys.argv[1],
  "tool_use_id": "tu-l", "tool_input": {"command": "python3 ~/.claude/eaos/bin/eaos task new \"x\" --kind feature"},
  "tool_response": {"stdout": sys.argv[2] + "\n", "stderr": "", "exit_code": 0}}))
' "$PROJ" "$TL")"
run_hook posttool "$post_json"
assert_eq "(l) posttool exit 0" "0" "$HOOK_RC"
assert_eq "(l) session mapped to the new task" "$TL" "$(cat "$PROJ/.eaos/sessions/sl" 2>/dev/null)"
# the shape the orchestrator ACTUALLY writes (real run 2026-09-09): a shell variable
real_json="$(python3 -c '
import json, sys
cmd = "cd " + sys.argv[1] + " && E=~/.claude/eaos/bin/eaos\n$E init 2>&1 | tail -5\n$E task new \"Recreate lost deployment\" --kind feature --stakes production 2>&1 | tail -5"
print(json.dumps({"tool_name": "Bash", "session_id": "sv", "cwd": sys.argv[1], "tool_use_id": "tu-l0",
  "tool_input": {"command": cmd},
  "tool_response": {"stdout": "OK: eaos initialized\n" + sys.argv[2] + "\n", "stderr": "", "exit_code": 0}}))
' "$PROJ" "$TL")"
rm -f "$PROJ/.eaos/sessions/sl"   # free the task so a fresh bind is legal
run_hook posttool "$real_json"
assert_eq "(l) \$E task new (variable in command position) binds" "$TL" "$(cat "$PROJ/.eaos/sessions/sv" 2>/dev/null)"
rm -f "$PROJ/.eaos/sessions/sv"
run_hook posttool "$post_json"   # restore 'sl' ownership for the hijack checks below
# an unrelated Bash call binds nothing
run_hook posttool "$(printf '{"tool_name":"Bash","session_id":"sm","cwd":"%s","tool_use_id":"tu-l2","tool_input":{"command":"ls"},"tool_response":{"stdout":"T-999\\n"}}' "$PROJ")"
assert_eq "(l) non-task-new Bash exit 0" "0" "$HOOK_RC"
if [ -e "$PROJ/.eaos/sessions/sm" ]; then bad "(l) unrelated Bash call created a mapping"; \
else ok "(l) unrelated Bash call binds nothing"; fi
# round 5 item 2: misleading command text + a real task id in stdout must NOT bind
fake_json="$(python3 -c '
import json, sys
print(json.dumps({"tool_name": "Bash", "session_id": "sx", "cwd": sys.argv[1], "tool_use_id": "tu-l3",
  "tool_input": {"command": "echo \"eaos task new\"; echo " + sys.argv[2]},
  "tool_response": {"stdout": "eaos task new\n" + sys.argv[2] + "\n", "exit_code": 0}}))
' "$PROJ" "$TL")"
run_hook posttool "$fake_json"
if [ -e "$PROJ/.eaos/sessions/sx" ]; then bad "(l) echo'd 'eaos task new' bound a session"; \
else ok "(l) 'eaos task new' inside an echo string binds nothing"; fi
comment_json="$(python3 -c '
import json, sys
print(json.dumps({"tool_name": "Bash", "session_id": "sy", "cwd": sys.argv[1], "tool_use_id": "tu-l4",
  "tool_input": {"command": "# eaos task new was run earlier\ncat notes.txt"},
  "tool_response": {"stdout": sys.argv[2] + "\n", "exit_code": 0}}))
' "$PROJ" "$TL")"
run_hook posttool "$comment_json"
if [ -e "$PROJ/.eaos/sessions/sy" ]; then bad "(l) commented 'eaos task new' bound a session"; \
else ok "(l) 'eaos task new' in a comment binds nothing"; fi
# a genuine task-new command shape, but the task is already claimed by 'sl' -> refused
run_hook posttool "$(printf '{"tool_name":"Bash","session_id":"sz","cwd":"%s","tool_use_id":"tu-l5","tool_input":{"command":"cd /x && python3 ~/.claude/eaos/bin/eaos task new \"y\""},"tool_response":{"stdout":"%s\\n","exit_code":0}}' "$PROJ" "$TL")"
if [ -e "$PROJ/.eaos/sessions/sz" ]; then bad "(l) second session hijacked a claimed task"; \
else ok "(l) claimed task cannot be re-bound by another session (--fresh)"; fi
# and the unmapped session sz, with T exactly one active task, still records nothing
run_hook pretool "$(printf '{"tool_name":"Task","tool_input":{"subagent_type":"dev"},"cwd":"%s","tool_use_id":"tu-l6","session_id":"sz"}' "$PROJ")"
assert_eq "(l) unmapped session exit 0" "0" "$HOOK_RC"
assert_eq "(l) unmapped session never adopts the sole active task (round 5 item 1)" "0" "$(spawns_of "$PROJ" "$TL")"
rm -rf "$PROJ"

echo "=== (m) installer: preserves 0600, refuses malformed hooks, quotes paths with spaces ==="
HDIR="$(mktemp -d)"
export CLAUDE_HOME="$HDIR"
mkdir -p "$CLAUDE_HOME/eaos/bin"; cp "$HOOK" "$CLAUDE_HOME/eaos/bin/eaos-hook.sh"
printf '{"env":{"SECRET":"1"}}\n' > "$CLAUDE_HOME/settings.json"; chmod 600 "$CLAUDE_HOME/settings.json"
bash "$INSTALL" >/dev/null 2>&1
assert_eq "(m) install exit 0" "0" "$?"
mode_of() { python3 -c 'import os,sys; print(format(os.stat(sys.argv[1]).st_mode & 0o777, "o"))' "$1"; }
assert_eq "(m) settings.json stays 0600" "600" "$(mode_of "$CLAUDE_HOME/settings.json")"
bk="$(ls "$HDIR"/settings.json.bak-* | head -1)"
assert_eq "(m) backup is 0600" "600" "$(mode_of "$bk")"
n_post="$(python3 -c "
import json
d = json.load(open('$CLAUDE_HOME/settings.json'))
print(sum(1 for e in d['hooks'].get('PostToolUse', []) for h in e.get('hooks', [])
          if 'eaos-hook.sh posttool' in h.get('command', '') and e.get('matcher') == 'Bash'))
")"
assert_eq "(m) PostToolUse Bash entry installed" "1" "$n_post"
# malformed: PreToolUse is an object, not a list -> refuse, leave untouched
printf '{"hooks":{"PreToolUse":{"keep":"me"}}}\n' > "$CLAUDE_HOME/settings.json"
bash "$INSTALL" >/dev/null 2>/tmp/eaos_m_err.$$
assert_eq "(m) malformed shape -> exit 1" "1" "$?"
assert_contains "(m) refusal names the field" "$(cat /tmp/eaos_m_err.$$)" "hooks.PreToolUse"
assert_eq "(m) file left untouched" '{"hooks":{"PreToolUse":{"keep":"me"}}}' "$(cat "$CLAUDE_HOME/settings.json")"
rm -f /tmp/eaos_m_err.$$
rm -rf "$HDIR"
# path with a space: the generated command must still exec
HDIR="$(mktemp -d)/home with space"
mkdir -p "$HDIR/eaos/bin"; export CLAUDE_HOME="$HDIR"
printf '#!/bin/sh\nexit 0\n' > "$HDIR/eaos/bin/eaos-hook.sh"; chmod +x "$HDIR/eaos/bin/eaos-hook.sh"
bash "$INSTALL" >/dev/null 2>&1
cmd="$(python3 -c "
import json
d = json.load(open('$HDIR/settings.json'))
print(d['hooks']['Stop'][0]['hooks'][0]['command'])
")"
sh -c "$cmd" </dev/null >/dev/null 2>&1
assert_eq "(m) quoted hook command execs from a path with spaces" "0" "$?"
rm -rf "$(dirname "$HDIR")"

echo "=== (n) stop records the lead's context size from transcript_path (v4 C-4, advisory) ==="
new_project 5
TID="$(cd "$PROJ" && python3 "$EAOS" task new "ctx test" --session sn)"
( cd "$PROJ" && python3 "$EAOS" phase "$TID" DESIGN >/dev/null )
FAKE_TRANSCRIPT="$PROJ/transcript.jsonl"
printf '%s\n' '{"type":"assistant","message":{"usage":{"input_tokens":10,"cache_read_input_tokens":100,"cache_creation_input_tokens":5}}}' \
               '{"type":"assistant","message":{"usage":{"input_tokens":20,"cache_read_input_tokens":170000,"cache_creation_input_tokens":80}}}' > "$FAKE_TRANSCRIPT"
run_hook stop "$(printf '{"cwd":"%s","session_id":"sn","transcript_path":"%s"}' "$PROJ" "$FAKE_TRANSCRIPT")"
assert_eq "(n) stop still exits 0 over the ceiling (advisory)" "0" "$HOOK_RC"
recorded="$(python3 -c "import json; print(json.load(open('$PROJ/.eaos/$TID/state.json')).get('context',{}).get('last'))")"
assert_eq "(n) last context recorded from the transcript" "170100" "$recorded"
packet="$(cd "$PROJ" && python3 "$EAOS" status --packet "$TID")"
assert_contains "(n) packet flags the ceiling" "$packet" "OVER CEILING"
rm -rf "$PROJ"

echo ""
echo "(o) resume path: a fresh context binds through 'status --packet <task>' (run 8)"
new_project; TID="$(new_task "$PROJ" "resume me")"
mkdir -p "$PROJ/.eaos/T-900"          # a legacy dir without state.json must stay silent
noise="$(cd "$PROJ" && python3 "$EAOS" session resolve --session nobody 2>&1 || true)"
if printf '%s' "$noise" | grep -q "no state.json"; then bad "(o) legacy dir produced noise"; else ok "(o) legacy task dir without state.json is skipped silently"; fi
pj() { python3 -c '
import json, sys
print(json.dumps({"tool_name": "Bash", "session_id": sys.argv[2], "cwd": sys.argv[1], "tool_use_id": "tu-o-" + sys.argv[2],
  "tool_input": {"command": sys.argv[3]}, "tool_response": {"stdout": "=== EAOS CONTINUATION PACKET ===\n", "stderr": ""}}))
' "$1" "$2" "$3"; }
run_hook posttool "$(pj "$PROJ" so1 "echo \"eaos status --packet $TID\"")"
if [ -e "$PROJ/.eaos/sessions/so1" ]; then bad "(o) echo'd status bound a session"; else ok "(o) 'status --packet' inside an echo string binds nothing"; fi
run_hook posttool "$(pj "$PROJ" so2 "~/.claude/eaos/bin/eaos status --packet $TID 2>&1 | head -200")"
assert_eq "(o) real run-8 command binds the fresh context" "$TID" "$(cat "$PROJ/.eaos/sessions/so2" 2>/dev/null)"
run_hook posttool "$(pj "$PROJ" so3 "E=~/.claude/eaos/bin/eaos; \$E status $TID --packet")"
if [ -e "$PROJ/.eaos/sessions/so3" ]; then bad "(o) a claimed task was taken by a second session"; else ok "(o) a task another session claims is not re-bound"; fi
run_hook pretool "$(pretool_json "$PROJ" Agent eaos-checker "tu-o-spawn" | python3 -c 'import json,sys; d=json.load(sys.stdin); d["session_id"]="so2"; print(json.dumps(d))')"
assert_eq "(o) checker spawn in the resumed session is counted" "1" "$(spawns_of "$PROJ" "$TID")"
run_hook posttool "$(pj "$PROJ" so4 "\$E status $TID")"
if [ -e "$PROJ/.eaos/sessions/so4" ]; then bad "(o) plain status bound a session"; else ok "(o) status without --packet binds nothing"; fi
rm -rf "$PROJ"

echo ""
echo "(p) worktree run: session cwd is the main checkout, the task lives elsewhere (run 12)"
new_project; MAIN="$PROJ"; MAIN_HOME="$CLAUDE_HOME"
WT="$(mktemp -d)"; ( cd "$WT" && python3 "$EAOS" init --max-spawns 5 --reserve-verifier 0 --reserve-loopbacks 0 >/dev/null )
WTID="$(new_task "$WT" "worktree task")"
wj() { python3 -c '
import json, sys
print(json.dumps({"tool_name": "Bash", "session_id": "swt", "cwd": sys.argv[1], "tool_use_id": "tu-p1",
  "tool_input": {"command": "cd " + sys.argv[2] + "; git checkout -b x 2>&1; E=~/.claude/eaos/bin/eaos\n$E init && $E task new \"worktree task\""},
  "tool_response": {"stdout": "OK: eaos initialized\n" + sys.argv[3] + "\n", "stderr": ""}}))
' "$1" "$2" "$3"; }
run_hook posttool "$(wj "$MAIN" "$WT" "$WTID")"
assert_eq "(p) session bound inside the worktree, not the main checkout" "$WTID" "$(cat "$WT/.eaos/sessions/swt" 2>/dev/null)"
assert_eq "(p) workspace pointer written" "$WT" "$(cat "$MAIN_HOME/eaos/session-ws/swt" 2>/dev/null)"
run_hook pretool "$(pretool_json "$MAIN" Agent eaos-checker "tu-p2" | python3 -c 'import json,sys; d=json.load(sys.stdin); d["session_id"]="swt"; print(json.dumps(d))')"
assert_eq "(p) checker spawn counted on the worktree task" "1" "$(spawns_of "$WT" "$WTID")"
( cd "$WT" && python3 "$EAOS" verify "$WTID" --criterion AC-1 --verdict verified --evidence "ran" >/dev/null && python3 "$EAOS" episode close "$WTID" >/dev/null )
MT="$(new_task "$MAIN" "main task")"
( cd "$MAIN" && python3 "$EAOS" session bind "$MT" --session swt >/dev/null )
run_hook pretool "$(pretool_json "$MAIN" Agent eaos-reader "tu-p3" | python3 -c 'import json,sys; d=json.load(sys.stdin); d["session_id"]="swt"; print(json.dumps(d))')"
assert_eq "(p) stale pointer ignored after the worktree task closed" "1" "$(spawns_of "$MAIN" "$MT")"
rm -rf "$MAIN" "$WT"

echo ""
echo "(q) guard: scenario store is unreachable by tools; the pen is one per workspace"
new_project; TA="$(new_task "$PROJ" "holder task")"; TB="$(new_task "$PROJ" "other task")"
export EAOS_SCENARIO_HOME="$PROJ/scn-store"; mkdir -p "$EAOS_SCENARIO_HOME/ws"
gj() { python3 -c '
import json, sys
tool, key, val, sid, cwd = sys.argv[1:6]
print(json.dumps({"tool_name": tool, "session_id": sid, "cwd": cwd, "tool_input": {key: val}}))' "$@"; }
run_hook guard "$(gj Read file_path "$EAOS_SCENARIO_HOME/ws/T-001.json" s1 "$PROJ")"
assert_eq "(q) Read inside the scenario store is blocked" "2" "$HOOK_RC"
run_hook guard "$(gj Bash command "cat $EAOS_SCENARIO_HOME/ws/T-001.json" s1 "$PROJ")"
assert_eq "(q) Bash naming the scenario store is blocked" "2" "$HOOK_RC"
run_hook guard "$(gj Bash command "~/.claude/eaos/bin/eaos scenario list $TA --for checker" s1 "$PROJ")"
assert_eq "(q) the runtime's own scenario verb is allowed" "0" "$HOOK_RC"
run_hook guard "$(gj Read file_path "$PROJ/README.md" s1 "$PROJ")"
assert_eq "(q) an ordinary read is allowed" "0" "$HOOK_RC"
run_hook guard "not json at all"
assert_eq "(q) malformed input fails open" "0" "$HOOK_RC"
( cd "$PROJ" && python3 "$EAOS" session bind "$TA" --session sA >/dev/null && python3 "$EAOS" session bind "$TB" --session sB >/dev/null
  U="$(python3 "$EAOS" unit start "$TA" --title u --kind build)"; python3 "$EAOS" writer claim "$TA" --unit "$U" >/dev/null )
echo x > "$PROJ/app.py"
run_hook guard "$(gj Edit file_path "$PROJ/app.py" sA "$PROJ")"
assert_eq "(q) the pen holder may edit" "0" "$HOOK_RC"
run_hook guard "$(gj Edit file_path "$PROJ/app.py" sB "$PROJ")"
assert_eq "(q) a session on another task is refused while the pen is held" "2" "$HOOK_RC"
assert_contains "(q) refusal names the holder" "$HOOK_ERR" "$TA"
run_hook guard "$(gj Edit file_path "$PROJ/app.py" sUnbound "$PROJ")"
assert_eq "(q) an unbound session is not gated" "0" "$HOOK_RC"
run_hook guard "$(gj Write file_path "$PROJ/.eaos/$TB/artifacts/note.md" sB "$PROJ")"
assert_eq "(q) writes under .eaos/ are never gated" "0" "$HOOK_RC"
unset EAOS_SCENARIO_HOME; rm -rf "$PROJ"

echo "=== (r) stop writes the token ledger from the lead's transcript and its unit transcripts ==="
new_project 5
TID="$(cd "$PROJ" && python3 "$EAOS" task new "ledger test" --session sr)"
( cd "$PROJ" && python3 "$EAOS" phase "$TID" DESIGN >/dev/null )
LT="$PROJ/sess.jsonl"
mkdir -p "$PROJ/sess/subagents"
printf '%s\n' '{"type":"assistant","message":{"id":"m1","model":"claude-sonnet-5","usage":{"input_tokens":10,"output_tokens":5,"cache_read_input_tokens":100,"cache_creation_input_tokens":5}}}' > "$LT"
printf '%s\n' '{"type":"assistant","isSidechain":true,"message":{"id":"u1","model":"claude-haiku-4-5","usage":{"input_tokens":1,"output_tokens":2,"cache_read_input_tokens":3,"cache_creation_input_tokens":4}}}' > "$PROJ/sess/subagents/agent-a1.jsonl"
printf '%s' '{"agentType":"eaos-builder","spawnDepth":1}' > "$PROJ/sess/subagents/agent-a1.meta.json"
ledger_field() {  # ledger_field <key>
  ( cd "$PROJ" && python3 "$EAOS" ledger show "$TID" --json ) | python3 -c "import json,sys; print(json.load(sys.stdin)['$1'])"
}
run_hook stop "$(printf '{"cwd":"%s","session_id":"sr","transcript_path":"%s"}' "$PROJ" "$LT")"
assert_eq "(r) stop exits 0" "0" "$HOOK_RC"
assert_eq "(r) lead and unit tokens are both recorded" "130" "$(ledger_field total)"
n1="$(wc -l < "$PROJ/.eaos/ledger.jsonl" | tr -d ' ')"
run_hook stop "$(printf '{"cwd":"%s","session_id":"sr","transcript_path":"%s"}' "$PROJ" "$LT")"
assert_eq "(r) an unchanged transcript adds no ledger lines" "$n1" "$(wc -l < "$PROJ/.eaos/ledger.jsonl" | tr -d ' ')"
run_hook stop "$(printf '{"cwd":"%s","session_id":"sr","transcript_path":"%s/gone.jsonl"}' "$PROJ" "$PROJ")"
assert_eq "(r) a missing transcript never blocks" "0" "$HOOK_RC"
assert_eq "(r) a missing transcript is recorded as unmeasured, not as zero" "True" "$(ledger_field unmeasured)"
assert_eq "(r) the earlier measurement is kept" "130" "$(ledger_field total)"
rm -rf "$PROJ"

# ---- ledger at task close (final review) ----
resp_line() {  # resp_line <id> <in> <out> <cache_read> <cache_create>
  printf '{"type":"assistant","message":{"id":"%s","model":"claude-sonnet-5","usage":{"input_tokens":%s,"output_tokens":%s,"cache_read_input_tokens":%s,"cache_creation_input_tokens":%s}}}\n' "$@"
}
cj() {  # cj <cwd> <session> <command> <exit_code> <transcript>   -> a posttool payload
  python3 -c '
import json, sys
cwd, sid, cmd, rc, tp = sys.argv[1:6]
print(json.dumps({"tool_name": "Bash", "session_id": sid, "cwd": cwd, "tool_use_id": "tu-c-" + sid,
  "transcript_path": tp, "tool_input": {"command": cmd},
  "tool_response": {"exit_code": int(rc), "stdout": "", "stderr": ""}}))
' "$@"
}
ledger_of() {  # ledger_of <task> <key>
  ( cd "$PROJ" && python3 "$EAOS" ledger show "$1" --json ) | python3 -c "import json,sys; print(json.load(sys.stdin)['$2'])"
}
close_task() {  # close_task <task>: verify the one criterion, then really close it
  ( cd "$PROJ" && python3 "$EAOS" verify "$1" --criterion AC-1 --verdict verified --evidence "ran" >/dev/null \
    && python3 "$EAOS" episode close "$1" >/dev/null )
}

echo "=== (s) the stop after a close attributes the tail to the closed task, once ==="
new_project 5
TID="$(cd "$PROJ" && python3 "$EAOS" task new "close me" --session ss)"
ST="$PROJ/s.jsonl"
resp_line m1 10 5 100 5 > "$ST"
sj() { printf '{"cwd":"%s","session_id":"%s","transcript_path":"%s"}' "$PROJ" "$1" "$2"; }
run_hook stop "$(sj ss "$ST")"
assert_eq "(s) a bound stop records the use so far" "120" "$(ledger_of "$TID" total)"
resp_line m2 20 7 200 0 >> "$ST"
close_task "$TID"
assert_eq "(s) the close removed the session binding" "" "$(cat "$PROJ/.eaos/sessions/ss" 2>/dev/null)"
run_hook stop "$(sj ss "$ST")"
assert_eq "(s) stop exits 0 with no bound task" "0" "$HOOK_RC"
assert_eq "(s) the tail after the close is attributed to the closed task" "347" "$(ledger_of "$TID" total)"
assert_eq "(s) and it is still exact" "False" "$(ledger_of "$TID" unmeasured)"
resp_line m3 5000 5 500 50 >> "$ST"
run_hook stop "$(sj ss "$ST")"
assert_eq "(s) later taskless chat is not billed to the closed task" "347" "$(ledger_of "$TID" total)"
rm -rf "$PROJ"

echo "=== (s2) a single turn whose close command no regex could read still records everything ==="
new_project 5
TID="$(cd "$PROJ" && python3 "$EAOS" task new "one turn" --session s2)"
ST="$PROJ/s2.jsonl"; resp_line m1 10 5 100 5 > "$ST"
close_task "$TID"
run_hook stop "$(sj s2 "$ST")"
assert_eq "(s2) the task shows the whole use" "120" "$(ledger_of "$TID" total)"
rm -rf "$PROJ"

echo "=== (t) command text cannot steer the ledger to another session's task ==="
new_project 5
TA="$(cd "$PROJ" && python3 "$EAOS" task new "task A" --session sA)"
TB="$(cd "$PROJ" && python3 "$EAOS" task new "task B" --session sB)"
AT="$PROJ/a.jsonl"; BT="$PROJ/b.jsonl"
resp_line a1 10 5 100 5 > "$AT"; resp_line b1 20 7 200 0 > "$BT"
run_hook stop "$(sj sA "$AT")"
run_hook stop "$(sj sB "$BT")"
resp_line b2 900 0 0 0 >> "$BT"
run_hook posttool "$(cj "$PROJ" sB "git commit -m 'x
eaos finish $TA
y'" 0 "$BT")"
run_hook posttool "$(cj "$PROJ" sB "echo done # ; eaos finish $TA" 0 "$BT")"
run_hook posttool "$(cj "$PROJ" sB "$EAOS episode close $TA" 0 "$BT")"
assert_eq "(t) exits 0" "0" "$HOOK_RC"
assert_eq "(t) task A's total is unchanged" "120" "$(ledger_of "$TA" total)"
if grep '"session": "sB"' "$PROJ/.eaos/ledger.jsonl" | grep -q "\"task\": \"$TA\""; then bad "(t) a line was recorded against A for sB"; else ok "(t) nothing recorded against A for sB"; fi
rm -rf "$PROJ"

echo "=== (w) two tasks in one turn: each gets its own stretch ==="
new_project 5
T1="$(cd "$PROJ" && python3 "$EAOS" task new "first" --session sw)"
WT="$PROJ/w.jsonl"; resp_line m1 10 5 100 5 > "$WT"
run_hook stop "$(sj sw "$WT")"
resp_line m2 20 7 200 0 >> "$WT"
close_task "$T1"
T2="$(cd "$PROJ" && python3 "$EAOS" task new "second" --session sw)"
python3 -c '
import json, sys
print(json.dumps({"tool_name": "Bash", "session_id": "sw", "cwd": sys.argv[1], "tool_use_id": "tu-w", "transcript_path": sys.argv[3],
  "tool_input": {"command": "$E task new second"}, "tool_response": {"exit_code": 0, "stdout": sys.argv[2] + "\n", "stderr": ""}}))
' "$PROJ" "$T2" "$WT" > "$PROJ/w.json"
run_hook posttool "$(cat "$PROJ/w.json")"
resp_line m3 1 1 1 1 >> "$WT"
run_hook stop "$(sj sw "$WT")"
assert_eq "(w) the first task holds its own stretch" "347" "$(ledger_of "$T1" total)"
assert_eq "(w) the second holds only what came after it started" "4" "$(ledger_of "$T2" total)"
rm -rf "$PROJ"

echo "=== (u) a stop with stop_hook_active still records, and exits 0 ==="
new_project 5
TID="$(cd "$PROJ" && python3 "$EAOS" task new "reconcile" --session su)"
UT="$PROJ/u.jsonl"; resp_line m1 10 5 100 5 > "$UT"
run_hook stop "$(printf '{"cwd":"%s","session_id":"su","transcript_path":"%s","stop_hook_active":true}' "$PROJ" "$UT")"
assert_eq "(u) exits 0" "0" "$HOOK_RC"
assert_empty "(u) says nothing" "$HOOK_ERR$HOOK_OUT"
assert_eq "(u) the reconcile turn is recorded" "120" "$(ledger_of "$TID" total)"
rm -rf "$PROJ"

echo "=== (v) a missing ledger module never stops the hook or the audit ==="
new_project 5
TID="$(cd "$PROJ" && python3 "$EAOS" task new "no ledger module" --session sv)"
( cd "$PROJ" && python3 "$EAOS" phase "$TID" DESIGN >/dev/null )
mkdir -p "$CLAUDE_HOME/eaos/bin" && cp "$EAOS" "$CLAUDE_HOME/eaos/bin/eaos"
VT="$PROJ/v.jsonl"
printf '%s\n' '{"type":"assistant","message":{"usage":{"input_tokens":20,"cache_read_input_tokens":170000,"cache_creation_input_tokens":80}}}' > "$VT"
run_hook stop "$(printf '{"cwd":"%s","session_id":"sv","transcript_path":"%s"}' "$PROJ" "$VT")"
assert_eq "(v) stop exits 0" "0" "$HOOK_RC"
recorded="$(python3 -c "import json; print(json.load(open('$PROJ/.eaos/$TID/state.json')).get('context',{}).get('last'))")"
assert_eq "(v) the hook went on past the failed ledger call" "170100" "$recorded"
if [ -e "$PROJ/.eaos/ledger.jsonl" ]; then bad "(v) a ledger was written without the module"; else ok "(v) nothing was written"; fi
rm -rf "$PROJ"

echo "=== (x) a session whose shell stands below the project still finds its task ==="
new_project 5
git -C "$PROJ" init -q
mkdir -p "$PROJ/platform/src"
TW="$(cd "$PROJ/platform" && python3 "$EAOS" task new "from below" 2>/dev/null)"
if [ -f "$PROJ/.eaos/$TW/state.json" ] && [ ! -e "$PROJ/platform/.eaos" ]; then
  ok "(x) the task called from platform/ lives at the top"
else
  bad "(x) the task called from platform/ lives at the top (got: $TW)"
fi
below_json="$(python3 -c '
import json, sys
print(json.dumps({"tool_name": "Bash", "session_id": "sw", "cwd": sys.argv[1],
  "tool_use_id": "tu-w", "tool_input": {"command": "E=~/.claude/eaos/bin/eaos; $E task new \"from below\" --brief"},
  "tool_response": {"stdout": sys.argv[2] + "\n", "stderr": "", "exit_code": 0}}))
' "$PROJ/platform" "$TW")"
run_hook posttool "$below_json"
assert_eq "(x) posttool from platform/ binds the session at the top" "$TW" "$(cat "$PROJ/.eaos/sessions/sw" 2>/dev/null)"
run_hook pretool "$(printf '{"tool_name":"Agent","session_id":"sw","tool_input":{"subagent_type":"eaos-checker"},"cwd":"%s","tool_use_id":"tu-w2"}' "$PROJ/platform/src")"
assert_eq "(x) pretool from two levels below exits 0" "0" "$HOOK_RC"
assert_eq "(x) the spawn is counted on the task at the top" "1" "$(spawns_of "$PROJ" "$TW")"
# an empty .eaos/ left where the shell stands is not the project's state
mkdir "$PROJ/platform/.eaos"
run_hook pretool "$(printf '{"tool_name":"Agent","session_id":"sw","tool_input":{"subagent_type":"eaos-checker"},"cwd":"%s","tool_use_id":"tu-w4"}' "$PROJ/platform")"
assert_eq "(x) an empty .eaos where the shell stands: the spawn is still counted at the top" "2" "$(spawns_of "$PROJ" "$TW")"
# outside a git repository nothing above is looked at
PLAIN="$(mktemp -d)"; mkdir -p "$PLAIN/.eaos" "$PLAIN/below"
run_hook pretool "$(printf '{"tool_name":"Agent","session_id":"sw","tool_input":{"subagent_type":"x"},"cwd":"%s","tool_use_id":"tu-w3"}' "$PLAIN/below")"
assert_eq "(x) not a git repository: the hook stands aside" "0" "$HOOK_RC"
assert_empty "(x) and says nothing" "$HOOK_ERR$HOOK_OUT"
rm -rf "$PROJ" "$PLAIN"

echo "=== (y) the bind keeps the asker's own words with the task ==="
new_project 5
TY="$(new_task "$PROJ")"
CHAT="$(mktemp)"
python3 - "$CHAT" <<'PY'
import json, sys
with open(sys.argv[1], "w") as f:
    f.write(json.dumps({"type": "user", "promptId": "p1", "message": {"role": "user", "content":
            "Reorganise the dashboard around three things: next, the job search, and recent activity."}}) + "\n")
    f.write(json.dumps({"type": "user", "promptId": "p1", "isMeta": True,
                        "message": {"role": "user", "content": "# EAOS\n\nTask: ..."}}) + "\n")
PY
ask_json="$(python3 -c '
import json, sys
print(json.dumps({"tool_name": "Bash", "session_id": "sy", "cwd": sys.argv[1], "transcript_path": sys.argv[3],
  "tool_use_id": "tu-y", "tool_input": {"command": "E=~/.claude/eaos/bin/eaos; $E task new \"x\" --brief"},
  "tool_response": {"stdout": sys.argv[2] + "\n", "stderr": "", "exit_code": 0}}))
' "$PROJ" "$TY" "$CHAT")"
run_hook posttool "$ask_json"
assert_eq "(y) posttool exit 0" "0" "$HOOK_RC"
assert_empty "(y) and says nothing" "$HOOK_ERR$HOOK_OUT"
assert_eq "(y) the ask is the prompt as typed" \
  "Reorganise the dashboard around three things: next, the job search, and recent activity." \
  "$(python3 -c 'import json,sys; print((json.load(open(sys.argv[1])).get("ask") or {}).get("text",""))' "$PROJ/.eaos/$TY/state.json")"
assert_eq "(y) with the session it came from" "sy" \
  "$(python3 -c 'import json,sys; print((json.load(open(sys.argv[1])).get("ask") or {}).get("session",""))' "$PROJ/.eaos/$TY/state.json")"
# no transcript handed over: the bind still happens, and nothing is kept
TY2="$(new_task "$PROJ" "A second, unrelated piece of work")"
run_hook posttool "$(python3 -c '
import json, sys
print(json.dumps({"tool_name": "Bash", "session_id": "sy2", "cwd": sys.argv[1],
  "tool_use_id": "tu-y2", "tool_input": {"command": "E=~/.claude/eaos/bin/eaos; $E task new \"y\" --brief"},
  "tool_response": {"stdout": sys.argv[2] + "\n", "stderr": "", "exit_code": 0}}))
' "$PROJ" "$TY2")"
assert_eq "(y) no transcript: the session is still bound" "$TY2" "$(cat "$PROJ/.eaos/sessions/sy2" 2>/dev/null)"
assert_eq "(y) no transcript: no ask is kept" "none" \
  "$(python3 -c 'import json,sys; print("ask" if json.load(open(sys.argv[1])).get("ask") else "none")' "$PROJ/.eaos/$TY2/state.json")"
rm -rf "$PROJ" "$CHAT"

# (model) a spawn whose prompt carries a unit's brief must run on that unit's model. These and
# the (lead) scenarios run against the fixture routing file (the mechanism, not the shipped
# choice) and a throwaway user home (never the developer's ~/.eaos/rules.json).
export EAOS_ROUTING="$REPO_ROOT/tests/fixtures/routing.yaml"
new_project 5
export EAOS_USER_HOME="$PROJ/userhome"
TM="$(new_task "$PROJ" "model task")"
( cd "$PROJ" && python3 "$EAOS" unit start "$TM" --kind edit --title "copy edit" >/dev/null )
sj() { python3 -c '
import json, sys
cwd, task, model = sys.argv[1:4]
ti = {"subagent_type": "eaos-builder", "prompt": "EAOS UNIT BRIEF %s/U-001 kind=edit model=haiku\nItem: copy edit" % task}
if model:
    ti["model"] = model
print(json.dumps({"tool_name": "Agent", "cwd": cwd, "tool_use_id": "tu-" + (model or "none"), "tool_input": ti}))' "$@"; }
run_hook pretool "$(sj "$PROJ" "$TM" "")"
assert_eq "(model) an edit unit spawned with no model is blocked" "2" "$HOOK_RC"
assert_contains "(model) the refusal names the model to pass" "$HOOK_ERR" "model haiku"
run_hook pretool "$(sj "$PROJ" "$TM" "haiku")"
assert_eq "(model) the same spawn with model haiku is allowed" "0" "$HOOK_RC"
qj() { python3 -c '
import json, sys
ti = {"subagent_type": "eaos-checker", "prompt": "Check this unit. Its brief said:\nEAOS UNIT BRIEF %s/U-001 kind=edit model=haiku" % sys.argv[2]}
print(json.dumps({"tool_name": "Agent", "cwd": sys.argv[1], "tool_use_id": "tu-quote", "tool_input": ti}))' "$@"; }
run_hook pretool "$(qj "$PROJ" "$TM")"
assert_eq "(model) a prompt that quotes a brief on a later line is not that unit's spawn" "0" "$HOOK_RC"
pj() { python3 -c '
import json, sys
ti = {"subagent_type": "eaos-builder", "prompt": "U-001\nEAOS UNIT BRIEF %s/U-001 kind=edit model=haiku\nItem: copy edit" % sys.argv[2]}
print(json.dumps({"tool_name": "Agent", "cwd": sys.argv[1], "tool_use_id": "tu-pasted", "tool_input": ti}))' "$@"; }
run_hook pretool "$(pj "$PROJ" "$TM")"
assert_eq "(model) what unit start printed, pasted whole with no model, is blocked" "2" "$HOOK_RC"

# (lead) the lead's own edits on a gated task: two pass, the third is blocked, a unit lifts it.
# Each allowed edit is made to land (the file changes): an attempt that never landed is not counted.
new_project 5
export EAOS_USER_HOME="$PROJ/userhome"
TL="$( cd "$PROJ" && python3 "$EAOS" task new "lead edits" --brief --paths a.txt --criterion "AC-1: a is b" --session s1 | grep -E '^T-[0-9]+$' )"
run_hook guard "$(gj Edit file_path "$PROJ/a.txt" s1 "$PROJ")"
assert_eq "(lead) first edit by the lead is allowed" "0" "$HOOK_RC"
echo a > "$PROJ/a.txt"
run_hook guard "$(gj Write file_path "$PROJ/b.txt" s1 "$PROJ")"
assert_eq "(lead) second edit by the lead is allowed" "0" "$HOOK_RC"
echo b > "$PROJ/b.txt"
run_hook guard "$(gj Edit file_path "$PROJ/c.txt" s1 "$PROJ")"
assert_eq "(lead) third edit by the lead is blocked" "2" "$HOOK_RC"
assert_contains "(lead) the refusal says to start a unit" "$HOOK_ERR" "unit start"
( cd "$PROJ" && python3 "$EAOS" unit start "$TL" --kind build --title "the rest" --decided none >/dev/null )
run_hook guard "$(gj Edit file_path "$PROJ/c.txt" s1 "$PROJ")"
assert_eq "(lead) with a unit holding the pen the edit is allowed" "0" "$HOOK_RC"
run_hook guard "$(gj Edit file_path "$PROJ/.eaos/$TL/artifacts/x.md" s1 "$PROJ")"
assert_eq "(lead) a file under .eaos is never counted or blocked" "0" "$HOOK_RC"
rm -rf "$PROJ"
new_project 5
export EAOS_USER_HOME="$PROJ/userhome"
( cd "$PROJ" && python3 "$EAOS" task new "lead tries" --brief --paths a.txt --criterion "AC-1: a is b" --session s2 >/dev/null )
echo a > "$PROJ/a.txt"
for n in 1 2 3; do run_hook guard "$(gj Edit file_path "$PROJ/a.txt" s2 "$PROJ")"; done
assert_eq "(lead) three edits that never changed the file are not blocked" "0" "$HOOK_RC"
rm -rf "$PROJ"

echo "=== (goal) a locked goal with a ready item is not left between items ==="
new_project 5
export EAOS_USER_HOME="$PROJ/user-home"
GINT="$CLAUDE_HOME/intent.md"
printf -- '- R-1 Links expire after 7 days.\n- A-1 An 8-day-old link does not redirect.\n' > "$GINT"
GID="$(cd "$PROJ" && python3 "$EAOS" task new "Hook goal" --kind goal | tail -1)"
plan_json="$(python3 -c '
import json, sys
print(json.dumps({"tool_name": "Bash", "session_id": "gp", "cwd": sys.argv[1], "tool_use_id": "tu-gp",
  "tool_input": {"command": "E=~/.claude/eaos/bin/eaos; $E goal plan --file .eaos/plan.md"},
  "tool_response": {"stdout": sys.argv[2] + "\nGOAL PLAN recorded: " + sys.argv[2] + "\n", "exit_code": 0}}))
' "$PROJ" "$GID")"
run_hook posttool "$plan_json"
assert_eq "(goal) a plan call binds the chat to the goal it made" "$GID" "$(cat "$PROJ/.eaos/sessions/gp" 2>/dev/null)"
rm -f "$PROJ/.eaos/sessions/gp"
( cd "$PROJ" && python3 "$EAOS" goal intent "$GID" --file "$GINT" >/dev/null && python3 "$EAOS" goal lock "$GID" >/dev/null </dev/null )
GT1="$(cd "$PROJ" && python3 "$EAOS" goal item "$GID" --title "expiry" --serves R-1 | tail -1)"
rules_json() {  # rules_json <session> <command tail>
  python3 -c '
import json, sys
print(json.dumps({"tool_name": "Bash", "session_id": sys.argv[2], "cwd": sys.argv[1], "tool_use_id": "tu-" + sys.argv[2],
  "tool_input": {"command": "python3 ~/.claude/eaos/bin/eaos rules " + sys.argv[3]},
  "tool_response": {"stdout": "rules\n", "exit_code": 0}}))
' "$PROJ" "$1" "$2"
}
run_hook posttool "$(rules_json gr "$GT1")"
if [ -e "$PROJ/.eaos/sessions/gr" ]; then bad "(goal) reading an item's rules bound the chat"; \
else ok "(goal) reading an item's rules binds nothing"; fi
run_hook posttool "$(rules_json gs "$GT1 --paths a.txt")"
assert_eq "(goal) an item's start call binds a fresh chat to it" "$GT1" "$(cat "$PROJ/.eaos/sessions/gs" 2>/dev/null)"
rm -f "$PROJ/.eaos/sessions/gs"
# the chats below are bound to the goal, as a plan call binds one: an unbound chat never adopts a task
for s in g1 g2 g3; do printf '%s\n' "$GID" > "$PROJ/.eaos/sessions/$s"; done

printf '%s\n' "$GID" > "$PROJ/.eaos/sessions/g0"
run_hook stop "$(printf '{"cwd":"%s","session_id":"g0","transcript_path":"%s/gone.jsonl"}' "$PROJ" "$PROJ")"
assert_eq "(goal) a transcript handed over that cannot be read lets the chat go" "0" "$HOOK_RC"
case "$HOOK_ERR" in *"GOAL NOT DONE"*) bad "(goal) an unreadable transcript held the chat" ;; *) ok "(goal) and it is not held" ;; esac
run_hook stop "$(printf '{"cwd":"%s","session_id":"g1"}' "$PROJ")"
assert_eq "(goal) stop is blocked while an item is ready" "2" "$HOOK_RC"
assert_contains "(goal) the block carries the marker" "$HOOK_ERR" "GOAL NOT DONE"
assert_contains "(goal) the block names the next item" "$HOOK_ERR" "NEXT: $GT1"
( cd "$PROJ" && python3 "$EAOS" goal wait "$GID" --reason "pick a colour" >/dev/null )
run_hook stop "$(printf '{"cwd":"%s","session_id":"g2"}' "$PROJ")"
assert_eq "(goal) a goal that waits on a person is let go" "0" "$HOOK_RC"
assert_empty "(goal) and nothing is said" "$HOOK_ERR"
( cd "$PROJ" && python3 "$EAOS" goal next "$GID" >/dev/null )
run_hook stop "$(printf '{"cwd":"%s","session_id":"g2","stop_hook_active":true}' "$PROJ")"
assert_eq "(goal) another chat is held once too, even on a retry stop" "2" "$HOOK_RC"
run_hook stop "$(printf '{"cwd":"%s","session_id":"g1"}' "$PROJ")"
assert_eq "(goal) the same chat is never held twice for one step" "0" "$HOOK_RC"
run_hook stop "$(printf '{"cwd":"%s","session_id":"g3"}' "$PROJ")"
assert_eq "(goal) a step is held at most twice in all" "0" "$HOOK_RC"
unset EAOS_USER_HOME
rm -rf "$PROJ"

echo "=== (repeat) posttool counts a configured check command run again on unchanged code ==="
new_project 5
export EAOS_USER_HOME="$PROJ/userhome"
printf '{"checks":[{"name":"test","category":"test","cmd":"npm test"}]}' > "$PROJ/eaos.rules.json"
rj() {  # rj <cwd> <command>
  printf '{"tool_name":"Bash","session_id":"rp","cwd":"%s","tool_use_id":"tu-%s","tool_input":{"command":"%s"},"tool_response":{"stdout":"","exit_code":0}}' \
    "$1" "$RANDOM" "$2"
}
run_hook posttool "$(rj "$PROJ" "npm test")"
assert_eq "(repeat) first run exit 0" "0" "$HOOK_RC"
assert_empty "(repeat) first run says nothing" "$HOOK_OUT"
run_hook posttool "$(rj "$PROJ" "npm test 2>&1 | tail -5")"
assert_empty "(repeat) second run says nothing" "$HOOK_OUT"
run_hook posttool "$(rj "$PROJ" "npm test")"
assert_eq "(repeat) third run never blocks" "0" "$HOOK_RC"
assert_contains "(repeat) third run is told, as context for the model" "$HOOK_OUT" '"additionalContext"'
assert_contains "(repeat) and names the command" "$HOOK_OUT" 'ran 3 times on unchanged code'
run_hook posttool "$(rj "$PROJ" "ls")"
assert_empty "(repeat) another command says nothing" "$HOOK_OUT"
assert_eq "(repeat) two repeats recorded" "2" "$(wc -l < "$PROJ/.eaos/repeats.jsonl" | tr -d ' ')"
rm -f "$PROJ/eaos.rules.json"
run_hook posttool "$(rj "$PROJ" "npm test")"
assert_empty "(repeat) no rules file: nothing counted" "$HOOK_OUT"
unset EAOS_USER_HOME
rm -rf "$PROJ"

echo ""
echo "========================================"
echo "$pass_count passed, $fail_count failed"
if [ "$fail_count" -gt 0 ]; then
  exit 1
fi
exit 0

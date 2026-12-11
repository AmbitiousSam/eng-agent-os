#!/usr/bin/env bash
# eaos-hook.sh — Claude Code hook accelerator for EAOS (mechanism M-007:
# hooks-as-accelerators, mechanisms.yaml).
#
# ACCELERATOR, NOT AUTHORITY (spec §11 "Enforcement chain"): the eaos runtime/adapter
# wrapper is the authoritative mutation path. This script only makes `eaos spawn` and
# `eaos audit` happen without model cooperation, on a host that reliably delivers these
# hook events — it never becomes a second source of truth, and `eaos audit` remains the
# final reconciliation backstop regardless of whether this script ran at all.
#
# WHICH TASK (review round 4 HIGH-4): the task is resolved per SESSION through
# `eaos session resolve --session <session_id>` (.eaos/sessions/<session-id>), never
# through the global .eaos/CURRENT alone — two Claude sessions in one checkout must not
# attribute each other's spawns/audits. The mapping is created mechanically by the
# `posttool` mode below the moment `eaos task new` runs (PostToolUse on Bash: the task id
# is in the tool's stdout), or by `task new --session` / $EAOS_SESSION_ID. Resolution
# rules live in the CLI (one place, unit-tested); the short version: only a mapped active
# task is acted on — an unmapped session NEVER adopts a task (round 5 item 1), it fails
# OPEN. Hosts without session ids fall back to CURRENT only while no session is tracked.
#
# FAIL OPEN by default: any infrastructure problem (no .eaos dir, no eaos binary,
# unparseable stdin, no resolvable task, an eaos usage/exit-2 error, and — round 4
# HIGH-2 — eaos exit 4 = LOCK CONTENTION) exits 0 silently. An accelerator that turns
# into a wall on its own bugs, or on another process holding a lock for 2 seconds, is
# worse than no accelerator. The INTENTIONAL fail-closed cases are each driven by a named
# POLICY verdict, never by this script's own logic:
#   pretool: eaos spawn exits 1 AND names the reason (BUDGET EXCEEDED, task BLOCKED or MODEL
#            MISMATCH) -> exit 2, which blocks the tool call — the ceiling is binding.
#   guard:   the scenario store, the pen held by another task, or eaos lead-edit exiting 1
#            with LEAD EDITS -> exit 2, which blocks the Edit/Write (see the guard below).
#   stop:    eaos audit COMPLETED and exits 1 (bookkeeping drift found) -> exit 2, which
#            tells the MODEL to reconcile and continues the turn (not a human wall).
#
# Hook JSON contract confirmed against https://code.claude.com/docs/en/hooks 2026-09-05:
# every event carries session_id/cwd; PreToolUse/PostToolUse carry tool_name/tool_input/
# tool_use_id (PostToolUse adds tool_response — for Bash an object with stdout/stderr);
# Stop carries stop_hook_active. Exit 0 = allow, exit 2 = block with stderr shown to the
# model (PostToolUse cannot block), any other non-zero = non-blocking.
#
# Usage: eaos-hook.sh <pretool|posttool|stop|guard>   (hook JSON arrives on stdin; nothing is
# written to stdout on the fail-open or exit-0 paths, so a healthy run is silent).
set -u

mode="${1:-}"
case "$mode" in
  pretool|posttool|stop|guard) ;;
  *) exit 0 ;;   # unknown/missing mode: never wedge an unrecognized invocation
esac

command -v python3 >/dev/null 2>&1 || exit 0

# ---- guard: three boundaries that were advisory until a hook could hold them ----------------
# (1) SCENARIO STORE. Nobody needs direct file access to it: the lead writes scenarios and the
#     checker reads them through `eaos scenario ...`, whose command text never names the path.
#     Any Read/Grep/Glob/Edit/Write aimed inside it, or a Bash command that names it, is refused.
#     Honest limit: a shell command that hides the path (variables, globbing) still gets through.
# (2) THE PEN. One writer per workspace: an Edit/Write is refused when the workspace lease is
#     held by a DIFFERENT active task than the one this session is bound to. No lease, no
#     binding, or a file outside any EAOS workspace = allowed. `sed`/redirects are not covered.
# (3) THE LEAD'S OWN EDITS: see below the python block.
# Fails open on anything unexpected. Exit 2 blocks and shows stderr to the model.
if [ "$mode" = "guard" ]; then
  HOOK_JSON="$(cat)"
  le="$(HOOK_JSON="$HOOK_JSON" CLAUDE_HOME_DIR="${CLAUDE_HOME:-$HOME/.claude}" python3 - <<'PY'
import json, os, sys
try:
    d = json.loads(os.environ.get("HOOK_JSON") or "{}")
    tool = str(d.get("tool_name") or "")
    ti = d.get("tool_input") or {}
    if not isinstance(ti, dict):
        sys.exit(0)
    root = os.environ.get("EAOS_SCENARIO_HOME") or os.path.join(os.environ["CLAUDE_HOME_DIR"], "eaos", "scenarios")
    roots = {os.path.abspath(os.path.expanduser(root))}
    roots.add(os.path.realpath(next(iter(roots))))
    def inside(path):
        if not isinstance(path, str) or not path:
            return False
        ap = os.path.abspath(os.path.expanduser(path))
        rp = os.path.realpath(ap)
        return any(x == r or x.startswith(r + os.sep) for r in roots for x in (ap, rp))
    refuse = ("EAOS: the scenario store is off limits to direct access. Builders never read it; "
              "the checker uses `eaos scenario list <task> --for checker`.")
    if tool == "Bash":
        cmd = str(ti.get("command") or "")
        if "eaos/scenarios" in cmd or any(r in cmd for r in roots):
            print(refuse, file=sys.stderr); sys.exit(2)
        sys.exit(0)
    paths = [ti.get(k) for k in ("file_path", "path", "notebook_path")]
    if any(inside(x) for x in paths) or any(r in str(ti.get("pattern") or "") for r in roots):
        print(refuse, file=sys.stderr); sys.exit(2)
    if tool not in ("Edit", "Write", "MultiEdit", "NotebookEdit"):
        sys.exit(0)
    target = next((x for x in paths if isinstance(x, str) and x), None)
    sid = str(d.get("session_id") or "")
    if not target or not sid:
        sys.exit(0)
    cur = os.path.dirname(os.path.abspath(os.path.expanduser(target)))
    ws = None
    while True:
        if os.path.isdir(os.path.join(cur, ".eaos")):
            ws = cur; break
        nxt = os.path.dirname(cur)
        if nxt == cur:
            break
        cur = nxt
    if not ws or os.path.abspath(target).startswith(os.path.join(ws, ".eaos") + os.sep):
        sys.exit(0)
    # for the lead_edits count below: the workspace, the file, the session, the tool call
    for part in (ws, os.path.abspath(target), sid, str(d.get("tool_use_id") or "")):
        print(part.replace("\n", " "))
    with open(os.path.join(ws, ".eaos", "writer.json"), encoding="utf-8") as f:
        lease = json.load(f) or {}
    holder = lease.get("task")
    with open(os.path.join(ws, ".eaos", "sessions", sid), encoding="utf-8") as f:
        mine = f.read().strip()
    if not holder or not mine or holder == mine:
        sys.exit(0)
    with open(os.path.join(ws, ".eaos", holder, "state.json"), encoding="utf-8") as f:
        if json.load(f).get("status") == "closed":
            sys.exit(0)
    print(f"EAOS: {holder}/{lease.get('unit')} holds the pen for this workspace and this session "
          f"works {mine}. One writer per workspace: wait for its handoff, work in a separate "
          f"worktree, or have the holder run `eaos writer release`.", file=sys.stderr)
    sys.exit(2)
except SystemExit:
    raise
except Exception:
    sys.exit(0)
PY
)" || exit $?
  # (3) THE LEAD'S OWN EDITS. On a gated task, with no unit holding the pen, the edit past
  #     `lead_edits` in routing.yaml is refused: a builder makes the rest. The runtime decides;
  #     only its named verdict blocks, anything else fails open.
  [ -n "$le" ] || exit 0
  { IFS= read -r le_ws; IFS= read -r le_file; IFS= read -r le_sid; IFS= read -r le_key; } <<<"$le"
  [ -n "${le_ws:-}" ] && [ -n "${le_file:-}" ] || exit 0
  g_home="${CLAUDE_HOME:-$HOME/.claude}"
  g_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" 2>/dev/null && pwd)"
  g_bin=""
  if [ -f "$g_home/eaos/bin/eaos" ]; then g_bin="$g_home/eaos/bin/eaos"
  elif [ -n "$g_dir" ] && [ -f "$g_dir/eaos" ]; then g_bin="$g_dir/eaos"; fi
  [ -n "$g_bin" ] || exit 0
  out="$(cd "$le_ws" 2>/dev/null && python3 "$g_bin" lead-edit --session "${le_sid:-}" --file "$le_file" \
         --idempotency-key "hook:${le_key:-}" 2>&1)"
  rc=$?
  if [ "$rc" -eq 1 ]; then
    case "$out" in *"LEAD EDITS"*) printf '%s\n' "$out" >&2; exit 2 ;; esac
  fi
  exit 0
fi

stdin_json="$(cat)" || exit 0

# ---- resolve the eaos binary: installed copy first, then this repo's own runtime/eaos
# (relative to this script) so the same hook works against a dev checkout in tests.
CLAUDE_HOME_DIR="${CLAUDE_HOME:-$HOME/.claude}"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" 2>/dev/null && pwd)"
EAOS_BIN=""
if [ -f "$CLAUDE_HOME_DIR/eaos/bin/eaos" ]; then
  EAOS_BIN="$CLAUDE_HOME_DIR/eaos/bin/eaos"
elif [ -n "$SCRIPT_DIR" ] && [ -f "$SCRIPT_DIR/eaos" ]; then
  EAOS_BIN="$SCRIPT_DIR/eaos"
fi
[ -n "$EAOS_BIN" ] || exit 0

# ---- one python3 call parses the whole hook payload and hands back shell-safe
# KEY='quoted value' assignments (shlex.quote — safe under eval even if a value came
# from untrusted tool_input text; scenario (i) in test_eaos_hooks.sh proves it). Keeping
# this to a single process is what makes the hook fast enough to sit on every
# PreToolUse/PostToolUse/Stop without being felt.
parsed="$(python3 -c '
import json, sys, shlex, hashlib, re, os

raw = sys.stdin.read()
try:
    d = json.loads(raw)
    ok = isinstance(d, dict)
except Exception:
    d, ok = {}, False

tool_name = str(d.get("tool_name") or "")
cwd = str(d.get("cwd") or "")
transcript_path = str(d.get("transcript_path") or "")
tool_use_id = str(d.get("tool_use_id") or "")
session_id = str(d.get("session_id") or "")
# only a CLI-valid session id is forwarded; anything else = "no session id" (fallback rules)
if not re.match(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$", session_id):
    session_id = ""
stop_hook_active = bool(d.get("stop_hook_active"))

tool_input = d.get("tool_input") or {}
if not isinstance(tool_input, dict):
    tool_input = {}
agent_name = tool_input.get("subagent_type") or tool_input.get("description") or "unnamed"
agent_name = str(agent_name).strip()[:40] or "unnamed"
spawn_model = str(tool_input.get("model") or "").strip()[:40]
if not re.match(r"^[A-Za-z0-9._-]*$", spawn_model):
    spawn_model = ""
# only a prompt that BEGINS with a brief spawns that unit; one that quotes it does not
m_unit = re.match(r"\s*(?:U-\d+\s+)?EAOS UNIT BRIEF (T-\d+/U-\d+)\b", str(tool_input.get("prompt") or ""))
spawn_unit = m_unit.group(1) if m_unit else ""

# posttool: did this Bash call run `eaos task new`, and which id did it print?
# Command text and stdout are UNTRUSTED (round 5 item 2): `eaos task new` must appear in
# command position (start / after ; & | ( or newline, optional VAR=x prefixes, optional
# python3 and a path) — not inside a string, echo argument or comment; the tool must have
# exited 0; and stdout must contain exactly ONE distinct bare task-id line (`task new`
# prints the id on its own line; `status`/`report` output never does — the real 09-09 run
# chained `$E status` after `task new`, so "last line" was wrong). Even then
# `session bind --fresh` in the CLI only accepts a recent, unclaimed task.
command = str(tool_input.get("command") or "")
# The eaos word may be a literal (with or without a path/python3 prefix) OR a shell variable
# holding it — `E=~/.claude/eaos/bin/eaos; $E task new` is the shape the orchestrator
# actually writes (real run 2026-09-09 — every hook fire failed open because this regex
# demanded a literal `eaos`). The --fresh guard in the CLI is the real hijack protection; the
# regex only has to reject string/echo/comment positions.
eaos_word = r"(?:(?:python3?\s+)?(?:\S*/)?eaos|\"?\$\{?[A-Za-z_][A-Za-z0-9_]*\}?\"?)"
# `goal plan` makes a goal and prints its id on one bare line, as `task new` does
cmd_pos = r"(?:^|[;&|(]|\n)\s*(?:[A-Za-z_][A-Za-z0-9_]*=\S*\s+)*" + eaos_word + r"\s+(?:task\s+new|goal\s+plan)\b"
is_task_new = bool(re.search(cmd_pos, command))
new_task_id = ""
if is_task_new:
    resp = d.get("tool_response")
    exit_code = resp.get("exit_code", 0) if isinstance(resp, dict) else 0
    text = resp.get("stdout", "") if isinstance(resp, dict) else resp
    text = text if isinstance(text, str) else json.dumps(resp)
    ids = {ln.strip() for ln in text.splitlines() if re.fullmatch(r"T-\d+", ln.strip())}
    if exit_code in (0, "0", None) and len(ids) == 1:
        new_task_id = ids.pop()

# Resume path (run 8): a fresh context picks an existing task up with
# `eaos status --packet T-nnn`; no `task new` runs, so nothing bound the session and the
# checker spawn went uncounted. Same command-position rule; the id comes from the COMMAND
# (exactly one), and `session bind --resume` only accepts an active, unclaimed task.
resume_task_id = ""
if not new_task_id:
    # `rules <item> --paths ...` is the start call of a goal item: it binds a fresh chat as a packet
    # does. `rules <task>` alone only reads, and binds nothing.
    st_pos = r"(?:^|[;&|(]|\n)\s*(?:[A-Za-z_][A-Za-z0-9_]*=\S*\s+)*" + eaos_word + r"\s+(status|rules)\b([^;&|\n]*)"
    rids = set()
    for m in re.finditer(st_pos, command):
        if "--packet" in m.group(2) if m.group(1) == "status" else "--paths" in m.group(2):
            rids.update(re.findall(r"(?<![\w-])T-\d+(?![\w-])", m.group(2).split("--paths")[0]))
    resp = d.get("tool_response")
    exit_code = resp.get("exit_code", 0) if isinstance(resp, dict) else 0
    if exit_code in (0, "0", None) and len(rids) == 1:
        resume_task_id = rids.pop()

# Worktree runs (run 12): the session sits in the main checkout while every eaos command
# is `cd <worktree>; $E ...`, so the payload cwd names the WRONG .eaos and the checker
# spawn went uncounted. Collect the command-position `cd` targets; the shell side binds in
# the first one that really holds the task and remembers it for this session.
cmd_dirs = []
for m in re.finditer(r"(?:^|[;&|(]|\n)\s*cd\s+(\"[^\"]+\"|\x27[^\x27]+\x27|[^\s;&|)]+)", command):
    t = m.group(1).strip("\"\x27")
    t = os.path.expanduser(t)
    if not os.path.isabs(t) and cwd:
        t = os.path.join(cwd, t)
    t = os.path.normpath(t)
    if ":" not in t and "\n" not in t and t not in cmd_dirs:
        cmd_dirs.append(t)

# Idempotency key material: the tool_use_id when present (stable across a hook retry
# for the SAME tool call), else a hash of the raw input (best-effort — still collapses
# byte-identical retries of an otherwise unidentified call).
# Repeat runs (gap 3): does this Bash command name one of the check commands of the repository?
# Only a cheap look here (a few stat calls and one small JSON file); the runtime decides whether it
# really ran one, and counts it, only when this says it may have.
repeat_hit = ""
if tool_name.lower() == "bash" and command and cwd:
    try:
        d_ = os.path.realpath(cwd)
        for _ in range(40):
            rp = os.path.join(d_, "eaos.rules.json")
            if os.path.isfile(rp):
                with open(rp, encoding="utf-8") as f:
                    cs = (json.load(f) or {}).get("checks")
                flat = " ".join(command.split())
                if isinstance(cs, list) and any(isinstance(c, dict) and isinstance(c.get("cmd"), str)
                                                and c["cmd"].split() and " ".join(c["cmd"].split()) in flat
                                                for c in cs):
                    repeat_hit = "1"
                break
            if os.path.exists(os.path.join(d_, ".git")) or os.path.dirname(d_) == d_:
                break
            d_ = os.path.dirname(d_)
    except Exception:
        repeat_hit = ""

key_src = tool_use_id if tool_use_id else raw
idem_key = "hook:" + hashlib.sha256(key_src.encode("utf-8", "surrogatepass")).hexdigest()

fields = {
    "PARSE_OK": "true" if ok else "false",
    "TOOL_NAME": tool_name,
    "CWD": cwd,
    "SESSION_ID": session_id,
    "AGENT_NAME": agent_name,
    "SPAWN_MODEL": spawn_model,
    "SPAWN_UNIT": spawn_unit,
    "STOP_HOOK_ACTIVE": "true" if stop_hook_active else "false",
    "IDEM_KEY": idem_key,
    "NEW_TASK_ID": new_task_id,
    "RESUME_TASK_ID": resume_task_id,
    "CMD_DIRS": ":".join(cmd_dirs[:8]),
    "TRANSCRIPT_PATH": transcript_path,
    "REPEAT_HIT": repeat_hit,
}
for k, v in fields.items():
    print(f"{k}={shlex.quote(v)}")
' <<<"$stdin_json" 2>/dev/null)" || exit 0

eval "$parsed" || exit 0
[ "${PARSE_OK:-false}" = "true" ] || exit 0

cwd="${CWD:-}"
[ -n "$cwd" ] || cwd="$PWD"

# eaos_home <dir>: the directory that holds .eaos for a directory at or below it: the directory
# itself, or the nearest one above it, no higher than the top of its git repository. The
# runtime moves to its project's directory by the same walk (project_root), so a session
# whose shell has moved into a subdirectory still finds its task. Outside a git repository
# nothing above is looked at. The user-level directory (~/.eaos) is never a project's state.
# An empty .eaos is a leftover and marks nothing. Nothing found: the directory as given.
has_state() { [ -d "$1/.eaos" ] && [ -n "$(ls -A "$1/.eaos" 2>/dev/null | grep -v '^\.DS_Store$')" ]; }
eaos_home() {
  local d="$1" found="" user="${EAOS_USER_HOME:-$HOME/.eaos}"
  if has_state "$d"; then printf '%s\n' "$d"; return 0; fi
  while [ -n "$d" ] && [ "$d" != "/" ] && [ "$d" != "." ]; do
    if [ -z "$found" ] && has_state "$d" && ! [ "$d/.eaos" -ef "$user" ]; then found="$d"; fi
    if [ -e "$d/.git" ]; then printf '%s\n' "${found:-$1}"; return 0; fi
    d="$(dirname "$d")"
  done
  printf '%s\n' "$1"
}
cwd="$(eaos_home "$cwd")"

# Session -> workspace pointer (run 12). Written by the binder when the task lives in a
# directory other than the payload cwd (a git worktree); read by pretool/stop so they act
# on the workspace this session is really working in. A pointer whose workspace no longer
# resolves a task for this session is ignored (the task closed) and the payload cwd applies.
WS_DIR="$CLAUDE_HOME_DIR/eaos/session-ws"
ws_file=""
[ -n "${SESSION_ID:-}" ] && ws_file="$WS_DIR/$SESSION_ID"
if [ "$mode" != "posttool" ] && [ -n "$ws_file" ] && [ -f "$ws_file" ]; then
  ws="$(head -n 1 "$ws_file" 2>/dev/null)"
  if [ -n "$ws" ] && [ -d "$ws/.eaos" ] && \
     (cd "$ws" 2>/dev/null && python3 "$EAOS_BIN" session resolve --session "$SESSION_ID" >/dev/null 2>&1); then
    cwd="$ws"
  fi
fi
if [ "$mode" != "posttool" ]; then
  [ -d "$cwd/.eaos" ] || exit 0   # not an EAOS project: nothing to accelerate
fi

# bind_in <task> <flag>: try the command's own `cd` targets first, then the payload cwd.
bind_in() {
  local task="$1" flag="$2" d IFS=:
  for d in ${CMD_DIRS:-} "$cwd"; do
    [ -n "$d" ] || continue
    d="$(eaos_home "$d")"
    [ -f "$d/.eaos/$task/state.json" ] || continue
    if (cd "$d" 2>/dev/null && python3 "$EAOS_BIN" session bind "$task" \
          --session "$SESSION_ID" "$flag" >/dev/null 2>&1); then
      # Keep the asker's own words with the task (the last prompt of this chat, read from the
      # transcript the host hands over). Never blocks; a task whose ask is already kept keeps it.
      if [ -n "${TRANSCRIPT_PATH:-}" ] && [ -f "$TRANSCRIPT_PATH" ]; then
        (cd "$d" 2>/dev/null && python3 "$EAOS_BIN" ask record "$task" --session "$SESSION_ID" \
           --transcript "$TRANSCRIPT_PATH" >/dev/null 2>&1) || true
      fi
      if [ "$d" != "$cwd" ]; then
        mkdir -p "$WS_DIR" 2>/dev/null && printf '%s\n' "$d" > "$ws_file" 2>/dev/null
      else
        rm -f "$ws_file" 2>/dev/null
      fi
      return 0
    fi
  done
  return 0
}

lname="$(printf '%s' "${TOOL_NAME:-}" | tr '[:upper:]' '[:lower:]')"

# Session-scoped task resolution (rules: `eaos session resolve`, see header). Any
# non-zero result — no task, ambiguity, lock contention, usage error — means fail open.
resolve_task() {
  if [ -n "${SESSION_ID:-}" ]; then
    (cd "$cwd" 2>/dev/null && python3 "$EAOS_BIN" session resolve --session "$SESSION_ID" 2>/dev/null)
  else
    (cd "$cwd" 2>/dev/null && python3 "$EAOS_BIN" session resolve 2>/dev/null)
  fi
}

case "$mode" in
posttool)
  # Bind this session to the task `eaos task new` just created. PostToolUse can never
  # block, and a failed bind only means the fallback rules apply later.
  [ "$lname" = "bash" ] || exit 0
  # A check command of this repository run again on unchanged code: counted, and the third run is
  # told where the first result is (JSON additionalContext on stdout). Never blocks; only when the
  # payload parse saw one of the repository's check commands in the command.
  if [ "${REPEAT_HIT:-}" = "1" ] && [ -d "$cwd/.eaos" ]; then
    printf '%s' "$stdin_json" | (cd "$cwd" 2>/dev/null && python3 "$EAOS_BIN" bash-ran 2>/dev/null) || true
  fi
  [ -n "${SESSION_ID:-}" ] || exit 0
  # A task this session was bound to was closed since the last Stop: the runtime left a marker
  # (.eaos/sessions-closed/<session>, written from its own state, never from command text).
  # Hand the chat's use so far to that task now, before the session is bound to the next one.
  # Output discarded, result ignored; the marker is used once.
  if [ -n "${TRANSCRIPT_PATH:-}" ] && [ -f "$TRANSCRIPT_PATH" ] && \
     { [ -n "${RESUME_TASK_ID:-}" ] || [ -n "${NEW_TASK_ID:-}" ]; }; then
    mk_ws=""
    [ -n "$ws_file" ] && [ -f "$ws_file" ] && mk_ws="$(head -n 1 "$ws_file" 2>/dev/null)"
    (
      IFS=:
      for d in ${CMD_DIRS:-} "$mk_ws" "$cwd"; do
        [ -n "$d" ] || continue
        d="$(eaos_home "$d")"
        [ -f "$d/.eaos/sessions-closed/$SESSION_ID" ] || continue
        cd "$d" 2>/dev/null && python3 "$EAOS_BIN" ledger record --to-last \
          --session "$SESSION_ID" --transcript "$TRANSCRIPT_PATH" >/dev/null 2>&1
        break
      done
    ) >/dev/null 2>&1
  fi
  if [ -z "${NEW_TASK_ID:-}" ] && [ -n "${RESUME_TASK_ID:-}" ]; then
    bind_in "$RESUME_TASK_ID" --resume
    exit 0
  fi
  [ -n "${NEW_TASK_ID:-}" ] || exit 0
  bind_in "$NEW_TASK_ID" --fresh
  exit 0
  ;;
pretool)
  # Case-insensitive match on the agent-launching tool. This is a second, independent
  # check on top of whatever matcher settings.json used to fire this hook in the first
  # place (belt-and-suspenders: harmless if settings.json already narrowed it).
  case "$lname" in
    task|agent) ;;
    *) exit 0 ;;
  esac
  current_task="$(resolve_task)" || exit 0
  [ -n "$current_task" ] || exit 0

  out="$(cd "$cwd" 2>/dev/null && python3 "$EAOS_BIN" spawn "$current_task" \
         --agent "${AGENT_NAME:-unnamed}" --model "${SPAWN_MODEL:-}" --unit "${SPAWN_UNIT:-}" \
         --idempotency-key "${IDEM_KEY}" 2>&1)"
  rc=$?
  # Block ONLY on a named policy verdict. rc 4 (lock busy), rc 2 (usage), or an rc 1
  # that does not carry one of the three policy markers all fail open.
  if [ "$rc" -eq 1 ]; then
    case "$out" in
      *"BUDGET EXCEEDED"*|*BLOCKED*|*"MODEL MISMATCH"*)
        printf '%s\n' "$out" >&2
        exit 2 ;;
    esac
  fi
  exit 0
  ;;
stop)
  current_task="$(resolve_task)" || current_task=""

  # Token ledger (measure only; spec 2026-11-23 Part 2). Sums the lead's transcript and every
  # unit transcript below it into .eaos/ledger.jsonl. Never blocks: a failure writes nothing,
  # and a transcript the host did not hand over is recorded as "unmeasured", never as zero.
  # It runs BEFORE the stop_hook_active exit (the reconcile turn after an audit block is real
  # use) and also when no task is bound (the lead closed it inside its last turn): then
  # `--to-last` attributes the tail to the task this chat last recorded under, or records
  # nothing when the chat has none.
  if [ -n "${SESSION_ID:-}" ]; then
    if [ -n "$current_task" ]; then
      led_args=(record "$current_task" --session "$SESSION_ID")
    else
      led_args=(record --to-last --session "$SESSION_ID")
    fi
    if [ -n "${TRANSCRIPT_PATH:-}" ] && [ -f "$TRANSCRIPT_PATH" ]; then
      led_args+=(--transcript "$TRANSCRIPT_PATH")
    else
      led_args+=(--unmeasured)
    fi
    (cd "$cwd" 2>/dev/null && python3 "$EAOS_BIN" ledger "${led_args[@]}" >/dev/null 2>&1) || true
  fi

  # v4 C-4 (advisory): record the lead's latest context size from the transcript the
  # host hands us. Measurement only — a hook cannot force a fresh context, so nothing
  # here blocks; the number shows up in `eaos status --packet` and `eaos ctx` says when
  # the ceiling is passed. Fail open on any parse problem.
  if [ -n "$current_task" ] && [ -n "${TRANSCRIPT_PATH:-}" ] && [ -f "$TRANSCRIPT_PATH" ]; then
    ctx_tokens="$(python3 - "$TRANSCRIPT_PATH" <<'PYCTX' 2>/dev/null
import json, sys
last = 0
for line in open(sys.argv[1], encoding="utf-8"):
    try:
        d = json.loads(line)
    except Exception:
        continue
    m = d.get("message") if isinstance(d.get("message"), dict) else None
    if d.get("type") == "assistant" and m and m.get("usage"):
        u = m["usage"]
        n = u.get("input_tokens", 0) + u.get("cache_read_input_tokens", 0) + u.get("cache_creation_input_tokens", 0)
        if n:
            last = n
print(last)
PYCTX
)"
    case "${ctx_tokens:-}" in
      ''|*[!0-9]*) ;;
      0) ;;
      *) (cd "$cwd" 2>/dev/null && python3 "$EAOS_BIN" ctx "$current_task" --tokens "$ctx_tokens" >/dev/null 2>&1) ;;
    esac
  fi

  # A locked goal with a step a lead can start now: this chat does not stop (G1). The runtime
  # decides and bounds it (once a session, twice a step), so it is asked before the
  # stop_hook_active exit: that flag alone would allow one continuation for a whole goal.
  # Only exit 1 that carries the marker blocks. An old runtime without the verb exits 2: ignored.
  goal_msg=""
  if [ -n "$current_task" ] && [ -n "${SESSION_ID:-}" ]; then
    hold_args=(goal hold "$current_task" --session "$SESSION_ID")
    # handed over but unreadable: still passed, so the runtime sees "could not look" and lets go
    if [ -n "${TRANSCRIPT_PATH:-}" ]; then
      hold_args+=(--transcript "$TRANSCRIPT_PATH")
    fi
    gout="$(cd "$cwd" 2>/dev/null && python3 "$EAOS_BIN" "${hold_args[@]}" 2>/dev/null)"
    grc=$?
    if [ "$grc" -eq 1 ]; then
      case "$gout" in *"GOAL NOT DONE"*) goal_msg="$gout" ;; esac
    fi
  fi

  if [ "${STOP_HOOK_ACTIVE:-false}" = "true" ] || [ -z "$current_task" ]; then
    if [ -n "$goal_msg" ]; then printf '%s\n' "$goal_msg" >&2; exit 2; fi
    exit 0  # prevent a block/retry loop
  fi

  out="$(cd "$cwd" 2>/dev/null && python3 "$EAOS_BIN" audit "$current_task" 2>&1)"
  rc=$?
  # rc 1 = the audit COMPLETED and found discrepancies. rc 4 = it could not take its
  # snapshot (lock held elsewhere) — an incomplete audit is not evidence of drift.
  if [ "$rc" -eq 1 ]; then
    {
      printf 'EAOS audit found bookkeeping drift on %s — reconcile before finishing:\n' \
             "$current_task"
      printf '%s\n' "$out"
      if [ -n "$goal_msg" ]; then printf '\n%s\n' "$goal_msg"; fi
    } >&2
    exit 2
  fi
  if [ -n "$goal_msg" ]; then printf '%s\n' "$goal_msg" >&2; exit 2; fi
  exit 0
  ;;
esac

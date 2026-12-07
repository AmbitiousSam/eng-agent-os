#!/usr/bin/env bash
# eaos-doctor.sh — verify EAOS v4 is installed and the current project is ready.
# Exit 0 = healthy, 1 = problems. Safe to run anytime.
set -uo pipefail

CLAUDE_DIR="${CLAUDE_HOME:-$HOME/.claude}"
EAOS_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
fail=0
pass() { printf "  \033[0;32m✓\033[0m %s\n" "$*"; }
bad()  { printf "  \033[0;31m✗\033[0m %s\n" "$*"; fail=1; }
note() { printf "  \033[0;33m!\033[0m %s\n" "$*"; }

echo "EAOS doctor (v4)"
echo "========================================"

echo "Installation (~/.claude):"
for f in commands/agentic-os.md eaos/routing.yaml eaos/bin/eaos eaos/bin/eaos-hook.sh eaos/bin/eaos_ledger.py eaos/bin/eaos_rules.py eaos/bin/eaos_reach.py eaos/bin/eaos_ask.py eaos/bin/eaos_roles.py eaos/bin/eaos_see.py eaos/bin/eaos_line.py eaos/bin/eaos_retro.py \
         agents/eaos-builder.md agents/eaos-reader.md agents/eaos-checker.md; do
  [ -e "$CLAUDE_DIR/$f" ] && pass "~/.claude/$f" || bad "~/.claude/$f missing — run ./setup.sh"
done
SKILL_MD="${AGENTS_SKILLS_HOME:-$HOME/.agents/skills}/agentic-os/SKILL.md"
[ -e "$SKILL_MD" ] && pass "global skill for Cursor / Codex ($SKILL_MD)" || bad "global skill missing — run ./setup.sh"
if python3 "$CLAUDE_DIR/eaos/bin/eaos" --help >/dev/null 2>&1; then pass "eaos CLI runs"; else bad "eaos CLI present but failed to run — run ./setup.sh"; fi
if python3 "$CLAUDE_DIR/eaos/bin/eaos" --help 2>/dev/null | grep -q "board"; then pass "eaos CLI is v4 (board/unit/check verbs)"; else bad "eaos CLI predates v4 — run ./setup.sh"; fi

# checklists derived from the repo so this list never drifts
need_cl="$(cd "$EAOS_DIR/eaos/checklists" 2>/dev/null && ls *.md 2>/dev/null | sed 's/\.md$//')"
if [ -z "$need_cl" ]; then bad "could not derive the checklist list from $EAOS_DIR/eaos/checklists — run the doctor from a full checkout"; else
  miss=""; n=0
  for c in $need_cl; do n=$((n + 1)); [ -e "$CLAUDE_DIR/eaos/checklists/$c.md" ] || miss="$miss $c"; done
  [ -z "$miss" ] && pass "all $n checklists installed" || bad "missing checklists:$miss — run ./setup.sh"
fi

# front door budget and model pin
if [ -e "$CLAUDE_DIR/commands/agentic-os.md" ]; then
  est=$(( $(wc -c < "$CLAUDE_DIR/commands/agentic-os.md") / 4 ))
  [ "$est" -le 2000 ] && pass "front door ~$est tokens (budget 2000)" || bad "front door ~$est tokens exceeds the 2000-token bootstrap budget"
  grep -q "^model:" "$CLAUDE_DIR/commands/agentic-os.md" && bad "front door pins a model — run ./setup.sh" || pass "front door pins no model"
fi

# models: each installed agent carries exactly the model line routing.yaml gives it
wrong=""
for a in eaos-builder eaos-reader eaos-checker; do
  want="$(python3 - "$EAOS_DIR/eaos/runtime" "$a" <<'PY' 2>/dev/null
import os, sys
sys.path.insert(0, sys.argv[1])
import eaos_roles as M
print(M.pin_for(M.read(os.path.join(sys.argv[1], "routing.yaml")), sys.argv[2]) or "")
PY
)"
  have="$(awk '/^model:/{print $2; exit}' "$CLAUDE_DIR/agents/$a.md" 2>/dev/null)"
  [ "$want" = "$have" ] || wrong="$wrong $a(has '${have:-none}', routing.yaml says '${want:-none}')"
done
[ -z "$wrong" ] && pass "agents run on the models routing.yaml names" || bad "agent model lines differ:$wrong — run ./setup.sh"

echo "Leftovers from earlier versions:"
left=0
n_agency="$(ls "$CLAUDE_DIR"/agents/agency-*.md 2>/dev/null | wc -l | tr -d ' ')"
[ "$n_agency" = 0 ] && pass "no agency-agents personas installed" || { bad "$n_agency agency-agents personas still installed (listed on every turn) — run ./setup.sh"; left=1; }
for a in architect developer verifier requirements-analyst security-reviewer; do
  [ -e "$CLAUDE_DIR/agents/$a.md" ] && { bad "v3 persona still installed: agents/$a.md — run ./setup.sh"; left=1; }
done
for f in eaos/protocol.md eaos/loop.md eaos/orchestrator.md eaos/playbooks; do
  [ -e "$CLAUDE_DIR/$f" ] && { bad "v3 file still installed: ~/.claude/$f — run ./setup.sh"; left=1; }
done
[ "$left" = 0 ] && pass "no v3 orchestration files remain"

echo "Hook accelerators (M-007, optional):"
if [ -f "$CLAUDE_DIR/settings.json" ] && grep -q "eaos-hook.sh" "$CLAUDE_DIR/settings.json" 2>/dev/null; then
  pass "hooks wired into settings.json — spawn/audit/context run without model cooperation"
  grep -q "eaos-hook.sh.* posttool" "$CLAUDE_DIR/settings.json" 2>/dev/null || \
    note "no PostToolUse entry — re-run ./runtime/install-eaos-hooks.sh so each session binds to ITS task"
else
  note "hooks not wired (optional) — opt in with: ./runtime/install-eaos-hooks.sh"
fi

echo "Project readiness (cwd):"
if git rev-parse --is-inside-work-tree >/dev/null 2>&1; then
  pass "inside a git repo ($(git rev-parse --show-toplevel 2>/dev/null)) — snapshots and check evidence work"
  if git check-ignore .eaos >/dev/null 2>&1; then pass ".eaos/ is gitignored"; else
    note ".eaos/ not gitignored — add '.eaos/' to .gitignore so runtime state isn't committed"; fi
else
  note "not a git repo — snapshots fall back to hashing the tree; check evidence still binds"
fi
synced="$(python3 - "$EAOS_DIR/eaos/runtime/eaos" "$PWD" <<'PY' 2>/dev/null
import sys
from importlib import machinery, util
loader = machinery.SourceFileLoader("eaos_runtime", sys.argv[1])
m = util.module_from_spec(util.spec_from_loader("eaos_runtime", loader))
loader.exec_module(m)
print(m.synced_folder(sys.argv[2]) or "")
PY
)"
if [ -n "$synced" ]; then
  note "project is inside $synced — sync makes conflict copies of .eaos/ and .git files (\"writer 2.json\", \".git/index 2\"); move it to an unsynced folder (e.g. ~/Code)"
else
  pass "project is not in a synced folder"
fi
# Host baseline: what a chat costs before any work, from the token ledger. It is the host's
# configuration (plugins, connectors, skill lists), not EAOS; the doctor only reports it.
if [ -f .eaos/ledger.jsonl ]; then
  hb="$(python3 - <<'PY' 2>/dev/null
import json
first = last = None
for line in open(".eaos/ledger.jsonl", encoding="utf-8"):
    try:
        d = json.loads(line)
    except ValueError:
        continue
    v = d.get("ctx_start") if isinstance(d, dict) else None
    if isinstance(d, dict) and d.get("agent") == "lead" and d.get("measured") \
            and isinstance(v, int) and not isinstance(v, bool) and v > 0:
        first = first or v
        last = v
if last:
    print(first, last)
PY
)"
  if [ -n "$hb" ]; then
    read -r hb_first hb_last <<<"$hb"
    case "$hb_first$hb_last" in *[!0-9]*|'') hb_first=""; hb_last="" ;; esac
    [ "${#hb_first}" -le 12 ] && [ "${#hb_last}" -le 12 ] || { hb_first=""; hb_last=""; }
    if [ -z "$hb_first" ] || [ -z "$hb_last" ]; then
      :   # not two plain numbers: say nothing rather than feed shell arithmetic
    elif [ "$hb_last" -gt $(( hb_first + hb_first / 10 )) ]; then
      note "host baseline grew: a chat now starts at ~$hb_last tokens (first measured ~$hb_first). That is host configuration (plugins, connectors), not EAOS."
    else
      pass "host baseline: a chat starts at ~$hb_last tokens before any work"
    fi
  fi
fi

echo "Repo self-check:"
if command -v python3 >/dev/null 2>&1; then
  if python3 "$EAOS_DIR/tests/validate-eaos.py" >/dev/null 2>&1; then pass "validate-eaos.py: repo internally consistent"; else
    bad "validate-eaos.py reported errors — run: python3 tests/validate-eaos.py"; fi
else
  note "python3 not found — skipping structural validation"
fi

echo "========================================"
if [ "$fail" = 0 ]; then echo -e "\033[0;32mHealthy.\033[0m  Try:  /agentic-os <task>"; else
  echo -e "\033[0;31mIssues found.\033[0m  Fix the ✗ items above (usually: ./setup.sh)."; fi
exit $fail

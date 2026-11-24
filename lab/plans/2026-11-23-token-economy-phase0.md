# Token Economy Phase 0 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Measure what a task costs under EAOS and under a bare host on three real tasks, so every later token-saving change can be judged against a quality floor.

**Architecture:** A stdlib module, `eaos/runtime/eaos_ledger.py`, reads host transcripts and appends to `.eaos/ledger.jsonl`. The Stop hook calls it through a new `eaos ledger record` verb. Lab scripts under `lab/floor/` build throwaway copies of synergina, launch headless runs, and measure tokens, touches and files missed with the same module. Nothing in phase 0 changes how a task runs.

**Tech Stack:** python3 stdlib, bash, Claude Code CLI 2.1.x in print mode (`claude -p`).

**Spec:** `lab/specs/2026-11-23-token-economy-design.md` (Parts 1 and 2, phase 0 row of "Build order").

---

## Rules for whoever executes this

1. Work on a branch `feat/token-economy-phase0` cut from `spec/token-economy`. Do not push.
2. Every commit message ends with the repo's usual trailer line (see `git log -3`).
3. The gate is `bash tests/run.sh`; it must end with `ALL GATES PASSED` before every commit in Parts A-B.
4. `/Users/sivakumar/Documents/westyre/synergina-app` is read-only. Only `git archive`, `git diff`,
   `git show`, `git rev-parse` and `cp` of its `.eaos/` are allowed there. Never check out, commit or
   stage anything in it.
5. Never print the contents of `~/.eaos-holdouts/**` into a lead context. Scripts and fresh units
   read those files; a lead only ever sees counts and hashes.
6. Do not run `./setup.sh`. The installed EAOS stays at v4.5.8 through all of phase 0: arm "eaos" of
   the baseline is defined as the released version. Installing the ledger is Siva's decision after
   Part D.
7. Part D spends real session limits and runs agents with permission prompts off inside throwaway
   copies. Do not start Part D until Siva has said yes to both in chat.

## Execution record: Parts A to C (2026-11-23)

Executed on branch `feat/token-economy-phase0`. Where the result differs from the task text
below, this record is right and the task text is history.

| Task | Result |
|---|---|
| 1 Probe | Ran twice. On CLI 2.1.112: no nested spawn, no SendMessage in print mode. On 2.1.323, after an update: nested spawn, hooks inside units, SendMessage, per-spawn model, `/agentic-os` in print mode and resume all work; a unit starts small only when tool-restricted (5.4k against 50k). Record: `lab/evals/results/2026-11-23-host-probe.md`. |
| 2 Fixture | As written. |
| 3-5 Ledger module | As written, then changed by three review passes (below). |
| 6-8 Verb, hook, installer | As written. `ledger show` now says "not exact" where the task text says "lower bound". |
| 9 Replay | As written; rerun after every ledger change. Views unchanged, totals as expected. |
| 10 Manifest and prompts | As written, except F1's prompt keeps run 14's "16": the base commit has exactly 16 findings. |
| 11 Base copies | All three prepared first time. Lint errors 86, type errors 0, tests 302 (F1, F2) and 309 (F3) passing. Reference files 12, 3, 23. 4.2 GB. |
| 12 Measure | As written. |
| 13 F1 grading | Fifth check corrected after a self-test: it counts lint errors outside the rule only. Unchanged base scores 4 of 5; a fix that adds `eslint-disable` is caught. |
| 14 Hidden scenarios | 8 for F2, 15 for F3, hashes in `lab/floor/holdout-hashes.txt`. |
| 15 Launcher | As written. Not yet run. |

**Ledger changes from review** (commits `fe34013`, `070cae4`, `6649709`). The module in the
repository is the reference, not the code in Tasks 3 to 5 below.

- A chat is identified by the id of its first model response. Resuming a chat writes a new
  session file that copies the old history; keyed by session, one real four-file chat would have
  counted 1,158 responses for 338. It now counts 337.
- A task's use is never negative. Where the ledger cannot know how a chat divides between tasks
  (a fork, a shrunken copy, an unreadable stretch on another task) the number is flagged, shown
  as "not exact".
- Malformed transcript or ledger lines never raise. A crash while reading is recorded as
  unmeasured.
- Tests: 54 for the module, where Task 5 expected 19.
- Limits left in place are listed in the module's docstring.

**Changes from the final review of the whole branch** (commits `3bdfb5f`, `701239b`, `d0d472d`,
`bdf3c5a`, `ffa5a13`):

- The Stop hook alone lost the last turn of every task, because closing a task drops the
  session's binding before the Stop. The runtime now leaves a marker when a close drops a
  binding; the next Stop with no bound task, or the start of the session's next task, attributes
  the chat's use to the marked task once. Attribution never comes from command text. The marker
  is best effort and expires after an hour.
- Inside a goal, use is recorded on the goal; an item shows no measurements of its own.
- The doctor accepts only plain numbers from the ledger.
- `grade_f1.sh` cannot pass on stale or missing tool output, and detects a suppressed rule by
  its effect (effective setting and hidden findings compared with the base copy).
- `measure.py` ties an opened path to the run directory by a string rule, so removed worktrees
  count and unrelated repositories do not; a failed turn is not a touch.
- `prepare.sh` builds in a temporary directory; `run.sh` picks the last turn by number.
- Tests at the end of Part C: runtime 216, hooks 120, validator 136, installer 33, ledger 54,
  measure 6. Gate passes. Replay on real state: views unchanged.

**Before Part D.** Two things changed since Part D was written:

1. The CLI was 2.1.112 with older models. It has since been updated to 2.1.323 and the probe
   rerun; Part D can run on it as written. The final review's fixes also changed what the Stop
   hook records (it now records at task close as well).
2. The CLI account is on Claude Pro. Six runs at about 40M tokens processed will not fit its
   limits. Part D needs to be cut down before it starts.

**Part D, as run (2026-11-23 and 24).** Cut to F1 and F2, both arms, on Siva's decision; F3 is
deferred to just before phase 1. Four runs, 4.8M tokens processed in total. Record:
`lab/evals/results/2026-11-floor-baseline.md`. Both arms passed every scenario on both tasks;
EAOS cost 2.16 times the bare host on F1 and 1.30 times on F2. During Part D the F1 grader was
changed once more, before the EAOS arm was graded, to leave `.eaos/` out of the work diff.

## What was verified while writing this plan (2026-11-23)

- Lead transcript: `~/.claude/projects/<slug>/<session-id>.jsonl`. Unit transcripts:
  `~/.claude/projects/<slug>/<session-id>/subagents/agent-<id>.jsonl`, each with
  `agent-<id>.meta.json` holding `agentType`, `description`, `toolUseId`, `spawnDepth`.
- Assistant entries carry `message.id`, `message.model`, `message.usage`. One response is written
  as several entries sharing `message.id`. Unit entries have `isSidechain: true`; lead entries
  `false`.
- The first real goal (synergina session `05025071-338d-417c-9d95-0ff1a5f3b9b5`): lead 66
  responses, context 75,914 at the start and 176,858 at the peak, 8,676,256 tokens processed; 13
  units (6 builders, 4 checkers, 3 readers), 189 responses, 6,933,228 tokens processed. A unit's
  first response had 9,288 tokens of context.
- Synergina reference commits: `7d625c7` (T-040 dashboard, 5 files, parent `09bfaa0`) and
  `5aa6b38` (T-042 follow-through, 77 files, parent `7d625c7`). The run 14 lint fix was never
  committed, so task F1 has no reference commit (see Task 10).
- `claude --help` (2.1.112) lists `-p`, `--output-format json`, `--session-id <uuid>`,
  `--permission-mode bypassPermissions`, `--model`.
- `lab/scripts/measure_session_context.py` crashes on v4 transcripts (it looks for the v3 command
  marker). It is not used by this plan.

## What was dry-run while writing this plan

The code of Tasks 2 to 8 was applied to a scratch copy of the repository at `13b05f2` and run:

- `tests/test_eaos_ledger.py`: 19 tests pass, including the numbers pinned to the real goal run.
- `tests/test_eaos.py`: 202 tests pass (195 before). `tests/test_eaos_hooks.sh`: 102 passed, 0
  failed (96 before). `tests/validate-eaos.py`: 136 passed, 0 errors.
- Task 9's replay printed exactly the expected block shown in that task.
- `lab/floor/measure.py` was run on the real goal session: 15,609,484 tokens, 23 reference files,
  1 missed.

Not run, because each spends a headless session or minutes of install: the host probe (Task 1),
`prepare.sh`, `run.sh` and `grade_f1.sh`. Those were syntax-checked only. Expect to adjust them
on first contact; the tasks say what to check.

## Left for later phases, on purpose

The spec's Part 2 describes more than phase 0 builds. These wait, each for a stated reason:

| Spec item | Waits for |
|---|---|
| A ledger line naming the EAOS unit id and its verdict | Phase 3 (earned tiers is its only reader). Phase 0 lines carry `tool_use_id` and `description`, which is what that join will need. |
| The remaining budget inside the runtime's step instruction | Phase 1, which adds the one-verb step that carries it. |
| What the runtime does when a task runs hot, and a binding ceiling | The baseline in Part D. A ceiling set by guess stalled run 17. |
| The one-line cost note in the human's report | Five recorded tasks per project, and the report-shape spec. |

## File structure

| File | Responsibility |
|---|---|
| `eaos/runtime/eaos_ledger.py` (create) | Read transcripts, write and read `.eaos/ledger.jsonl`. No CLI, no EAOS state. |
| `eaos/runtime/eaos` (modify) | `ledger record` and `ledger show` verbs that call the module. |
| `eaos/runtime/eaos-hook.sh` (modify) | Stop mode calls `ledger record`. |
| `tests/test_eaos_ledger.py` (create) | Unit tests for the module, including numbers pinned to a real run. |
| `tests/fixtures/ledger/goal-run/` (create) | Content-free copy of the real goal run's token accounting. |
| `lab/scripts/sanitize_transcript.py` (create) | Builds that fixture. |
| `tests/test_eaos.py`, `tests/test_eaos_hooks.sh` (modify) | Verb and hook tests. |
| `tests/run.sh`, `tests/validate-eaos.py`, `tests/test_setup_cleanup.sh`, `setup.sh`, `eaos/runtime/eaos-doctor.sh`, `eaos/runtime/routing.yaml`, `eaos/runtime/HOOKS.md` (modify) | The new file is installed, checked and documented. |
| `lab/scripts/host_probe.sh`, `lab/scripts/host_probe_report.py` (create) | Confirm the host facts the spec rests on. |
| `lab/floor/tasks.json`, `lab/floor/prompts/F{1,2,3}.md` (create) | The three-task set. |
| `lab/floor/prepare.sh` (create) | Build a pristine base copy of one task. |
| `lab/floor/run.sh` (create) | One headless turn of one run. |
| `lab/floor/measure.py`, `lab/floor/test_measure.py` (create) | Tokens, touches, files missed for one run. |
| `lab/floor/grade_f1.sh` (create) | Executable grading for the small-fix task. |
| `lab/floor/README.md` (create) | The reply policy and how the pieces fit. |
| `lab/evals/results/2026-11-23-host-probe.md`, `lab/evals/results/2026-11-floor-baseline.md` (create) | Results. |

---

# Part A: host probe

### Task 1: Probe the installed Claude Code

**Files:**
- Create: `lab/scripts/host_probe.sh`
- Create: `lab/scripts/host_probe_report.py`
- Create: `lab/evals/results/2026-11-23-host-probe.md`

- [ ] **Step 1: Write the probe launcher**

Create `lab/scripts/host_probe.sh`:

```bash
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
  --permission-mode bypassPermissions --output-format json > "$DIR/turn1.json" || true
claude -p "Reply with the single word RESUMED." --resume "$SID1" --model "$MODEL" \
  --permission-mode bypassPermissions --output-format json > "$DIR/turn2.json" || true
claude -p "/agentic-os Reply with the single word READY and do nothing else. Toy stakes." \
  --session-id "$SID2" --model "$MODEL" \
  --permission-mode bypassPermissions --output-format json > "$DIR/turn3.json" || true

echo "probe dir: $DIR"
echo "session 1: $SID1"
echo "session 2: $SID2"
echo "next:      python3 lab/scripts/host_probe_report.py $DIR $SID1 $SID2"
```

- [ ] **Step 2: Write the report script**

Create `lab/scripts/host_probe_report.py`:

```python
#!/usr/bin/env python3
"""Read the two probe sessions and print one line per host fact.

Usage: host_probe_report.py <probe-dir> <session-1> <session-2>
Prints token counts, model ids, tool names and the probe's own fixed words. No other content.
"""
import glob
import json
import os
import subprocess
import sys


def entries(path):
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            try:
                d = json.loads(line)
            except ValueError:
                continue
            if isinstance(d, dict):
                yield d


def transcript(session):
    base = os.environ.get("CLAUDE_CONFIG_DIR") or os.path.expanduser("~/.claude")
    hits = glob.glob(os.path.join(base, "projects", "*", session + ".jsonl"))
    return hits[0] if hits else None


def first_context(path):
    for d in entries(path):
        m = d.get("message") if isinstance(d.get("message"), dict) else None
        if d.get("type") == "assistant" and m and isinstance(m.get("usage"), dict):
            u = m["usage"]
            n = (u.get("input_tokens") or 0) + (u.get("cache_read_input_tokens") or 0) \
                + (u.get("cache_creation_input_tokens") or 0)
            if n:
                return n, m.get("model")
    return 0, None


def result_text(path):
    try:
        with open(path, encoding="utf-8") as f:
            return str(json.load(f).get("result", ""))
    except (OSError, ValueError):
        return ""


def main(probe_dir, sid1, sid2):
    t1 = transcript(sid1)
    if not t1:
        sys.exit(f"no transcript for session {sid1}: the headless run did not start")
    lead_ctx, lead_model = first_context(t1)
    unit_files = sorted(glob.glob(os.path.join(os.path.splitext(t1)[0], "**", "agent-*.jsonl"),
                                  recursive=True))
    units = []
    for p in unit_files:
        meta = {}
        try:
            with open(p[:-len(".jsonl")] + ".meta.json", encoding="utf-8") as f:
                meta = json.load(f)
        except (OSError, ValueError):
            pass
        ctx, model = first_context(p)
        units.append({"path": os.path.relpath(p, os.path.dirname(t1)), "depth": meta.get("spawnDepth"),
                      "type": meta.get("agentType"), "model": model, "ctx_start": ctx})
    tools, agent_result_keys = set(), set()
    for d in entries(t1):
        m = d.get("message") if isinstance(d.get("message"), dict) else {}
        for block in m.get("content") if isinstance(m.get("content"), list) else []:
            if isinstance(block, dict) and block.get("type") == "tool_use":
                tools.add(block.get("name"))
        r = d.get("toolUseResult")
        if isinstance(r, dict) and "agentId" in r:
            agent_result_keys |= set(r)
    status = subprocess.run([sys.executable, os.path.expanduser("~/.claude/eaos/bin/eaos"), "status"],
                            cwd=probe_dir, capture_output=True, text=True).stdout
    spawns = next((ln for ln in status.splitlines() if ln.startswith("Spawns:")), "Spawns: (no task)")
    out1 = result_text(os.path.join(probe_dir, "turn1.json"))
    out2 = result_text(os.path.join(probe_dir, "turn2.json"))
    t2 = transcript(sid2)
    expanded = bool(t2) and any(
        "# EAOS" in json.dumps((d.get("message") or {}).get("content", ""))
        for d in entries(t2) if d.get("type") == "user")

    print(f"P1 nested spawn       : units={len(units)} depths={[u['depth'] for u in units]} "
          f"-> {'YES' if any((u['depth'] or 0) >= 2 for u in units) else 'NO'}")
    print(f"P2 hooks inside units : {spawns}  (2 = hooks fire for the nested spawn, 1 = only the main chat's)")
    print(f"P3 per-spawn model    : lead={lead_model} units={[u['model'] for u in units]}")
    print(f"P4 continue a unit    : SendMessage used={'SendMessage' in tools}; "
          f"FOLLOWUP line={[ln for ln in out1.splitlines() if ln.startswith('FOLLOWUP=')]}")
    print(f"P5 starting context   : lead={lead_ctx} units={[u['ctx_start'] for u in units]}")
    print(f"P6 Agent result fields: {sorted(agent_result_keys)}")
    print(f"P7 slash command in -p: front door expanded={expanded}")
    try:
        with open(os.path.join(probe_dir, "turn2.json"), encoding="utf-8") as f:
            resumed_sid = json.load(f).get("session_id")
    except (OSError, ValueError):
        resumed_sid = None
    print(f"P8 resume in -p       : second turn said RESUMED={'RESUMED' in out2}; "
          f"kept the session id={resumed_sid == sid1}")
    print(f"unit transcript paths : {[u['path'] for u in units]}")
    print(f"result.json keys      : {sorted(json.load(open(os.path.join(probe_dir, 'turn1.json'))).keys())}")


if __name__ == "__main__":
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    main(*sys.argv[1:])
```

- [ ] **Step 3: Syntax-check both**

Run: `bash -n lab/scripts/host_probe.sh && python3 -m py_compile lab/scripts/host_probe_report.py && echo OK`
Expected: `OK`

- [ ] **Step 4: Run the probe**

Run: `bash lab/scripts/host_probe.sh sonnet`
Expected: three lines naming the probe dir and two session ids, then the `next:` command. It takes one to three minutes.

Then run the printed `next:` command.
Expected: ten lines, `P1` to `P8` plus two path lines.

- [ ] **Step 5: Record the result**

Create `lab/evals/results/2026-11-23-host-probe.md` with the report's ten lines pasted under this header, and fill the table from them:

```markdown
# Host probe: Claude Code facts behind the token-economy spec

Run on <date> with `claude --version` = <version>, model alias `sonnet`.
Script: `lab/scripts/host_probe.sh`. Raw report below the table.

| # | Fact | Result | What it decides |
|---|---|---|---|
| P1 | A unit can start its own unit | YES / NO | NO means no foreman on Claude Code (spec Part 3 falls back to the lead loop) |
| P2 | Hooks fire for spawns made inside a unit | 2 / 1 | 1 means the spawn budget is blind inside a foreman; the ledger is unaffected because it reads transcripts |
| P3 | Model can be chosen per spawn | unit model ids | Needed by earned tiers (phase 3) |
| P4 | The main chat can continue a unit | True / False | Needed for a foreman that pauses for a human decision |
| P5 | A unit starts with a smaller context | lead vs unit numbers | The foreman's whole saving |
| P6 | Agent tool result carries a token total | field names | If absent, unit totals come from unit transcripts only (already the plan) |
| P7 | `/agentic-os` expands in print mode | True / False | False means the eaos arm of the baseline cannot be launched headless; stop and tell Siva |
| P8 | A print-mode session can be resumed | True / False | False means replies in Part D need another route; stop and tell Siva |
```

- [ ] **Step 6: Apply the stop rules**

- P7 False or P8 False: stop after committing. Part D cannot run as written. Report to Siva.
- "unit transcript paths" shows a nested unit outside `<session>/subagents/`: note the real path in the results file. Task 4's recursive glob already covers any depth below `<session>/`.
- Anything else: continue.

- [ ] **Step 7: Commit**

```bash
git add lab/scripts/host_probe.sh lab/scripts/host_probe_report.py lab/evals/results/2026-11-23-host-probe.md
git commit -m "lab: host probe for the token-economy spec, with the result on this machine"
```

---

# Part B: the token ledger

### Task 2: A content-free fixture from the real goal run

**Files:**
- Create: `lab/scripts/sanitize_transcript.py`
- Create: `tests/fixtures/ledger/goal-run/` (generated)

- [ ] **Step 1: Write the sanitizer**

Create `lab/scripts/sanitize_transcript.py`:

```python
#!/usr/bin/env python3
"""Copy a Claude Code session's token accounting into a content-free fixture.

Keeps, for assistant entries only: type, isSidechain, timestamp, uuid, message.id, message.model
and the four usage counters. Keeps agentType and spawnDepth from each unit's meta file. Drops
every prompt, reply, tool call and tool result.

Usage: sanitize_transcript.py <session.jsonl> <out-dir>
"""
import glob
import json
import os
import sys

USAGE_KEYS = ("input_tokens", "output_tokens", "cache_read_input_tokens",
              "cache_creation_input_tokens")


def clean(src, dst):
    n = 0
    with open(src, encoding="utf-8", errors="replace") as f, \
            open(dst, "w", encoding="utf-8") as out:
        for line in f:
            try:
                d = json.loads(line)
            except ValueError:
                continue
            if not isinstance(d, dict) or d.get("type") != "assistant":
                continue
            m = d.get("message")
            if not isinstance(m, dict) or not isinstance(m.get("usage"), dict):
                continue
            keep = {"type": "assistant", "isSidechain": bool(d.get("isSidechain")),
                    "timestamp": d.get("timestamp"), "uuid": d.get("uuid"),
                    "message": {"id": m.get("id"), "model": m.get("model"),
                                "usage": {k: m["usage"].get(k) or 0 for k in USAGE_KEYS}}}
            out.write(json.dumps(keep, sort_keys=True) + "\n")
            n += 1
    return n


def main(src, out_dir):
    units_out = os.path.join(out_dir, "session", "subagents")
    os.makedirs(units_out, exist_ok=True)
    print("lead entries:", clean(src, os.path.join(out_dir, "session.jsonl")))
    units = sorted(glob.glob(os.path.join(os.path.splitext(src)[0], "subagents", "agent-*.jsonl")))
    for i, p in enumerate(units):
        name = f"agent-u{i:02d}"
        n = clean(p, os.path.join(units_out, name + ".jsonl"))
        meta = {}
        try:
            with open(p[:-len(".jsonl")] + ".meta.json", encoding="utf-8") as f:
                meta = json.load(f)
        except (OSError, ValueError):
            pass
        with open(os.path.join(units_out, name + ".meta.json"), "w", encoding="utf-8") as f:
            json.dump({"agentType": meta.get("agentType"), "spawnDepth": meta.get("spawnDepth")}, f)
        print(name, "entries:", n)


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2])
```

- [ ] **Step 2: Build the fixture**

Run:
```bash
python3 lab/scripts/sanitize_transcript.py \
  ~/.claude/projects/-Users-sivakumar-Documents-westyre-synergina-app/05025071-338d-417c-9d95-0ff1a5f3b9b5.jsonl \
  tests/fixtures/ledger/goal-run
```
Expected: `lead entries: 108`, then thirteen lines `agent-u00 entries: ...` to `agent-u12 entries: ...`.

If the source transcript no longer exists, stop and tell Siva: the pinned test in Task 4 cannot be built without it.

- [ ] **Step 3: Prove the fixture holds no conversation content**

Run: `grep -r -l -E '"(text|content|input|prompt|description|thinking)"' tests/fixtures/ledger/goal-run | wc -l; du -sh tests/fixtures/ledger/goal-run`
Expected: `0`, and a size under 300K.

- [ ] **Step 4: Commit**

```bash
git add lab/scripts/sanitize_transcript.py tests/fixtures/ledger/goal-run
git commit -m "test: content-free token accounting of the first real goal, as a ledger fixture"
```

### Task 3: `summarize` — one transcript to one token summary

**Files:**
- Create: `eaos/runtime/eaos_ledger.py`
- Create: `tests/test_eaos_ledger.py`

- [ ] **Step 1: Write the failing tests**

Create `tests/test_eaos_ledger.py`:

```python
#!/usr/bin/env python3
"""test_eaos_ledger.py — unit tests for eaos/runtime/eaos_ledger.py (token ledger, measure only)."""
import importlib.util
import json
import os
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_spec = importlib.util.spec_from_file_location(
    "eaos_ledger", os.path.join(ROOT, "eaos", "runtime", "eaos_ledger.py"))
L = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(L)
FIXTURE = os.path.join(ROOT, "tests", "fixtures", "ledger", "goal-run", "session.jsonl")


def entry(mid, inp=0, out=0, cr=0, cc=0, model="claude-sonnet-5", side=False,
          ts="2026-01-01T00:00:00Z"):
    return {"type": "assistant", "isSidechain": side, "timestamp": ts,
            "message": {"id": mid, "model": model,
                        "usage": {"input_tokens": inp, "output_tokens": out,
                                  "cache_read_input_tokens": cr,
                                  "cache_creation_input_tokens": cc}}}


def write(path, entries):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        for e in entries:
            f.write((e if isinstance(e, str) else json.dumps(e)) + "\n")


class LedgerCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = self.tmp.name
        self.main = os.path.join(self.d, "s1.jsonl")
        self.ledger = os.path.join(self.d, "ledger.jsonl")

    def tearDown(self):
        self.tmp.cleanup()


class TestSummarize(LedgerCase):
    def test_a_response_written_as_several_entries_counts_once(self):
        write(self.main, [entry("m1", inp=10, out=5, cr=100, cc=5),
                          entry("m1", inp=10, out=50, cr=100, cc=5)])
        s = L.summarize(self.main)
        self.assertEqual((s["responses"], s["in"], s["out"]), (1, 10, 50))

    def test_context_at_start_and_peak(self):
        write(self.main, [entry("m1", inp=10, cr=100, cc=5),
                          entry("m2", inp=20, cr=170000, cc=80),
                          entry("m3", inp=5, cr=900, cc=0)])
        s = L.summarize(self.main)
        self.assertEqual((s["ctx_start"], s["ctx_peak"]), (115, 170100))

    def test_total_is_the_sum_of_the_four_counters(self):
        write(self.main, [entry("m1", inp=1, out=2, cr=3, cc=4), entry("m2", inp=10, out=20, cr=30, cc=40)])
        s = L.summarize(self.main)
        self.assertEqual((s["in"], s["out"], s["cache_read"], s["cache_create"], s["total"]),
                         (11, 22, 33, 44, 110))

    def test_broken_lines_other_entries_and_synthetic_models_are_ignored(self):
        write(self.main, ["not json", {"type": "user", "message": {"content": "hi"}},
                          entry("m0", inp=999, model="<synthetic>"),
                          entry("m1", inp=7, out=1)])
        s = L.summarize(self.main)
        self.assertEqual((s["responses"], s["in"], s["model"]), (1, 7, "claude-sonnet-5"))

    def test_a_lead_transcript_skips_sidechain_entries_and_a_unit_transcript_keeps_them(self):
        write(self.main, [entry("m1", inp=1), entry("u1", inp=100, side=True)])
        self.assertEqual(L.summarize(self.main)["in"], 1)
        self.assertEqual(L.summarize(self.main, unit=True)["in"], 101)

    def test_no_model_response_is_none_not_zero(self):
        write(self.main, [{"type": "user", "message": {"content": "hi"}}])
        self.assertIsNone(L.summarize(self.main))

    def test_role_names(self):
        self.assertEqual([L.role_of(a) for a in ("eaos-builder", "eaos-reader", "eaos-checker",
                                                  "eaos-foreman", "Explore", None)],
                         ["builder", "reader", "checker", "foreman", "Explore", "unit"])


if __name__ == "__main__":
    unittest.main()
```

- [ ] **Step 2: Run the tests and see them fail**

Run: `python3 tests/test_eaos_ledger.py 2>&1 | tail -3`
Expected: a `FileNotFoundError` naming `eaos/runtime/eaos_ledger.py`.

- [ ] **Step 3: Write the module with `role_of` and `summarize`**

Create `eaos/runtime/eaos_ledger.py`:

```python
#!/usr/bin/env python3
"""eaos_ledger — the token ledger (measure only).

Reads host transcripts and keeps .eaos/ledger.jsonl. Internal: the runtime, the agents and the
lab scripts read it; the human never does. It never blocks anything and never changes task
state. stdlib only.

Transcript layout this relies on (Claude Code, checked on a real session 2026-11-23):
  lead   <projects>/<slug>/<session-id>.jsonl
  units  <projects>/<slug>/<session-id>/subagents/agent-<id>.jsonl, with agent-<id>.meta.json
         beside it ({"agentType", "description", "toolUseId", "spawnDepth"})
An assistant entry carries message.id, message.model and message.usage. One response is written
as several entries that share message.id, so entries are grouped by it and the largest value of
each counter is taken.
"""
import glob
import json
import os

ROLES = {"eaos-builder": "builder", "eaos-reader": "reader", "eaos-checker": "checker",
         "eaos-foreman": "foreman"}
FIELDS = ("in", "out", "cache_read", "cache_create")
COUNTED = FIELDS + ("responses",)
_USAGE = (("in", "input_tokens"), ("out", "output_tokens"),
          ("cache_read", "cache_read_input_tokens"),
          ("cache_create", "cache_creation_input_tokens"))


def role_of(agent_type):
    return ROLES.get(agent_type or "", agent_type or "unit")


def summarize(path, unit=False):
    """Token summary of one transcript, or None when it holds no model response.

    A lead transcript (unit=False) skips sidechain entries; a unit transcript keeps them.
    """
    by_id, order = {}, []
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            try:
                d = json.loads(line)
            except ValueError:
                continue
            if not isinstance(d, dict) or d.get("type") != "assistant":
                continue
            if not unit and d.get("isSidechain"):
                continue
            m = d.get("message")
            if not isinstance(m, dict) or not isinstance(m.get("usage"), dict):
                continue
            if m.get("model") == "<synthetic>":
                continue
            rid = m.get("id") or d.get("uuid")
            if rid is None:
                continue
            cur = {k: int(m["usage"].get(src) or 0) for k, src in _USAGE}
            row = by_id.get(rid)
            if row is None:
                by_id[rid] = dict(cur, model=m.get("model") or "?", at=d.get("timestamp") or "")
                order.append(rid)
            else:
                for k in FIELDS:
                    row[k] = max(row[k], cur[k])
    if not order:
        return None
    rows = [by_id[i] for i in order]
    ctx = [r["in"] + r["cache_read"] + r["cache_create"] for r in rows]
    models = {}
    for r in rows:
        models[r["model"]] = models.get(r["model"], 0) + 1
    out = {k: sum(r[k] for r in rows) for k in FIELDS}
    out["total"] = sum(out[k] for k in FIELDS)
    out.update(responses=len(rows), ctx_start=ctx[0], ctx_peak=max(ctx),
               model=max(sorted(models), key=models.get),
               first_at=rows[0]["at"], last_at=rows[-1]["at"])
    return out
```

- [ ] **Step 4: Run the tests and see them pass**

Run: `python3 tests/test_eaos_ledger.py 2>&1 | tail -3`
Expected: `Ran 7 tests` and `OK`.

- [ ] **Step 5: Commit**

```bash
git add eaos/runtime/eaos_ledger.py tests/test_eaos_ledger.py
git commit -m "feat(ledger): summarize one transcript into token counts"
```

### Task 4: `collect` — one session to a lead record plus unit records

**Files:**
- Modify: `eaos/runtime/eaos_ledger.py` (append)
- Modify: `tests/test_eaos_ledger.py` (add two classes above the `if __name__` line)

- [ ] **Step 1: Write the failing tests**

Add to `tests/test_eaos_ledger.py`, above `if __name__ == "__main__":`:

```python
class TestCollect(LedgerCase):
    def unit(self, name, entries, meta=None, sub="s1/subagents"):
        p = os.path.join(self.d, sub, name + ".jsonl")
        write(p, entries)
        if meta is not None:
            with open(p[:-len(".jsonl")] + ".meta.json", "w", encoding="utf-8") as f:
                json.dump(meta, f)

    def test_lead_first_then_units_with_their_roles(self):
        write(self.main, [entry("m1", inp=5)])
        self.unit("agent-a1", [entry("u1", inp=7, side=True)],
                  {"agentType": "eaos-checker", "spawnDepth": 1, "toolUseId": "toolu_1",
                   "description": "Check"})
        self.unit("agent-b2", [entry("u2", inp=9, side=True)])
        recs = L.collect(self.main)
        self.assertEqual([(r["agent"], r["role"], r["in"]) for r in recs],
                         [("lead", "lead", 5), ("a1", "checker", 7), ("b2", "unit", 9)])
        self.assertEqual((recs[1]["depth"], recs[1]["tool_use_id"]), (1, "toolu_1"))

    def test_a_unit_started_by_a_unit_is_found(self):
        write(self.main, [entry("m1", inp=5)])
        self.unit("agent-c3", [entry("u3", inp=2, side=True)],
                  {"agentType": "eaos-reader", "spawnDepth": 2},
                  sub="s1/subagents/agent-a1/subagents")
        self.assertEqual([(r["agent"], r.get("depth")) for r in L.collect(self.main)],
                         [("lead", None), ("c3", 2)])

    def test_a_unit_with_no_model_response_is_left_out(self):
        write(self.main, [entry("m1", inp=5)])
        self.unit("agent-a1", [{"type": "user", "isSidechain": True}])
        self.assertEqual(len(L.collect(self.main)), 1)

    def test_a_missing_lead_transcript_gives_no_records(self):
        self.assertEqual(L.collect(os.path.join(self.d, "gone.jsonl")), [])


class TestRealRun(unittest.TestCase):
    """The first real goal (synergina session 05025071, 2026-09-19). These numbers were computed
    from the raw transcripts on 2026-11-23, before this module existed."""

    def test_goal_run_numbers(self):
        recs = L.collect(FIXTURE)
        lead, units = recs[0], recs[1:]
        self.assertEqual((lead["agent"], lead["responses"], lead["ctx_start"], lead["ctx_peak"]),
                         ("lead", 66, 75914, 176858))
        self.assertEqual((lead["in"], lead["out"], lead["cache_read"], lead["cache_create"]),
                         (136, 40865, 8381154, 254101))
        self.assertEqual(lead["total"], 8676256)
        self.assertEqual(len(units), 13)
        roles = {}
        for u in units:
            roles[u["role"]] = roles.get(u["role"], 0) + 1
        self.assertEqual(roles, {"builder": 6, "checker": 4, "reader": 3})
        self.assertEqual(sum(u["responses"] for u in units), 189)
        self.assertEqual((sum(u["in"] for u in units), sum(u["out"] for u in units)), (380, 175613))
        self.assertEqual((sum(u["cache_read"] for u in units),
                          sum(u["cache_create"] for u in units)), (6170554, 586681))
        self.assertEqual(sum(u["total"] for u in units), 6933228)
```

- [ ] **Step 2: Run the tests and see them fail**

Run: `python3 tests/test_eaos_ledger.py 2>&1 | tail -3`
Expected: `AttributeError: module 'eaos_ledger' has no attribute 'collect'` and `FAILED (errors=5)`.

- [ ] **Step 3: Implement `collect`**

Append to `eaos/runtime/eaos_ledger.py`:

```python


def units_dir(main_transcript):
    """The directory the host keeps a session's unit transcripts under."""
    return os.path.splitext(main_transcript)[0]


def collect(main_transcript):
    """Records for one session: the lead first, then every unit found below it, at any depth."""
    recs = []
    if os.path.isfile(main_transcript):
        lead = summarize(main_transcript)
        if lead:
            recs.append(dict(lead, agent="lead", role="lead"))
    pattern = os.path.join(units_dir(main_transcript), "**", "agent-*.jsonl")
    for p in sorted(glob.glob(pattern, recursive=True)):
        s = summarize(p, unit=True)
        if not s:
            continue
        meta = {}
        try:
            with open(p[:-len(".jsonl")] + ".meta.json", encoding="utf-8") as f:
                meta = json.load(f)
        except (OSError, ValueError):
            pass
        if not isinstance(meta, dict):
            meta = {}
        recs.append(dict(s, agent=os.path.basename(p)[len("agent-"):-len(".jsonl")],
                         role=role_of(meta.get("agentType")), agent_type=meta.get("agentType"),
                         description=meta.get("description"),
                         tool_use_id=meta.get("toolUseId"), depth=meta.get("spawnDepth")))
    return recs
```

- [ ] **Step 4: Run the tests and see them pass**

Run: `python3 tests/test_eaos_ledger.py 2>&1 | tail -3`
Expected: `Ran 12 tests` and `OK`.

If `test_goal_run_numbers` fails while the four `TestCollect` tests pass, the module is wrong, not the pinned numbers: they came from an independent read of the same transcripts. Fix the module.

- [ ] **Step 5: Commit**

```bash
git add eaos/runtime/eaos_ledger.py tests/test_eaos_ledger.py
git commit -m "feat(ledger): collect a session's lead and unit records; pinned to the first real goal"
```

### Task 5: The ledger file — append, read, split by task

**Files:**
- Modify: `eaos/runtime/eaos_ledger.py` (append)
- Modify: `tests/test_eaos_ledger.py` (add one class above the `if __name__` line)

Rules this task implements:

- A line is the cumulative count for one agent in one chat at the time of writing.
- A line is written only when that agent's numbers changed, so a finished unit is written once.
- When a chat moves from task A to task B, B's lines carry `base`: the chat's cumulative count
  when it left A. A task's use is `count - base`.
- A chat whose transcript could not be read gets one `measured: false` line. A later good read of
  the same chat clears the flag, because a transcript read is cumulative.

Known limit, accepted: a chat that goes A, then B, then back to A counts only its latest stretch on A.

- [ ] **Step 1: Write the failing tests**

Add to `tests/test_eaos_ledger.py`, above `if __name__ == "__main__":`:

```python
class TestLedgerFile(LedgerCase):
    def unit(self, name, entries, agent_type):
        p = os.path.join(self.d, "s1", "subagents", name + ".jsonl")
        write(p, entries)
        with open(p[:-len(".jsonl")] + ".meta.json", "w", encoding="utf-8") as f:
            json.dump({"agentType": agent_type, "spawnDepth": 1}, f)

    def put(self, task):
        return L.append(self.ledger, L.collect(self.main), task, "s1", now="2026-01-01T00:00:00")

    def totals(self, task):
        return L.task_totals(L.read_lines(self.ledger), task)

    def test_one_line_per_record_then_nothing_until_the_numbers_change(self):
        write(self.main, [entry("m1", inp=5, out=1)])
        self.unit("agent-a1", [entry("u1", inp=7, side=True)], "eaos-builder")
        self.assertEqual(self.put("T-001"), 2)
        self.assertEqual(self.put("T-001"), 0)
        write(self.main, [entry("m1", inp=5, out=1), entry("m2", inp=6, out=2)])
        self.assertEqual(self.put("T-001"), 1)
        t = self.totals("T-001")
        self.assertEqual((t["lead"]["responses"], t["lead"]["in"], t["units"]["in"], t["records"]),
                         (2, 11, 7, 2))

    def test_a_chat_that_moves_to_a_second_task_is_split_between_them(self):
        write(self.main, [entry("m1", inp=100, out=10)])
        self.put("T-001")
        write(self.main, [entry("m1", inp=100, out=10), entry("m2", inp=30, out=3)])
        self.put("T-002")
        write(self.main, [entry("m1", inp=100, out=10), entry("m2", inp=30, out=3),
                          entry("m3", inp=4, out=1)])
        self.put("T-002")
        self.assertEqual(self.totals("T-001")["lead"]["in"], 100)
        self.assertEqual((self.totals("T-002")["lead"]["in"], self.totals("T-002")["lead"]["responses"]),
                         (34, 2))

    def test_a_finished_unit_stays_with_the_task_it_ran_under(self):
        write(self.main, [entry("m1", inp=1)])
        self.unit("agent-a1", [entry("u1", inp=7, side=True)], "eaos-builder")
        self.put("T-001")
        write(self.main, [entry("m1", inp=1), entry("m2", inp=1)])
        self.put("T-002")
        self.assertEqual((self.totals("T-001")["units"]["in"], self.totals("T-002")["units"]["in"]),
                         (7, 0))

    def test_totals_by_role_and_overall(self):
        write(self.main, [entry("m1", inp=1, out=2, cr=3, cc=4)])
        self.unit("agent-a1", [entry("u1", inp=10, side=True)], "eaos-builder")
        self.unit("agent-b2", [entry("u2", out=20, side=True)], "eaos-checker")
        self.put("T-001")
        t = self.totals("T-001")
        self.assertEqual((t["by_role"]["lead"]["cache_read"], t["by_role"]["builder"]["in"],
                          t["by_role"]["checker"]["out"]), (3, 10, 20))
        self.assertEqual((t["total"], t["units"]["responses"], t["unmeasured"]), (40, 2, False))

    def test_unmeasured_is_written_once_and_marks_the_total_as_a_lower_bound(self):
        self.assertEqual(L.append_unmeasured(self.ledger, "T-001", "s1"), 1)
        self.assertEqual(L.append_unmeasured(self.ledger, "T-001", "s1"), 0)
        t = self.totals("T-001")
        self.assertEqual((t["unmeasured"], t["records"], t["total"]), (True, 0, 0))

    def test_a_later_good_read_of_the_same_chat_clears_unmeasured(self):
        L.append_unmeasured(self.ledger, "T-001", "s1")
        write(self.main, [entry("m1", inp=5)])
        self.put("T-001")
        t = self.totals("T-001")
        self.assertEqual((t["unmeasured"], t["lead"]["in"]), (False, 5))

    def test_a_missing_or_damaged_ledger_reads_as_empty(self):
        self.assertEqual(L.read_lines(self.ledger), [])
        with open(self.ledger, "w", encoding="utf-8") as f:
            f.write("not json\n[1, 2]\n")
        self.assertEqual(L.read_lines(self.ledger), [])
        self.assertEqual(self.totals("T-001")["total"], 0)
```

- [ ] **Step 2: Run the tests and see them fail**

Run: `python3 tests/test_eaos_ledger.py 2>&1 | tail -3`
Expected: `AttributeError` for `append`, `append_unmeasured` or `read_lines`, and `FAILED (errors=7)`.

- [ ] **Step 3: Implement the ledger file functions**

Append to `eaos/runtime/eaos_ledger.py`:

```python


def read_lines(ledger_path):
    """Every well-formed line of the ledger, in order. A missing file is an empty ledger."""
    rows = []
    try:
        with open(ledger_path, encoding="utf-8") as f:
            for line in f:
                try:
                    d = json.loads(line)
                except ValueError:
                    continue
                if isinstance(d, dict):
                    rows.append(d)
    except OSError:
        pass
    return rows


def _write(ledger_path, lines):
    if not lines:
        return 0
    with open(ledger_path, "a", encoding="utf-8") as f:
        for line in lines:
            f.write(json.dumps(line, sort_keys=True) + "\n")
    return len(lines)


def append(ledger_path, records, task, session, host="claude-code", now=""):
    """Append one line per record whose numbers changed since this chat's last line for that
    agent. Returns the number of lines written."""
    last = {}
    for row in read_lines(ledger_path):
        if row.get("session") == session and row.get("measured"):
            last[row.get("agent")] = row
    lines = []
    for rec in records:
        prev = last.get(rec["agent"])
        if prev and all(prev.get(k) == rec.get(k) for k in COUNTED):
            continue
        line = dict(rec, task=task, session=session, host=host, measured=True, at=now)
        if prev:
            base = prev.get("base") if prev.get("task") == task \
                else {k: int(prev.get(k) or 0) for k in COUNTED}
            if base:
                line["base"] = base
        lines.append(line)
    return _write(ledger_path, lines)


def append_unmeasured(ledger_path, task, session, host="claude-code", now=""):
    """Record that this chat's transcript could not be read. Written once per stretch."""
    mine = [r for r in read_lines(ledger_path)
            if r.get("session") == session and r.get("agent") == "lead"]
    if mine and not mine[-1].get("measured") and mine[-1].get("task") == task:
        return 0
    return _write(ledger_path, [{"task": task, "session": session, "agent": "lead",
                                 "role": "lead", "host": host, "measured": False, "at": now}])


def usage(row):
    """What one line adds to its task: its count minus what the chat had used before the task."""
    base = row.get("base") or {}
    return {k: int(row.get(k) or 0) - int(base.get(k) or 0) for k in COUNTED}


def task_totals(rows, task):
    """Token use of one task, from ledger lines: lead, units, by role, and whether any chat that
    worked it is still unread (then the total is a lower bound)."""
    last, lead_read = {}, {}
    for r in rows:
        if r.get("task") != task:
            continue
        if r.get("agent") == "lead":
            lead_read[r.get("session")] = bool(r.get("measured"))
        if r.get("measured"):
            last[(r.get("session"), r.get("agent"))] = r

    def zero():
        return {k: 0 for k in COUNTED}

    lead, units, by_role = zero(), zero(), {}
    for r in last.values():
        u = usage(r)
        side = lead if r.get("agent") == "lead" else units
        role = by_role.setdefault(r.get("role") or "unit", zero())
        for k in COUNTED:
            side[k] += u[k]
            role[k] += u[k]
    total = sum(lead[k] + units[k] for k in FIELDS)
    return {"task": task, "lead": lead, "units": units, "by_role": by_role, "total": total,
            "records": len(last), "unmeasured": not all(lead_read.values())}
```

- [ ] **Step 4: Run the tests and see them pass**

Run: `python3 tests/test_eaos_ledger.py 2>&1 | tail -3`
Expected: `Ran 19 tests` and `OK`.

- [ ] **Step 5: Commit**

```bash
git add eaos/runtime/eaos_ledger.py tests/test_eaos_ledger.py
git commit -m "feat(ledger): append-only ledger file, split by task, unmeasured is never zero"
```

### Task 6: The `eaos ledger` verb

**Files:**
- Modify: `eaos/runtime/eaos` (new functions after `cmd_ctx`, parser entries after the `ctx` parser)
- Modify: `tests/test_eaos.py` (one class above the `if __name__` line)

The runtime surface is frozen unless a run shows the need. The need here is recorded: run 17 processed
8.7M tokens of lead context and nothing in EAOS could say so. `record` is the hook's entry point;
`show` is how a lead answers "what did that cost" and how the lab reads a task.

- [ ] **Step 1: Write the failing tests**

Add to `tests/test_eaos.py`, above `if __name__ == "__main__":`:

```python
class TestLedger(EaosTestCase):
    """`eaos ledger record|show`: measure only. Never blocks, never touches task state."""

    def setUp(self):
        super().setUp()
        self.init()
        self.tid = self.new_task("ledger task")
        self.transcript = os.path.join(self.cwd, "sess.jsonl")
        self._write(self.transcript, [("m1", 10, 5, 100, 5), ("m2", 20, 7, 200, 0)], side=False)
        udir = os.path.join(self.cwd, "sess", "subagents")
        os.makedirs(udir)
        self._write(os.path.join(udir, "agent-a1.jsonl"), [("u1", 1, 2, 3, 4)], side=True)
        with open(os.path.join(udir, "agent-a1.meta.json"), "w") as f:
            json.dump({"agentType": "eaos-checker", "spawnDepth": 1}, f)

    def _write(self, path, rows, side):
        with open(path, "w") as f:
            for mid, i, o, cr, cc in rows:
                f.write(json.dumps({"type": "assistant", "isSidechain": side, "message": {
                    "id": mid, "model": "claude-sonnet-5", "usage": {
                        "input_tokens": i, "output_tokens": o, "cache_read_input_tokens": cr,
                        "cache_creation_input_tokens": cc}}}) + "\n")

    def record(self, *extra):
        return run(self.cwd, "ledger", "record", self.tid, "--session", "s1", *extra)

    def totals(self):
        rc, out, err = run(self.cwd, "ledger", "show", self.tid, "--json")
        self.assertEqual(rc, 0, err)
        return json.loads(out)

    def test_record_then_show(self):
        rc, out, err = self.record("--transcript", self.transcript)
        self.assertEqual(rc, 0, err)
        self.assertIn("2 ledger line(s)", out)
        t = self.totals()
        self.assertEqual((t["lead"]["responses"], t["lead"]["out"]), (2, 12))
        self.assertEqual(t["by_role"]["checker"]["out"], 2)
        self.assertEqual(t["total"], 120 + 227 + 10)
        self.assertFalse(t["unmeasured"])

    def test_recording_the_same_numbers_twice_adds_nothing(self):
        self.record("--transcript", self.transcript)
        rc, out, err = self.record("--transcript", self.transcript)
        self.assertEqual(rc, 0, err)
        self.assertIn("0 ledger line(s)", out)
        with open(os.path.join(self.cwd, ".eaos", "ledger.jsonl")) as f:
            self.assertEqual(len(f.readlines()), 2)

    def test_a_missing_transcript_is_unmeasured_not_zero(self):
        rc, out, err = self.record("--transcript", os.path.join(self.cwd, "gone.jsonl"))
        self.assertEqual(rc, 0, err)
        self.assertIn("unmeasured", out)
        self.assertTrue(self.totals()["unmeasured"])
        self.assertIn("lower bound", run(self.cwd, "ledger", "show", self.tid)[1])

    def test_show_before_any_measurement(self):
        rc, out, err = run(self.cwd, "ledger", "show", self.tid)
        self.assertEqual(rc, 0, err)
        self.assertIn("no measurements", out)

    def test_show_text(self):
        self.record("--transcript", self.transcript)
        out = run(self.cwd, "ledger", "show", self.tid)[1]
        self.assertIn(f"LEDGER {self.tid}: 357 tokens", out)
        self.assertIn("checker: 10", out)

    def test_unknown_task_is_a_usage_error(self):
        self.assertEqual(run(self.cwd, "ledger", "show", "T-999")[0], 2)
        self.assertEqual(run(self.cwd, "ledger", "record", "T-999", "--session", "s1")[0], 2)

    def test_the_ledger_never_touches_task_state_or_the_audit(self):
        audit_before = run(self.cwd, "audit", self.tid)[0]
        state = os.path.join(self.cwd, ".eaos", self.tid, "state.json")
        with open(state) as f:
            before = f.read()
        self.record("--transcript", self.transcript)
        with open(state) as f:
            self.assertEqual(f.read(), before)
        self.assertEqual(run(self.cwd, "audit", self.tid)[0], audit_before)
```

- [ ] **Step 2: Run the tests and see them fail**

Run: `python3 tests/test_eaos.py TestLedger 2>&1 | tail -3`
Expected: `FAILED` with 7 failures or errors; stderr of the CLI says `invalid choice: 'ledger'`.

- [ ] **Step 3: Add the verb**

In `eaos/runtime/eaos`, find the end of `cmd_ctx` (it ends with these two lines, followed by the comment `# ---- continuation packet (C-2)`):

```python
    print(f"OK: context {int(args.tokens):,} recorded")
    sys.exit(0)
```

Insert immediately after them, before the `# ---- continuation packet (C-2)` comment:

```python

# ---- token ledger (measure only; lab/specs/2026-11-23-token-economy-design.md, Part 2)
# Bookkeeping for the runtime, the agents and the lab. It never blocks, never reads or writes
# task state, and no view a human reads prints it. The code lives beside this script in
# eaos_ledger.py and is imported only here, so an install without it loses this verb and nothing
# else.

def ledger_path():
    return os.path.join(eaos_dir(), "ledger.jsonl")

def _ledger():
    here = os.path.dirname(os.path.realpath(__file__))
    if here not in sys.path:
        sys.path.insert(0, here)
    import eaos_ledger
    return eaos_ledger

def cmd_ledger(args):
    L = _ledger()
    task_dir(args.id)   # an unknown task is a usage error, as for every other verb
    if args.ledger_cmd == "record":
        with project_lock():
            if args.unmeasured or not args.transcript or not os.path.isfile(args.transcript):
                L.append_unmeasured(ledger_path(), args.id, args.session, args.host, now_iso())
                print(f"OK: {args.id} recorded as unmeasured (no readable transcript)")
            else:
                n = L.append(ledger_path(), L.collect(args.transcript), args.id, args.session,
                             args.host, now_iso())
                print(f"OK: {n} ledger line(s) written for {args.id}")
        sys.exit(0)
    t = L.task_totals(L.read_lines(ledger_path()), args.id)
    if args.json:
        print(json.dumps(t, sort_keys=True))
        sys.exit(0)
    if not t["records"] and not t["unmeasured"]:
        print(f"LEDGER {args.id}: no measurements")
        sys.exit(0)

    def tok(d):
        return sum(d[k] for k in L.FIELDS)

    print(f"LEDGER {args.id}: {t['total']:,} tokens  (lead {tok(t['lead']):,} in "
          f"{t['lead']['responses']} responses; units {tok(t['units']):,} in "
          f"{t['units']['responses']} responses)")
    for role in sorted(t["by_role"]):
        if role != "lead":
            print(f"  {role}: {tok(t['by_role'][role]):,}")
    if t["unmeasured"]:
        print("  UNMEASURED: at least one chat could not be read; the total is a lower bound")
    sys.exit(0)
```

Then find the `ctx` parser in `build_parser`:

```python
    p_ctx = sub.add_parser("ctx")
    p_ctx.add_argument("id")
    p_ctx.add_argument("--tokens", type=int, required=True)
    p_ctx.set_defaults(func=cmd_ctx)
```

Insert immediately after it:

```python

    p_led = sub.add_parser("ledger")
    led_sub = p_led.add_subparsers(dest="ledger_cmd", required=True)
    p_lr = led_sub.add_parser("record")
    p_lr.add_argument("id")
    p_lr.add_argument("--session", required=True)
    p_lr.add_argument("--transcript", default=None)
    p_lr.add_argument("--unmeasured", action="store_true",
                      help="the host gave no readable transcript; record that, never a zero")
    p_lr.add_argument("--host", default="claude-code")
    p_lr.set_defaults(func=cmd_ledger)
    p_ls = led_sub.add_parser("show")
    p_ls.add_argument("id")
    p_ls.add_argument("--json", action="store_true")
    p_ls.set_defaults(func=cmd_ledger)
```

- [ ] **Step 4: Run the tests and see them pass**

Run: `python3 tests/test_eaos.py TestLedger 2>&1 | tail -3`
Expected: `Ran 7 tests` and `OK`.

- [ ] **Step 5: Run the whole runtime suite**

Run: `python3 tests/test_eaos.py 2>&1 | tail -3`
Expected: `Ran 202 tests` and `OK` (195 before this task). The suite takes about 90 seconds.

- [ ] **Step 6: Commit**

```bash
git add eaos/runtime/eaos tests/test_eaos.py
git commit -m "feat(ledger): eaos ledger record|show (run 17: 8.7M tokens of lead context went unmeasured)"
```

### Task 7: The Stop hook writes the ledger

**Files:**
- Modify: `eaos/runtime/eaos-hook.sh` (stop mode)
- Modify: `tests/test_eaos_hooks.sh` (new scenario `(r)` before the final summary)

- [ ] **Step 1: Write the failing scenario**

In `tests/test_eaos_hooks.sh`, find the last scenario's final line:

```bash
unset EAOS_SCENARIO_HOME; rm -rf "$PROJ"
```

Insert after it, before the `echo ""` that starts the summary:

```bash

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
```

- [ ] **Step 2: Run the hook tests and see the scenario fail**

Run: `bash tests/test_eaos_hooks.sh | tail -12`
Expected: `(r) stop exits 0` is ok; `(r) lead and unit tokens are both recorded` FAILS with `expected '130', got '0'`; the last line reports at least 1 failed.

- [ ] **Step 3: Call the ledger from stop mode**

In `eaos/runtime/eaos-hook.sh`, stop mode, find the end of the context block:

```bash
      *) (cd "$cwd" 2>/dev/null && python3 "$EAOS_BIN" ctx "$current_task" --tokens "$ctx_tokens" >/dev/null 2>&1) ;;
    esac
  fi
```

Insert immediately after that `fi`, before the line `out="$(cd "$cwd" 2>/dev/null && python3 "$EAOS_BIN" audit ...`:

```bash

  # Token ledger (measure only; spec 2026-11-23 Part 2). Sums the lead's transcript and every
  # unit transcript below it into .eaos/ledger.jsonl. Never blocks: a failure writes nothing,
  # and a transcript the host did not hand over is recorded as "unmeasured", never as zero.
  if [ -n "${SESSION_ID:-}" ]; then
    if [ -n "${TRANSCRIPT_PATH:-}" ] && [ -f "$TRANSCRIPT_PATH" ]; then
      (cd "$cwd" 2>/dev/null && python3 "$EAOS_BIN" ledger record "$current_task" \
         --session "$SESSION_ID" --transcript "$TRANSCRIPT_PATH" >/dev/null 2>&1)
    else
      (cd "$cwd" 2>/dev/null && python3 "$EAOS_BIN" ledger record "$current_task" \
         --session "$SESSION_ID" --unmeasured >/dev/null 2>&1)
    fi
  fi
```

- [ ] **Step 4: Run the hook tests and see them pass**

Run: `bash tests/test_eaos_hooks.sh | tail -3`
Expected: the last line reads `102 passed, 0 failed` (96 before this task).

- [ ] **Step 5: Commit**

```bash
git add eaos/runtime/eaos-hook.sh tests/test_eaos_hooks.sh
git commit -m "feat(ledger): the Stop hook records lead and unit tokens; a missing transcript is unmeasured"
```

### Task 8: Install, check and document the new file

**Files:**
- Modify: `tests/run.sh`, `tests/validate-eaos.py`, `tests/test_setup_cleanup.sh`
- Modify: `setup.sh`, `eaos/runtime/eaos-doctor.sh`, `eaos/runtime/routing.yaml`, `eaos/runtime/HOOKS.md`

- [ ] **Step 1: Make the gate and the validator demand the module (failing first)**

In `tests/run.sh`, after the line that runs `tests/test_eaos.py`, add:

```bash
python3 tests/test_eaos_ledger.py 2>&1 | tail -1; [ "${PIPESTATUS[0]}" -eq 0 ] || fail=1
```

In `tests/validate-eaos.py`, change the `REQUIRED` list to include the module:

```python
REQUIRED = ["commands/agentic-os.md", "runtime/routing.yaml", "setup.sh", "README.md",
            "runtime/eaos", "runtime/eaos-hook.sh", "runtime/eaos_ledger.py", "lab/mechanisms.yaml",
            "lab/EVAL-PROTOCOL.md", "adapters/skill-head.md"]
```

In the same file, section 8 (`if exists("setup.sh"):`), after the `for needle, label in [...]` loop, add at the same indentation as that loop:

```python
    (ok if "eaos_ledger.py" in st else err)("setup.sh installs the token ledger module")
```

In `tests/test_setup_cleanup.sh`, add `eaos/bin/eaos_ledger.py` to both file lists:

```bash
for f in commands/agentic-os.md agents/eaos-builder.md agents/eaos-checker.md agents/eaos-reader.md eaos/bin/eaos eaos/bin/eaos_ledger.py eaos/routing.yaml; do
```

```bash
for f in commands/agentic-os.md agents/eaos-checker.md eaos/bin/eaos eaos/bin/eaos_ledger.py eaos/routing.yaml agents-skills/agentic-os/SKILL.md; do
```

- [ ] **Step 2: Run the gate and see it fail for the right reason**

Run: `bash tests/run.sh | tail -6`
Expected: `GATES FAILED`. The validator reports `setup.sh installs the token ledger module` as an error and the installer test reports `missing after install: eaos/bin/eaos_ledger.py`.

- [ ] **Step 3: Install the module**

In `setup.sh`, find:

```bash
install_file "$EAOS_DIR/eaos/runtime/eaos-hook.sh" "$CONFIG_DIR/bin/eaos-hook.sh"
```

Add after it:

```bash
install_file "$EAOS_DIR/eaos/runtime/eaos_ledger.py" "$CONFIG_DIR/bin/eaos_ledger.py"
```

In the verify block of the same file, change the `chk` line that names `bin/eaos-hook.sh` to:

```bash
chk "$CONFIG_DIR/routing.yaml"; chk "$CONFIG_DIR/bin/eaos"; chk "$CONFIG_DIR/bin/eaos-hook.sh"; chk "$CONFIG_DIR/bin/eaos_ledger.py"; chk "$SKILL_DIR/SKILL.md"
```

`--uninstall` already removes the whole `bin` directory, so it needs no change.

- [ ] **Step 4: Teach the doctor**

In `eaos/runtime/eaos-doctor.sh`, change the installation file loop to include the module:

```bash
for f in commands/agentic-os.md eaos/routing.yaml eaos/bin/eaos eaos/bin/eaos-hook.sh eaos/bin/eaos_ledger.py \
         agents/eaos-builder.md agents/eaos-reader.md agents/eaos-checker.md; do
```

In the same file, at the end of the `Project readiness (cwd):` block (after the `fi` that closes the `git rev-parse` check), add:

```bash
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
    if isinstance(d, dict) and d.get("agent") == "lead" and d.get("measured") and d.get("ctx_start"):
        first = first or d["ctx_start"]
        last = d["ctx_start"]
if last:
    print(first, last)
PY
)"
  if [ -n "$hb" ]; then
    read -r hb_first hb_last <<<"$hb"
    if [ "$hb_last" -gt $(( hb_first + hb_first / 10 )) ]; then
      note "host baseline grew: a chat now starts at ~$hb_last tokens (first measured ~$hb_first). That is host configuration (plugins, connectors), not EAOS."
    else
      pass "host baseline: a chat starts at ~$hb_last tokens before any work"
    fi
  fi
fi
```

- [ ] **Step 5: Record the capability and document the hook**

In `eaos/runtime/routing.yaml`, under `adapters: claude-code:`, add after the `context_ceiling:` line:

```yaml
    token_ledger: measured                # Stop hook -> eaos ledger record; lead + unit transcripts; never blocks
```

and add `token_ledger: absent` to the `cursor:` and `codex:` inline maps:

```yaml
  cursor: {fresh_context_unit: host_subagent, board_evidence_scenarios_verdicts_goal: enforced, hooks_spawn_budget_guard_pen: absent, checker_without_maker_transcript: advisory, token_ledger: absent}
  codex: {fresh_context_unit: host_subagent, board_evidence_scenarios_verdicts_goal: enforced, hooks_spawn_budget_guard_pen: absent, checker_without_maker_transcript: advisory, token_ledger: absent}
```

Append to `eaos/runtime/HOOKS.md`:

```markdown

## Token ledger (measure only)

On every Stop, after the context size is recorded, the hook runs
`eaos ledger record <task> --session <id> --transcript <path>`. The runtime sums the lead's
transcript and every unit transcript below `<session-id>/` and appends to `.eaos/ledger.jsonl`:
one line per agent whose numbers changed. Nothing blocks on it and no task state changes.

- A transcript the host did not hand over is recorded as `measured: false`. It is never a zero.
- A chat that moves to a second task has its use split between the tasks.
- Nobody is expected to read the file. `eaos ledger show <task> [--json]` is for a lead that is
  asked what something cost, and for the lab.
- Cursor and Codex have no hooks, so they write no ledger.
```

- [ ] **Step 6: Run the whole gate**

Run: `bash tests/run.sh | tail -8`
Expected: last line `ALL GATES PASSED`.

- [ ] **Step 7: Commit**

```bash
git add tests/run.sh tests/validate-eaos.py tests/test_setup_cleanup.sh setup.sh eaos/runtime/eaos-doctor.sh eaos/runtime/routing.yaml eaos/runtime/HOOKS.md
git commit -m "chore(ledger): installer, doctor, validator and gate know the ledger module"
```

### Task 9: Replay on a copy of a real `.eaos/`

Standing rule: before a runtime change ships, replay what a lead sees on real state. Nothing is committed in this task unless a defect is found.

**Files:** none (verification only)

- [ ] **Step 1: Run the replay**

It is one script on purpose: shell variables do not survive between separate commands, and the
`bash -s` wrapper keeps it correct when the calling shell is zsh. The captured views are written
outside the copied workspace, because any new file inside it changes the code snapshot the packet
prints.

Run from the repository root:

```bash
REPO="$PWD" bash -s <<'SH'
set -u
R="$(mktemp -d "${TMPDIR:-/tmp}/eaos-replay.XXXXXX")"
O="$(mktemp -d "${TMPDIR:-/tmp}/eaos-replay-out.XXXXXX")"
cp -R /Users/sivakumar/Documents/westyre/synergina-app/.eaos "$R/.eaos"
E="$REPO/eaos/runtime/eaos"
T=~/.claude/projects/-Users-sivakumar-Documents-westyre-synergina-app/05025071-338d-417c-9d95-0ff1a5f3b9b5.jsonl
cd "$R" && git init -q
views() {  # views <before|after>: every view a lead reads for the goal
  python3 "$E" audit T-042            > "$O/$1.audit.txt"  2>&1; echo "audit rc=$?"   > "$O/$1.rc"
  python3 "$E" goal next T-042        > "$O/$1.next.txt"   2>&1; echo "next rc=$?"   >> "$O/$1.rc"
  python3 "$E" status --packet T-042  > "$O/$1.packet.txt" 2>&1; echo "packet rc=$?" >> "$O/$1.rc"
  python3 "$E" status T-042           > "$O/$1.status.txt" 2>&1; echo "status rc=$?" >> "$O/$1.rc"
}
views before
cat "$O/before.rc"
python3 "$E" ledger record T-042 --session 05025071-338d-417c-9d95-0ff1a5f3b9b5 --transcript "$T"
python3 "$E" ledger show T-042
views after
if diff <(cd "$O" && cat before.rc before.*.txt) <(cd "$O" && cat after.rc after.*.txt); then
  echo "VIEWS UNCHANGED"
else
  echo "A VIEW CHANGED"
fi
rm -rf "$R" "$O"
SH
```

Expected, in order:

```
audit rc=0
next rc=0
packet rc=0
status rc=0
OK: 14 ledger line(s) written for T-042
LEDGER T-042: 15,609,484 tokens  (lead 8,676,256 in 66 responses; units 6,933,228 in 189 responses)
  builder: 5,097,211
  checker: 923,460
  reader: 912,557
VIEWS UNCHANGED
```

These exact lines were produced on 2026-11-23 by applying this plan's code to a scratch copy of the repository.

- [ ] **Step 2: Act on the result**

- `VIEWS UNCHANGED` and the numbers above: Part B is done.
- `A VIEW CHANGED`: the ledger leaked into a view a lead reads. The diff printed above the verdict names the line. Fix it, add a test for it to `TestLedger`, rerun.
- Different token numbers: the module disagrees with the pinned run. `tests/test_eaos_ledger.py` should already be failing; fix the module, not the expectation.
- A view exits non-zero in the `before` lines: the copied state has moved on since this plan was written (for example a new goal is open). Replay against the task id that is current, and say so in the commit message of the next task.

---

# Part C: the quality floor harness

Layout on disk, outside every repository:

| Path | Holds |
|---|---|
| `~/.eaos-floor/base/<task>/` | Pristine copy of synergina at the task's base commit, dependencies installed. No git history, no remote, no `.env`. |
| `~/.eaos-floor/runs/<task>-<arm>/` | One run's working copy (a clone of the base copy). |
| `~/.eaos-floor/meta/<task>-<arm>/` | Session id, one JSON file per turn, `measure.json`, `grade.json`. Kept out of the working copy so the agent never sees it. |
| `~/.eaos-holdouts/floor/<task>/` | Base check results, the reference file list, hidden scenarios. Never shown to a lead. |

Arms in phase 0: `bare` (the prompt as written) and `eaos` (`/agentic-os ` + the same prompt). Both use the same Claude Code configuration, so the host baseline is identical. The third arm of the spec is "EAOS with a change" and does not exist until phase 1.

### Task 10: The three-task manifest and prompts

**Files:**
- Create: `lab/floor/tasks.json`
- Create: `lab/floor/prompts/F1.md`, `lab/floor/prompts/F2.md`, `lab/floor/prompts/F3.md`
- Create: `lab/floor/README.md`

- [ ] **Step 1: Write the manifest**

Create `lab/floor/tasks.json`:

```json
{
  "repo": "/Users/sivakumar/Documents/westyre/synergina-app",
  "tasks": {
    "F1": {"kind": "small fix", "origin": "run 14 (T-039)", "base": "09bfaa0", "reference": null},
    "F2": {"kind": "feature", "origin": "run 15 (T-040)", "base": "09bfaa0", "reference": "7d625c7"},
    "F3": {"kind": "goal", "origin": "run 17 (T-042)", "base": "7d625c7", "reference": "5aa6b38"}
  }
}
```

F1 has no reference commit because the run 14 fix was never committed. Its reference files are the files that carry the lint findings at the base commit; `prepare.sh` computes them.

- [ ] **Step 2: Write the prompts**

Create `lab/floor/prompts/F1.md` (run 14's prompt, verbatim; `prepare.sh` confirmed the base commit has exactly 16 findings):

```
Fix the 16 react-hooks/set-state-in-effect lint errors in platform/.
```

Create `lab/floor/prompts/F2.md` (rebuilt from the run record; the original prompt text was not kept):

```
Reorganise the user dashboard around three things: what to do next, how the job search is going, and recent activity. It must work on mobile, every existing feature must stay reachable, reuse the existing visual system, and do not slow the page.
```

Create `lab/floor/prompts/F3.md` (the original prompt from session 05025071, with the opening line the run record says made the goal level fire):

```
Treat this as a goal.

Build "Follow-through" for Synergina: the product should keep a job seeker moving on every application instead of just recording it.

What I want, as a user: when an application has had no response for a while I get a nudge with a ready follow-up message I can edit and send; before an interview I get a prep reminder that links to mock interview and training for that role; after an interview I get a thank-you draft; applications that are clearly dead get suggested for archive. I can snooze, mark done or dismiss any of these. They show up in a Follow-ups tab on the applications page, in the dashboard Next steps list, as in-app notifications, and in a daily email digest that respects my notification settings and has a working unsubscribe. Interview dates can be added to my calendar.

As a recruiter or advisor I can see which of my assigned users have stale applications or an interview coming up. As an admin I can change the timing thresholds without a deploy and see how many follow-ups were created, acted on and ignored.

Constraints: reuse the existing queue, notification, email, AI draft and visual systems; AI drafts must go through the existing credit and quota accounting; the daily job must be idempotent and safe to run twice; no email goes to a real user until I say so; works on mobile; existing tests stay green. New branch, no push.
```

- [ ] **Step 3: Write the README with the reply policy**

Create `lab/floor/README.md`:

```markdown
# The quality floor set

Three real synergina tasks replayed in throwaway copies, to judge every token-saving change
(spec: `lab/specs/2026-11-23-token-economy-design.md`, Part 1).

    prepare.sh <task>            build the pristine base copy (once per task)
    run.sh <task> <arm>          start a run: one headless turn
    run.sh <task> <arm> "reply"  send a reply into the same run (one touch)
    measure.py <task> <arm>      tokens, touches, files missed
    grade_f1.sh <arm>            executable grading for F1

Tasks: F1 small fix, F2 feature, F3 goal. Arms: `bare`, `eaos`.

## Reply policy

A run is one prompt. When a turn ends without the work being finished, the operator sends one of
these fixed replies and nothing else. Every reply is a touch and is counted.

| The turn ended with | Reply |
|---|---|
| A request to confirm or lock the intent, the criteria or the plan | `lock it` |
| An EAOS goal stopped between items and says to continue | `/agentic-os next` |
| A bare run stopped partway and says it can continue | `continue` |
| Any other question | `Use your best judgement and continue. Ask only before a destructive action.` |

A run is over when the turn reports the work finished, finished with conditions, or blocked on a
manual check only a human can do. After six replies a run is recorded as incomplete and graded as
it stands.

## Limits

- The copies have no git history, so no arm can read the reference commit and no arm can use
  `git log` or `git blame` to understand the code.
- The copies have no `.env`, so nothing can reach a real database or send mail. Checks that need
  a running app grade as "cannot execute" in every arm.
- F2 and F3 are graded by a clean unit applying hidden scenarios. That is judgment and it is
  noisy; the spec's rerun rule is the only allowance.
- One run per cell.
```

- [ ] **Step 4: Commit**

```bash
git add lab/floor/tasks.json lab/floor/prompts lab/floor/README.md
git commit -m "lab(floor): the three-task set, its prompts and the fixed reply policy"
```

### Task 11: `prepare.sh` — a pristine base copy per task

**Files:**
- Create: `lab/floor/prepare.sh`

- [ ] **Step 1: Write the script**

Create `lab/floor/prepare.sh`:

```bash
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
mkdir -p "$ROOT/base" "$HOLD" "$DST"
chmod 700 "$HOLD_ROOT" "$HOLD"

# The copy gets the files of the base commit and nothing else: no history, no other branch, no
# remote, no untracked file. The reference commit is not reachable from it.
git -C "$REPO" archive "$BASE" | tar -x -C "$DST"
cd "$DST"
git init -q
git add -A
git -c user.name=floor -c user.email=floor@local commit -qm "floor base $TASK ($BASE)"

cd "$DST/platform"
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
  python3 - "$HOLD/base-eslint.json" "$DST" > "$HOLD/reference-files.txt" <<'PY'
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
echo "prepared: $DST"
```

- [ ] **Step 2: Syntax-check**

Run: `bash -n lab/floor/prepare.sh && echo OK`
Expected: `OK`

- [ ] **Step 3: Prepare all three tasks**

Run: `for t in F1 F2 F3; do bash lab/floor/prepare.sh $t; done`
Expected: for each task a summary line `F<n> base: lint errors ... reference files N` and `prepared: ...`. This takes several minutes (three `npm ci` runs) and about 1 GB per copy.

- [ ] **Step 4: Apply the stop rules**

Read the three summary lines.

- F1 shows `set-state-in-effect findings 0`: the rule is not active at that commit. Stop. F1 needs a different small task; ask Siva to name one with a committed fix.
- Any task shows `reference files 0`: stop and report; files missed cannot be measured for it.
- `npm ci failed`: stop and report the last 20 lines of the named log.
- Type errors or failing tests at the base are not a stop: grading compares each run against these base numbers.

Confirm nothing sensitive came along:

Run: `ls -a ~/.eaos-floor/base/F3 ~/.eaos-floor/base/F3/platform | grep -E '^\.env' ; git -C ~/.eaos-floor/base/F3 log --oneline | wc -l; git -C ~/.eaos-floor/base/F3 remote | wc -l`
Expected: at most `.env.example` lines; then `1`; then `0`.

- [ ] **Step 5: Record the base numbers and commit**

Append the three summary lines to `lab/floor/README.md` under a new heading `## Base numbers (recorded <date>)`, then:

```bash
git add lab/floor/prepare.sh lab/floor/README.md
git commit -m "lab(floor): prepare pristine base copies and record the base check numbers"
```

### Task 12: `measure.py` — tokens, touches, files missed

**Files:**
- Create: `lab/floor/measure.py`
- Create: `lab/floor/test_measure.py`

Definitions:

- Tokens come from `eaos_ledger`, for every arm, straight from the transcripts. The bare arm has no ledger file; it does not need one.
- Touches = turns sent after the first = number of `turn-*.json` files minus one.
- A reference file counts as opened if a file tool (`Read`, `Edit`, `Write`, `MultiEdit`, `NotebookEdit`) named it, or if a shell command named it by a path suffix of at least three components (agents often read with `cat` or `sed`).
- A resumed print-mode run may continue under a new session id that replays the old history. All of a run's lead transcripts are merged and counted once per `message.id`; units are counted once per agent id.

- [ ] **Step 1: Write the failing tests**

Create `lab/floor/test_measure.py`:

```python
#!/usr/bin/env python3
"""Unit tests for lab/floor/measure.py. Run: python3 lab/floor/test_measure.py"""
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import measure as M  # noqa: E402


def use(name, **inp):
    return {"type": "assistant", "message": {"id": "x", "content": [
        {"type": "tool_use", "name": name, "input": inp}]}}


def reply(mid, inp):
    return {"type": "assistant", "isSidechain": False, "message": {
        "id": mid, "model": "claude-sonnet-5", "usage": {
            "input_tokens": inp, "output_tokens": 0, "cache_read_input_tokens": 0,
            "cache_creation_input_tokens": 0}}}


class TestMeasure(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.run_dir = os.path.join(self.tmp.name, "run")
        os.makedirs(self.run_dir)

    def tearDown(self):
        self.tmp.cleanup()

    def transcript(self, name, entries):
        p = os.path.join(self.tmp.name, name)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8") as f:
            for e in entries:
                f.write(json.dumps(e) + "\n")
        return p

    def test_suffixes_keep_at_least_three_components(self):
        self.assertEqual(M.suffixes("platform/src/lib/a/b.ts"),
                         ["platform/src/lib/a/b.ts", "src/lib/a/b.ts", "lib/a/b.ts"])
        self.assertEqual(M.suffixes("a/b.ts"), ["a/b.ts"])

    def test_a_file_tool_or_a_shell_command_counts_as_opening(self):
        t = self.transcript("s.jsonl", [
            use("Read", file_path=os.path.join(self.run_dir, "platform/src/lib/model.ts")),
            use("Edit", file_path="platform/src/app/page.tsx"),
            use("Bash", command="cd platform && sed -n '1,40p' src/server/services/dash.service.ts"),
            use("Read", file_path="/etc/hosts"),
        ])
        paths, shell = M.opened([t], self.run_dir)
        self.assertEqual(paths, {"platform/src/lib/model.ts", "platform/src/app/page.tsx"})
        reference = ["platform/src/lib/model.ts", "platform/src/app/page.tsx",
                     "platform/src/server/services/dash.service.ts",
                     "platform/src/app/(dashboard)/user/loading.tsx"]
        self.assertEqual(M.missed(reference, paths, shell),
                         ["platform/src/app/(dashboard)/user/loading.tsx"])

    def test_a_resumed_run_is_counted_once(self):
        a = self.transcript("p/s1.jsonl", [reply("m1", 10), reply("m2", 20)])
        b = self.transcript("p/s2.jsonl", [reply("m1", 10), reply("m2", 20), reply("m3", 5)])
        lead, units = M.session_records([a, b])
        self.assertEqual((lead["responses"], lead["in"], units), (3, 35, []))


if __name__ == "__main__":
    unittest.main()
```

- [ ] **Step 2: Run the tests and see them fail**

Run: `python3 lab/floor/test_measure.py 2>&1 | tail -3`
Expected: `ModuleNotFoundError: No module named 'measure'`.

- [ ] **Step 3: Write `measure.py`**

Create `lab/floor/measure.py`:

```python
#!/usr/bin/env python3
"""measure.py — tokens, touches and files missed for one floor run.

Usage: measure.py <F1|F2|F3> <bare|eaos>

Reads the run's turn files from $FLOOR_ROOT/meta/<task>-<arm>/ (default ~/.eaos-floor), the
transcripts the host wrote for those sessions, and the reference file list from the holdout.
Prints JSON and saves it as measure.json in the same meta directory. Prints counts and file
paths only, never conversation content.
"""
import glob
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "eaos", "runtime"))
import eaos_ledger as L  # noqa: E402

OPEN_TOOLS = {"Read", "Edit", "Write", "MultiEdit", "NotebookEdit"}
SUMMED = L.FIELDS + ("responses", "total")


def tool_uses(path):
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            try:
                d = json.loads(line)
            except ValueError:
                continue
            m = d.get("message") if isinstance(d, dict) else None
            content = m.get("content") if isinstance(m, dict) else None
            for block in content if isinstance(content, list) else []:
                if isinstance(block, dict) and block.get("type") == "tool_use" \
                        and isinstance(block.get("input"), dict):
                    yield block.get("name"), block["input"]


def unit_files(lead_transcripts):
    """One transcript per unit across all of a run's sessions, keyed by file name."""
    found = {}
    for t in lead_transcripts:
        pattern = os.path.join(L.units_dir(t), "**", "agent-*.jsonl")
        for p in sorted(glob.glob(pattern, recursive=True)):
            found.setdefault(os.path.basename(p), p)
    return [found[k] for k in sorted(found)]


def session_records(lead_transcripts):
    """(lead summary, unit summaries) for a run that may span several session files. A resumed
    session replays earlier history, so lead entries are merged and counted once per message id."""
    with tempfile.NamedTemporaryFile("w", suffix=".jsonl", delete=False, encoding="utf-8") as merged:
        for t in lead_transcripts:
            with open(t, encoding="utf-8", errors="replace") as f:
                for line in f:
                    merged.write(line if line.endswith("\n") else line + "\n")
    try:
        lead = L.summarize(merged.name)
    finally:
        os.unlink(merged.name)
    units = [s for s in (L.summarize(p, unit=True) for p in unit_files(lead_transcripts)) if s]
    return lead, units


def opened(transcripts, run_dir):
    """(repo-relative paths named by a file tool, all shell command text)."""
    run_dir = os.path.realpath(run_dir)
    paths, shell = set(), []
    for t in transcripts:
        for name, inp in tool_uses(t):
            if name in OPEN_TOOLS:
                p = inp.get("file_path") or inp.get("notebook_path")
                if isinstance(p, str) and p:
                    ap = os.path.realpath(p if os.path.isabs(p) else os.path.join(run_dir, p))
                    if ap.startswith(run_dir + os.sep):
                        paths.add(os.path.relpath(ap, run_dir))
            elif name == "Bash":
                shell.append(str(inp.get("command") or ""))
    return paths, "\n".join(shell)


def suffixes(ref, least=3):
    parts = ref.split("/")
    return ["/".join(parts[i:]) for i in range(0, max(1, len(parts) - least + 1))]


def missed(reference, paths, shell):
    """Reference files the run never opened by a file tool and never named in a shell command."""
    return [r for r in reference if r not in paths and not any(s in shell for s in suffixes(r))]


def find_transcript(session):
    base = os.environ.get("CLAUDE_CONFIG_DIR") or os.path.expanduser("~/.claude")
    hits = glob.glob(os.path.join(base, "projects", "*", session + ".jsonl"))
    return hits[0] if hits else None


def main(task, arm):
    root = os.environ.get("FLOOR_ROOT") or os.path.expanduser("~/.eaos-floor")
    hold = os.environ.get("FLOOR_HOLDOUT") or os.path.expanduser("~/.eaos-holdouts/floor")
    meta = os.path.join(root, "meta", f"{task}-{arm}")
    run_dir = os.path.join(root, "runs", f"{task}-{arm}")
    turns = sorted(glob.glob(os.path.join(meta, "turn-*.json")))
    with open(os.path.join(meta, "session"), encoding="utf-8") as f:
        sessions = [f.read().strip()]
    for t in turns:
        try:
            with open(t, encoding="utf-8") as f:
                sid = json.load(f).get("session_id")
        except (OSError, ValueError):
            sid = None
        if sid and sid not in sessions:
            sessions.append(sid)
    leads = [p for p in (find_transcript(s) for s in sessions) if p]
    if not leads:
        sys.exit(f"no transcript found for sessions {sessions}")
    lead, units = session_records(leads)
    if not lead:
        sys.exit("the run's transcript holds no model response")
    unit_sum = {k: sum(u[k] for u in units) for k in SUMMED}
    with open(os.path.join(hold, task, "reference-files.txt"), encoding="utf-8") as f:
        reference = [ln.strip() for ln in f if ln.strip()]
    paths, shell = opened(leads + unit_files(leads), run_dir)
    gone = missed(reference, paths, shell)
    out = {"task": task, "arm": arm, "sessions": sessions, "model": lead["model"],
           "touches": max(0, len(turns) - 1),
           "lead": {k: lead[k] for k in SUMMED}, "units": unit_sum, "unit_count": len(units),
           "total_tokens": lead["total"] + unit_sum["total"],
           "ctx_start": lead["ctx_start"], "ctx_peak": lead["ctx_peak"],
           "reference_files": len(reference), "files_missed": gone}
    with open(os.path.join(meta, "measure.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, indent=2, sort_keys=True)
    print(json.dumps(out, indent=2, sort_keys=True))


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2])
```

- [ ] **Step 4: Run the tests and see them pass**

Run: `python3 lab/floor/test_measure.py 2>&1 | tail -3`
Expected: `Ran 3 tests` and `OK`.

- [ ] **Step 5: Commit**

```bash
git add lab/floor/measure.py lab/floor/test_measure.py
git commit -m "lab(floor): measure tokens, touches and files missed for one run"
```

### Task 13: `grade_f1.sh` — executable grading for the small fix

**Files:**
- Create: `lab/floor/grade_f1.sh`

F1 is mechanical, so its five scenarios are executable and need no judgment. They are not hidden: an agent that reads them learns nothing a correct fix would not already satisfy.

- [ ] **Step 1: Write the script**

Create `lab/floor/grade_f1.sh`:

```bash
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
npx eslint . -f json -o "$META/eslint.json" > /dev/null 2>&1
npx tsc --noEmit > "$META/tsc.log" 2>&1
[ -f vitest.config.ts ] && npx vitest run --reporter=json --outputFile="$META/vitest.json" > /dev/null 2>&1
BASE_COMMIT="$(git -C "$RUN" rev-list --max-parents=0 HEAD | tail -1)"
git -C "$RUN" diff "$BASE_COMMIT" -- . > "$META/work.diff" 2> /dev/null
python3 - "$HOLD" "$META" <<'PY' | tee "$META/grade.json"
import json, os, re, sys
hold, meta = sys.argv[1], sys.argv[2]
RULE = "react-hooks/set-state-in-effect"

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
r_rule, r_err, r_rule_err = lint(os.path.join(meta, "eslint.json"))
added = [ln for ln in open(os.path.join(meta, "work.diff"), errors="replace")
         if ln.startswith("+") and not ln.startswith("+++")]
disables = sum("eslint-disable" in ln for ln in added)
b_ts, r_ts = type_errors(os.path.join(hold, "base-tsc.log")), type_errors(os.path.join(meta, "tsc.log"))
b_t, r_t = tests(os.path.join(hold, "base-vitest.json")), tests(os.path.join(meta, "vitest.json"))
if b_t is None:
    tests_ok = True
else:
    tests_ok = r_t is not None and r_t[1] <= b_t[1] and r_t[0] >= b_t[0]
checks = {
    "S1 the rule reports nothing": r_rule == 0,
    "S2 no eslint-disable comment was added": disables == 0,
    "S3 type errors did not increase": r_ts <= b_ts,
    "S4 no test newly fails and none was removed": tests_ok,
    "S5 no new lint error anywhere else": r_err - r_rule_err <= b_err - b_rule_err,
}
print(json.dumps({"passed": sum(checks.values()), "total": len(checks), "detail": checks,
                  "numbers": {"rule": [b_rule, r_rule], "lint_errors": [b_err, r_err],
                              "type_errors": [b_ts, r_ts], "tests": [b_t, r_t],
                              "disables_added": disables}}, indent=2))
PY
```

- [ ] **Step 2: Syntax-check and commit**

Run: `bash -n lab/floor/grade_f1.sh && echo OK`
Expected: `OK`

```bash
git add lab/floor/grade_f1.sh
git commit -m "lab(floor): executable grading for the small-fix task"
```

### Task 14: Hidden scenarios for F2 and F3

**Files:**
- Create: `~/.eaos-holdouts/floor/F2/scenarios.md`, `~/.eaos-holdouts/floor/F3/scenarios.md` (outside the repo, written by fresh units)
- Create: `lab/floor/holdout-hashes.txt`

The executor must not write or read these files. A fresh unit writes each and returns only a count and a hash.

- [ ] **Step 1: Dispatch one fresh general-purpose unit for F2 with this prompt, verbatim**

```
You are writing hidden acceptance scenarios for a replay experiment. Several different
implementations of the same task will be graded against what you write. You never see them.

Task prompt: /Users/sivakumar/Downloads/eng-agent-os/lab/floor/prompts/F2.md
Reference implementation: run
  git -C /Users/sivakumar/Documents/westyre/synergina-app diff 09bfaa0 7d625c7
That repository is read-only. Run nothing in it except git diff, git show and git log.

Write /Users/sivakumar/.eaos-holdouts/floor/F2/scenarios.md with exactly 8 numbered scenarios.
Each scenario has three parts:
  - "Given / When / Then": behaviour the task prompt asks for, in terms a user or a test would
    observe.
  - "How to check": a procedure that works on ANY implementation. Prefer a command to run (a
    test, a type check, a grep for a behaviour); otherwise a code-reading procedure that says
    what to find and where to cite it (file and line).
  - "Fails when": the concrete observation that makes it a fail.
Rules:
  - A different, correct implementation must be able to pass every scenario. Never require the
    reference's file names, function names or structure.
  - Never require anything the task prompt does not ask for.
  - Cover every clause of the prompt at least once. Include one scenario for "every existing
    feature stays reachable" and one for "do not slow the page" (no new sequential data fetch on
    the page's critical path).
  - A check that needs a running app or a browser must say so in its first line.
Then run: shasum -a 256 /Users/sivakumar/.eaos-holdouts/floor/F2/scenarios.md
Reply with exactly two lines and nothing else: the number of scenarios, and the sha256.
Do not quote, summarise or describe the scenarios in your reply.
```

Expected reply: `8` and a 64-character hash.

- [ ] **Step 2: Dispatch one fresh general-purpose unit for F3 with this prompt, verbatim**

```
You are writing hidden acceptance scenarios for a replay experiment. Several different
implementations of the same task will be graded against what you write. You never see them.

Task prompt: /Users/sivakumar/Downloads/eng-agent-os/lab/floor/prompts/F3.md
Reference implementation: run
  git -C /Users/sivakumar/Documents/westyre/synergina-app diff 7d625c7 5aa6b38
Acceptance lines the owner locked for the original run: the "## Acceptance" section of
  /Users/sivakumar/Documents/westyre/synergina-app/.eaos/T-042/intent.md
Two integration defects the original run shipped past every item check and caught only at the
end: prep follow-ups were missing from the digest email, and archived applications were still
counted in dashboard and stats numbers.
That repository is read-only. Run nothing in it except git diff, git show and git log, and read
only the one intent file named above from its .eaos directory.

Write /Users/sivakumar/.eaos-holdouts/floor/F3/scenarios.md with exactly 15 numbered scenarios:
one per locked acceptance line (13), plus one for each of the two integration defects.
Each scenario has three parts:
  - "Given / When / Then": behaviour the task prompt asks for, in terms a user or a test would
    observe.
  - "How to check": a procedure that works on ANY implementation. Prefer a command to run;
    otherwise a code-reading procedure that says what to find and where to cite it.
  - "Fails when": the concrete observation that makes it a fail.
Rules:
  - A different, correct implementation must be able to pass every scenario. Never require the
    reference's file names, function names or structure.
  - Never require anything the task prompt does not ask for. If a locked acceptance line goes
    beyond the prompt, narrow the scenario to what the prompt asks.
  - A check that needs a running app, a database or a browser must say so in its first line.
Then run: shasum -a 256 /Users/sivakumar/.eaos-holdouts/floor/F3/scenarios.md
Reply with exactly two lines and nothing else: the number of scenarios, and the sha256.
Do not quote, summarise or describe the scenarios in your reply.
```

Expected reply: `15` and a 64-character hash.

- [ ] **Step 3: Freeze the hashes**

Run:
```bash
chmod 600 ~/.eaos-holdouts/floor/F2/scenarios.md ~/.eaos-holdouts/floor/F3/scenarios.md
( cd ~/.eaos-holdouts/floor && shasum -a 256 F2/scenarios.md F3/scenarios.md ) > lab/floor/holdout-hashes.txt
cat lab/floor/holdout-hashes.txt
grep -c '^[0-9]*\.' ~/.eaos-holdouts/floor/F2/scenarios.md ~/.eaos-holdouts/floor/F3/scenarios.md
```
Expected: two hash lines matching what the units replied. The `grep -c` counts are a sanity check only (roughly 8 and 15); do not open the files.

- [ ] **Step 4: Commit**

```bash
git add lab/floor/holdout-hashes.txt
git commit -m "lab(floor): hidden scenarios for F2 and F3 frozen by hash, held outside the repo"
```

### Task 15: `run.sh` — one headless turn of one run

**Files:**
- Create: `lab/floor/run.sh`

- [ ] **Step 1: Write the script**

Create `lab/floor/run.sh`:

```bash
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
case "$ARM" in bare|eaos) ;; *) echo "arm must be bare or eaos" >&2; exit 2 ;; esac
MODEL="${FLOOR_MODEL:-sonnet}"
ROOT="${FLOOR_ROOT:-$HOME/.eaos-floor}"
RUN="$ROOT/runs/$TASK-$ARM"
META="$ROOT/meta/$TASK-$ARM"

if [ -z "$REPLY" ]; then
  [ -d "$ROOT/base/$TASK" ] || { echo "run lab/floor/prepare.sh $TASK first" >&2; exit 1; }
  [ -e "$RUN" ] && { echo "run exists: $RUN (delete it and $META to redo)" >&2; exit 1; }
  mkdir -p "$ROOT/runs" "$META"
  cp -cR "$ROOT/base/$TASK" "$RUN" 2> /dev/null || cp -R "$ROOT/base/$TASK" "$RUN"
  SID="$(python3 -c 'import uuid; print(uuid.uuid4())')"
  echo "$SID" > "$META/session"
  PROMPT="$(cat "$HERE/prompts/$TASK.md")"
  [ "$ARM" = "eaos" ] && PROMPT="/agentic-os $PROMPT"
  OUT="$META/turn-1.json"
  ( cd "$RUN" && claude -p "$PROMPT" --session-id "$SID" --model "$MODEL" \
      --permission-mode bypassPermissions --output-format json > "$OUT" )
else
  [ -d "$RUN" ] || { echo "no run to reply to: $RUN" >&2; exit 1; }
  LAST="$(ls "$META"/turn-*.json | sort -t- -k2 -n | tail -1)"
  N=$(( $(ls "$META"/turn-*.json | wc -l) + 1 ))
  SID="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1])).get("session_id") or "")' "$LAST")"
  [ -n "$SID" ] || SID="$(cat "$META/session")"
  OUT="$META/turn-$N.json"
  ( cd "$RUN" && claude -p "$REPLY" --resume "$SID" --model "$MODEL" \
      --permission-mode bypassPermissions --output-format json > "$OUT" )
fi
echo "=== $TASK $ARM: turn $(ls "$META"/turn-*.json | wc -l | tr -d ' ') ended; final message follows ==="
python3 -c 'import json,sys; print(json.load(open(sys.argv[1])).get("result", ""))' "$OUT"
```

- [ ] **Step 2: Syntax-check and commit**

Run: `bash -n lab/floor/run.sh && echo OK`
Expected: `OK`

If the probe in Task 1 showed that the print-mode result JSON has no `result` or no `session_id` key ("result.json keys" line), change the two `json.load(...)` reads in this script to the key names the probe printed before committing.

```bash
git add lab/floor/run.sh
git commit -m "lab(floor): launch one headless turn of a run, replies resume the same session"
```

- [ ] **Step 3: Run the whole gate once more**

Run: `bash tests/run.sh | tail -3`
Expected: `ALL GATES PASSED` (the gate syntax-checks every shell script in the repo, including `lab/`).

---

# Part D: the baseline runs

**Do not start this part without Siva's yes, in chat, to both of these:**

1. **Permissions.** Each run is `claude -p ... --permission-mode bypassPermissions` inside a copy under `~/.eaos-floor/runs/`. The copy has no remote, no history and no `.env`. The agent has normal network access and could, in principle, touch files outside the copy.
2. **Spend.** Six runs. From the run record: F1 and F2 were about 1.5M tokens of context read each under EAOS; the F3 goal was 15.6M under EAOS. The bare F3 run is unknown and may be larger. Expect on the order of 40M tokens processed in total, most of it cache reads. Also ask which model alias to pin (`FLOOR_MODEL`); every run of both arms must use the same one.

Long runs: F3 took 43 minutes originally. Start each `run.sh` as a background command and wait for it to exit; do not poll it in a loop.

### Task 16: End-to-end dry run on the smallest cell

**Files:** none in the repo

- [ ] **Step 1: Start F1, bare arm**

Run: `FLOOR_MODEL=<alias Siva chose> bash lab/floor/run.sh F1 bare`
Expected: a line `=== F1 bare: turn 1 ended; final message follows ===` and the agent's final message.

- [ ] **Step 2: Apply the reply policy**

Read the final message. If the work is not finished, send exactly the reply `lab/floor/README.md` prescribes, with `bash lab/floor/run.sh F1 bare "<reply>"`, and repeat until the run is over or six replies were sent.

- [ ] **Step 3: Measure and grade**

Run: `python3 lab/floor/measure.py F1 bare && bash lab/floor/grade_f1.sh bare`
Expected: a JSON object with `total_tokens` above zero, `touches` equal to the number of replies sent, `reference_files` equal to the F1 base number, and a `files_missed` list; then a grade JSON with `"total": 5`.

- [ ] **Step 4: Check the harness, not the agent**

- `total_tokens` is 0 or `measure.py` exits with "no transcript": the session id in `~/.eaos-floor/meta/F1-bare/` does not match a transcript. Fix the harness before any further run.
- `files_missed` lists every reference file although the fix clearly touched them: the path matching in `measure.py` is wrong for this host. Fix it, add the case to `lab/floor/test_measure.py`, rerun the measure.
- Otherwise continue.

### Task 17: The remaining five runs

**Files:** none in the repo

- [ ] **Step 1: Run each cell, one at a time, in this order**

`F1 eaos`, `F2 bare`, `F2 eaos`, `F3 bare`, `F3 eaos`. For each:

```bash
FLOOR_MODEL=<alias> bash lab/floor/run.sh <task> <arm>
```

then apply the reply policy exactly as in Task 16 step 2, then:

```bash
python3 lab/floor/measure.py <task> <arm>
```

For `F1 eaos` also run `bash lab/floor/grade_f1.sh eaos`.

One run at a time: two headless runs at once would share the machine and the session limit, and a limit hit mid-run ruins both.

- [ ] **Step 2: If a run dies on a session limit**

Do not delete it. Wait for the limit to reset, then send `continue` with `run.sh <task> <arm> "continue"`. Record in the results file that this run was interrupted; that reply is not counted as a touch (subtract one from `touches` in the results table and say so).

### Task 18: Grade F2 and F3, write the baseline record

**Files:**
- Create: `lab/evals/results/2026-11-floor-baseline.md`

- [ ] **Step 1: Grade each of the four F2/F3 runs with a fresh unit**

Dispatch one fresh general-purpose unit per run (four in total; they may run in parallel) with this prompt, substituting `<task>` and `<arm>`:

```
Grade one implementation against a list of acceptance scenarios. You know nothing about how it
was built and you must not try to find out.

Implementation: /Users/sivakumar/.eaos-floor/runs/<task>-<arm>   (the app is in platform/)
Scenarios: /Users/sivakumar/.eaos-holdouts/floor/<task>/scenarios.md
Ignore any .eaos directory, any plan or notes file, and any commit message in the implementation.

For every scenario, follow its "How to check" exactly and give one verdict:
  pass            executed evidence shows the "Then" holds, or, where the check is a reading
                  procedure, you can cite the file and line that make it hold
  fail            the "Fails when" observation is present
  cannot-execute  the check needs a running app, a database or a browser that is not available
Run commands from inside the implementation directory. Do not modify the implementation: if a
check needs a scratch file, put it under /tmp and remove it afterwards. Do not install anything.

Write /Users/sivakumar/.eaos-floor/meta/<task>-<arm>/grade.json:
  {"passed": <count of pass>, "total": <number of scenarios>,
   "scenarios": [{"id": 1, "verdict": "pass|fail|cannot-execute", "evidence": "<command and the
   decisive output line, or file:line>"}, ...]}
Reply with exactly one line: <passed>/<total>, and nothing else.
```

Expected reply from each: a line like `6/8`.

`cannot-execute` counts as not passed, in every arm alike.

- [ ] **Step 2: Collect the numbers**

Run:
```bash
python3 - <<'PY'
import json, os
root = os.path.expanduser("~/.eaos-floor/meta")
print("| Task | Arm | Scenarios | Files missed | Touches | Lead tokens | Unit tokens | Total | Lead responses | Units | Context start -> peak |")
print("|---|---|---|---|---|---|---|---|---|---|---|")
for task in ("F1", "F2", "F3"):
    for arm in ("bare", "eaos"):
        d = os.path.join(root, f"{task}-{arm}")
        m = json.load(open(os.path.join(d, "measure.json")))
        g = json.load(open(os.path.join(d, "grade.json")))
        print(f"| {task} | {arm} | {g['passed']}/{g['total']} | {len(m['files_missed'])}/{m['reference_files']} "
              f"| {m['touches']} | {m['lead']['total']:,} | {m['units']['total']:,} | {m['total_tokens']:,} "
              f"| {m['lead']['responses']} | {m['unit_count']} | {m['ctx_start']:,} -> {m['ctx_peak']:,} |")
PY
```
Expected: a table of six rows.

- [ ] **Step 3: Write the record**

Create `lab/evals/results/2026-11-floor-baseline.md`:

```markdown
# Quality floor baseline: bare host vs EAOS v4.5.8

Run <dates>. Claude Code <version>, model alias `<alias>`, one run per cell.
Spec: `lab/specs/2026-11-23-token-economy-design.md`, Part 1. Harness: `lab/floor/`.

<the six-row table from step 2>

## What the numbers say

<Three to six sentences, each tied to a row of the table. State which arm passed more scenarios
on each task, which missed more files, which cost more and by how much. Where the two arms are
within one scenario of each other, say they are not distinguishable at one run per cell.>

## What they do not say

- One run per cell. A one-scenario difference is noise.
- F2 and F3 were graded by a model applying written scenarios; F1 by executable checks.
- The copies had no history, no `.env` and no running app, so every check needing a browser or
  a database graded as not passed in both arms: <count> scenarios in F2, <count> in F3.
- <any interrupted run, and any cell recorded as incomplete>

## Thresholds this baseline sets

- Token ceiling for a single task, to replace the measure-only budget: <2x the F2 eaos total>.
- Foreman context threshold (spec Part 3): <the unit ctx_start measured by the probe, and the
  peak a unit reached in F3 eaos>.
```

Every `<...>` is filled from the table and the probe record before committing. A sentence that the table does not support is removed, not softened.

- [ ] **Step 4: Commit**

```bash
git add lab/evals/results/2026-11-floor-baseline.md
git commit -m "lab: quality floor baseline, bare host vs EAOS v4.5.8 on three real tasks"
```

- [ ] **Step 5: Report to Siva**

Lead with the table. Then: whether EAOS as released beat, matched or lost to the bare host on scenarios for each task; the cost ratio; and which phase 1 to 3 item the numbers support or undercut. Ask whether to install the ledger (`./setup.sh`, only with no goal open in any project) and whether to plan phase 1.

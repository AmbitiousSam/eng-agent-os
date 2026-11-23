# Host probe: Claude Code facts behind the token-economy spec

Two runs on 2026-11-23, both with model alias `sonnet`, script `lab/scripts/host_probe.sh`.
The second run, on the updated CLI, is the one that counts. The first is kept below it because
the difference between them is itself a finding.

## Run 2: CLI 2.1.323 (updated the same day)

`sonnet` resolves to `claude-sonnet-5-5`; units asked for `haiku` ran `claude-haiku-5-5`.

| # | Fact | Result on CLI 2.1.323 | What it decides |
|---|---|---|---|
| P1 | A unit can start its own unit | **YES**. Two unit transcripts, spawn depths 1 and 2; the inner unit's `PONG` came back through the outer one. | A foreman is possible on this version. |
| P2 | Hooks fire for spawns made inside a unit | **YES**. `Spawns: 2/15`: the nested spawn was counted. | The spawn budget and the ledger both see inside a foreman. |
| P3 | Model can be chosen per spawn | **YES**. | Earned tiers (phase 3) is possible. |
| P4 | The main chat can continue a unit | **YES**, in print mode too. `SendMessage` was used and the unit answered with what it had said before. | A foreman that pauses for a human decision can be continued. |
| P5 | A unit starts with a smaller context | **Only a tool-restricted one.** Lead 48.6k to 55.7k. A `general-purpose` unit: 49.8k. An `eaos-reader` unit (six tools): **5.4k**. | The foreman's saving depends entirely on the foreman being tool-restricted. A general-purpose foreman would save nothing. Whether adding the Agent tool to a restricted unit keeps it small is not measured yet. |
| P6 | Agent tool result carries a token total | **YES**: `totalTokens`, `usage`, `resolvedModel`, `canContinueAgent`. | As before. |
| P7 | `/agentic-os` expands in print mode | **YES**. | The eaos arm of the baseline can be launched headless. |
| P8 | A print-mode session can be resumed | **YES**, same session id; the second turn repeated the first answer's last line. | Replies in Part D work as `lab/floor/run.sh` is written. |

Other observations:

- **The host baseline moved with the CLI version.** A headless lead in an empty project started at
  22k tokens on 2.1.112 and at 49k to 56k on 2.1.323. That is 2.5 times more paid on every
  response, from an update alone.
- Unit transcripts are at `<session-id>/subagents/agent-<id>.jsonl` for both depths, flat: a
  nested unit's file sits beside its parent's. `meta.json` carries `spawnDepth` on this version.
- The print-mode result JSON still has `result` and `session_id`.
- `claude -p` waits three seconds for stdin when none is given; the harness scripts now redirect
  stdin from `/dev/null`.
- Notional cost of the probe turns: $0.32, $0.34, $0.10, and $0.15 for the restricted-unit check.

```
P1 nested spawn       : units=2 depths=[2, 1] -> YES
P2 hooks inside units : Spawns: 2/15 (budget follows units, items and stakes)  (2 = hooks fire for the nested spawn, 1 = only the main chat's)
P3 per-spawn model    : lead=claude-sonnet-5-5 units=['claude-haiku-5-5', 'claude-haiku-5-5']
P4 continue a unit    : SendMessage used=True; FOLLOWUP line=['FOLLOWUP=PONG']
P5 starting context   : lead=55661 units=[49768, 49852]
P6 Agent result fields: ['agentId', 'agentType', 'canContinueAgent', 'content', 'harnessNoteCount', 'harnessSectionHash', 'harnessTailCount', 'prompt', 'resolvedModel', 'status', 'toolsUsed', 'totalDurationMs', 'totalTokens', 'totalToolUseCount', 'usage']
P7 slash command in -p: front door expanded=True
P8 resume in -p       : second turn repeated the first answer's last line DONE=True; kept the session id=True
restricted unit check : lead ctx_start 48628; eaos-reader unit ctx_start 5412, depth 1, model claude-sonnet-5-5
```

Stop rules: P7 and P8 are YES, so Part D can run as written, on this version.

## Run 1: CLI 2.1.112 (Homebrew cask from April 2026)

`sonnet` resolved to `claude-sonnet-4-6` on this version.

This was the installed command-line version when phase 0 began. The spec's host facts had been
read from current documentation; this run showed that none of the foreman's prerequisites held
on the old CLI.

| # | Fact | Result on CLI 2.1.112 | What it decides |
|---|---|---|---|
| P1 | A unit can start its own unit | **NO**. The unit replied `NO-AGENT-TOOL`: it has no Agent tool. | No foreman on this version. Spec Part 3 falls back to the lead loop with the one-verb step. |
| P2 | Hooks fire for spawns made inside a unit | Not testable here (no nested spawn happened). The main chat's spawn was counted: `Spawns: 1/15`. | Open until P1 is YES on some version. |
| P3 | Model can be chosen per spawn | **YES**. Lead ran `claude-sonnet-4-6`, the unit ran `claude-haiku-4-5-20251001` as asked. | Earned tiers (phase 3) is possible. |
| P4 | The main chat can continue a unit | **NO** in print mode on this version: no `SendMessage` tool. | A foreman that pauses for a human decision cannot be continued here; a fresh one must pick up from the board. |
| P5 | A unit starts with a smaller context | Lead 22,175 tokens, unit 10,113. | Holds, but the gap is far smaller in print mode than in the desktop app, where a lead started at 75,914 and a unit at 9,288 (run 17). |
| P6 | Agent tool result carries a token total | **YES**: `totalTokens` and `usage`. | Unit totals could come from the tool result; the ledger reads unit transcripts, which also works. |
| P7 | `/agentic-os` expands in print mode | **YES**. | The eaos arm of the baseline can be launched headless. |
| P8 | A print-mode session can be resumed | **YES**, and it kept the same session id. | Replies in Part D work as `lab/floor/run.sh` is written. |

Other observations:

- The unit's transcript is at `<session-id>/subagents/agent-<id>.jsonl`, as the ledger expects.
  Its `meta.json` has no `spawnDepth` on this version.
- The print-mode result JSON has `result` and `session_id`, the two keys `run.sh` reads.
- A headless lead in an empty project started at 22k tokens. The desktop app's 76k baseline is
  therefore mostly desktop configuration (plugins, connectors, skill lists), which a headless
  baseline run will not carry. Baseline runs through the CLI compare arms fairly against each
  other but understate what the same task costs in the desktop app.
- First attempt, earlier the same day, failed before any model call: the CLI's login had expired
  (HTTP 401).


```
P1 nested spawn       : units=1 depths=[None] -> NO
P2 hooks inside units : Spawns: 1/15 (budget follows units, items and stakes)  (2 = hooks fire for the nested spawn, 1 = only the main chat's)
P3 per-spawn model    : lead=claude-sonnet-4-6 units=['claude-haiku-4-5-20251001']
P4 continue a unit    : SendMessage used=False; FOLLOWUP line=['FOLLOWUP=NO-SENDMESSAGE']
P5 starting context   : lead=22175 units=[10113]
P6 Agent result fields: ['agentId', 'agentType', 'content', 'prompt', 'status', 'totalDurationMs', 'totalTokens', 'totalToolUseCount', 'usage']
P7 slash command in -p: front door expanded=True
P8 resume in -p       : second turn said RESUMED=True; kept the session id=True
unit transcript paths : ['<session-1>/subagents/agent-aece10fdb27b5bd0e.jsonl']
result.json keys      : ['api_error_status', 'duration_api_ms', 'duration_ms', 'fast_mode_state', 'is_error', 'modelUsage', 'num_turns', 'permission_denials', 'result', 'session_id', 'stop_reason', 'subtype', 'terminal_reason', 'total_cost_usd', 'type', 'usage', 'uuid']
```

The three probe turns reported a notional cost of $0.17, $0.08 and $0.06.

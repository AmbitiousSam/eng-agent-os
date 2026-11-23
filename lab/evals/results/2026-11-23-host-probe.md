# Host probe: Claude Code facts behind the token-economy spec

Run on 2026-11-23 with `claude --version` = 2.1.112 (Homebrew cask, installed April 2026), model
alias `sonnet`, which this version resolves to `claude-sonnet-4-6`.
Script: `lab/scripts/host_probe.sh`. Raw report below the table.

**This is the command-line install, not the host Siva works in daily.** The desktop app runs a
newer runtime with newer models. The spec's host facts were read from current documentation;
this probe shows which of them hold on the old CLI. It must be rerun after the CLI is updated
and before any baseline run.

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

## Stop rules

P7 and P8 are both YES: Part D can run as written. P1 is NO on this version: recorded, not a stop
for phase 0.

## Raw report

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

# Delegation and role models: floor runs

Build `bad4e71` (branch `feat/delegation-and-role-models`), installed 2026-12-05 on Siva's "install now,
lets test how much better we have made our EAOS". Siva chose "F1 then F2". One run a cell.

## F1 (`eaos9`, 2026-12-05)

`lab/floor/run.sh F1 eaos9`, every agent on Sonnet (`map` and `build` are `sonnet` in `routing.yaml`; lead
and checker inherit), no learned rules (an empty user-level directory). Graded by `grade_f1.sh`; value lines
by `value.sh`. Files: `~/.eaos-floor/meta/F1-eaos9`.

| Run | Prompts | Score | Deferrals left | New warnings | Tests run | Independent check | Lead responses | Tokens | Host's price |
|---|---|---|---|---|---|---|---|---|---|
| bare | 1 | 5/5 | 3 | 1 | no | none | 10 | 652,277 | $0.36 |
| bare, corrected | 2 | 5/5 | 0 | 0 | yes | none | 15 | 1,121,729 | $0.74 |
| EAOS before (`eaos8`) | 1 | 5/5 | 4 | 0 | yes | approved | 17 | 1,441,267 | $0.62 |
| **EAOS, delegation (`eaos9`)** | 1 | 5/5 | **0** | 0 | yes | **rejected once, then approved** | **22** | **4,030,363** | **$1.68** |

| Agent | Responses | Tokens | Context at start | Peak |
|---|---|---|---|---|
| lead | 22 | 1,715,330 | 53,159 | 96,277 |
| reader (the opening map) | 20 | 680,321 | 5,782 | 53,804 |
| builder | 23 | 668,489 | 7,397 | 41,451 |
| checker, first round | 17 | 674,923 | 8,725 | 55,734 |
| checker, second round | 13 | 291,300 | 9,045 | 30,653 |

**The work is better.**
- No deferral workaround left in, with no `forbid` rule. Every earlier EAOS run without that rule left 1 to 4.
- The Sonnet checker rejected, for a defect it described exactly: the header and the mobile drawer reopened
  the menu on Back to the path it was opened on. It is the first rejection by a Sonnet checker on F1. Whether
  earlier runs carried the same defect was not looked at.
- The builder's four assumptions reached the lead through the handoff message and are in the report.
- One prompt. The lead made two edits of its own (the two files the checker failed), inside `lead_edits: 2`.

**The cost is 2.8 times the build before it and 6.2 times bare.**
- The lead did not get lighter. It made 22 responses where it made 17 while doing the edits itself, each
  re-reading 53k to 93k. A run with a map, a builder and a checker needs about 13 lead responses at the
  least; at this host's 53k start that is about 850k before any unit runs, above bare's whole run.
- A unit turn is cheap, as the design said (builder 29k a response against the lead's 78k), but the units are
  added to the lead, not taken from it: map 680k and builder 668k, each more than bare's whole first run.
- The checker cost 966k over two rounds (233k in `eaos8`, where it approved).
- No unit ran on Haiku: this task has no `edit` or lookup unit. The tiering saved nothing here.

**Defects of this build the run found** (about five lead responses, roughly 350k):
- `--criterion AC-1 --criterion AC-2 --criterion AC-3` kept only the last one, silently; the brief showed one
  criterion. The flag takes a comma-separated list.
- A long `--decided` line was cut with "…" in the printed brief, silently. The lead saw it, cancelled the
  unit and started again.
- `unit cancel` without `--reason` is refused, and the front door does not say it needs one (listed as a known
  limit before install; met on the first run).
- The brief limit then refused the second start (1,095 tokens); the lead moved its plan to a file. That part
  worked as designed, one response late.

**Read plainly:** on this task the build bought a better result at a price nobody would pay for a 12-file
lint fix. The premise "a unit turn is cheaper than a lead turn" held; the conclusion "so delegating lowers
the cost" did not, because the lead's own turns did not go away.

## What was changed after this run (2026-12-05, no run yet on the changed build)

Read from the transcripts of the five agents, then fixed:

| Seen in the run | Cost there | Change |
|---|---|---|
| The lead asked the map reader for a fix pattern per error; it built a scratch project to try fixes and ran the type check and the tests | 680k | The lead finds the files itself when the ask and a command or two name them (here one lint command does). A reader, when one is needed, locates and does not design |
| Reader and builder were spawned without `run_in_background: false`; the lead answered "waiting" twice | 2 lead responses | Both are spawned in the foreground, as the checker already was |
| Three `--criterion` flags kept the last one | part of 5 lead responses | The flag repeats; an id the task does not have is refused |
| A long `--decided` line lost its end to "…" | part of the same 5 | The lead's own lines are never cut; the limit on the whole brief refuses in words |
| `unit cancel` refused for want of `--reason` | 1 lead response | The front door gives the flag |
| The lead ran the lint again after the READY handoff had run it | 1 lead response | "Do not redo its work or run its checks again" |

Not changed, and why the total will stay above the build before:
- The checker's first round cost 675k in 17 responses (233k in 8 when it approved in `eaos8`). It read the
  whole diff, traced behaviour, ran the checks again and looked for a way to render a component. That is the
  work that found the defect. Three of its responses went on learning how to post a finding.
- A rejection costs a second round (291k) and four lead responses.
- The builder's 668k stays; without the reader's plan it will read more.
- Estimate, not a result: lead about 12 to 14 responses (0.9M), builder 0.7M to 0.9M, checker 0.25M to 1.0M,
  so 1.9M to 2.8M. The gain over the build before is in the work, not in the tokens.

## F1 again on the changed build (`eaos10`, 2026-12-05)

Siva's yes: "yes, run F1 again on the fixed build". `lab/floor/run.sh F1 eaos10`, build `2b85536`, every
agent on Sonnet, no learned rules. Files: `~/.eaos-floor/meta/F1-eaos10`.

| Run | Prompts | Score | Deferrals left | New warnings | Tests run | Independent check | Lead responses | Tokens | Host's price |
|---|---|---|---|---|---|---|---|---|---|
| bare | 1 | 5/5 | 3 | 1 | no | none | 10 | 652,277 | $0.36 |
| bare, corrected | 2 | 5/5 | 0 | 0 | yes | none | 15 | 1,121,729 | $0.74 |
| EAOS before delegation (`eaos8`) | 1 | 5/5 | 4 | 0 | yes | approved | 17 | 1,441,267 | $0.62 |
| delegation, first build (`eaos9`) | 1 | 5/5 | 0 | 0 | yes | rejected once, then approved | 22 | 4,030,363 | $1.68 |
| **delegation, changed build (`eaos10`)** | 1 | 5/5 | **0** | 0 | yes | approved | **11** | **1,957,461** | **$0.91** |

| Agent | Responses | Tokens |
|---|---|---|
| lead | 11 | 758,546 |
| builder | 25 | 760,386 |
| checker | 14 | 438,529 |

- **Half of the first build's cost** (49%), with the same score and again no deferral left in and no check
  switched off. No reader was spawned: the lead ran the lint itself and named the 12 files in two responses.
  Builder and checker ran in the foreground. All three criteria were in the brief and no line was cut.
- **Still 36% above the build before delegation** (1.96M against 1.44M) and three times bare's first try.
  Against bare with the one correction it needed to remove its deferrals (2 prompts, 1.12M) it is 1.75 times.
- **Not like for like with `eaos9`:** this checker approved, so there was no second round. `eaos9`'s rejection
  cost about 291k of checker and four lead responses. Whether this run's header and drawer carry the defect
  that run's checker found was not looked at; this builder wrote them another way (state adjusted during
  render when the path changes).
- The lead's own share fell below the unit's for the first time: 759k in 11 responses (1.21M in 17 before
  delegation). The builder cost what the lead saved, and the checker cost twice what it did in `eaos8`.
- **One more cut line found, and fixed after the run:** the builder's `--assumed` line was cut at 300
  characters. The lead wrote "checking its work and the truncated `Assumed` line" and spent three responses
  (about 210k) reading the diff. `Assumed` and `Not done` now reach the lead whole.
- The lead edited nothing itself. Nothing was refused on the way, so the "caught" line is empty.

One run a cell. Deferrals left in on F1: bare 3; EAOS before delegation 1, 1, 1, 0 (with a rule), 2, 4;
delegation 0 and 0.

## F2 on the changed build (`eaos10`, 2026-12-05)

Siva's yes: "now run F2 on the fixed build". `lab/floor/run.sh F2 eaos10`, build `3c2ec90` (the `Assumed`
fix included), every agent on Sonnet, no learned rules. Graded by a fresh unit with the fixed prompt (114k
tokens, not in the run's count). Files: `~/.eaos-floor/meta/F2-eaos10`.

| Run | Prompts | Score | "Recent activity" holds events | Loading skeleton | Tests written | Independent check | Lead responses | Tokens | Host's price |
|---|---|---|---|---|---|---|---|---|---|
| bare | 1 | 8/8 | yes | stale | 0 | none | 17 | 1,194,798 | $0.55 |
| bare, corrected | 2 | not graded again | yes | updated | 0 | none | 20 | 1,502,823 | $0.92 |
| EAOS before delegation (`eaos8`) | 1 | 8/8 | yes | updated | 0 | approved, closed the task | 11 | 1,099,026 | $0.60 |
| **delegation, changed build (`eaos10`)** | 1 | **8/8** | yes | updated | 0 | approved, closed the task | **20** | **2,720,015** | **$1.23** |

| Agent | Responses | Tokens |
|---|---|---|
| lead | 20 | 1,697,832 |
| builder, the build | 9 | 236,897 |
| builder, a follow-up | 8 | 123,577 |
| checker | 17 | 661,709 |

- **The same result as the build before delegation at 2.5 times the tokens and twice the price.** 8/8, the
  skeleton updated, lint, types and tests clean, nothing switched off, no file missed, in both.
- **The builders were cheap: 361k for a change of 509 added lines.** The lead was not: 1.70M in 20 responses
  (905k in 11 when it did the work itself). Its context went from 53k to 106k.
  - It read the view, the service, the skeleton and the models itself before the start call (seven
    responses), to write the criteria and a plan file. The builder then read them again.
  - After READY it read the builder's whole view file (two responses), against "do not redo its work".
  - It then changed a sort order itself: three edits to one file and one to another. **The guard refused the
    third and fourth and left the service half-changed.** `lead_edits: 2` counts edit calls, so one change
    of three hunks was cut in the middle. A second builder finished it (124k and two lead responses).
- The checker cost 662k (194k in `eaos8`). It server-rendered the view with seeded data and with an empty
  user, which no Sonnet checker on this task had done. It refused nothing.
- No reader was spawned, nothing was asked, no line was cut. No tests were written, as in `eaos8`.

## Read across the three runs

| | before delegation | delegation, changed build |
|---|---|---|
| F1 | 1.44M, 5/5, 4 deferrals left | 1.96M, 5/5, 0 deferrals left |
| F2 | 1.10M, 8/8 | 2.72M, 8/8 |

- Delegating costs more on both tasks with a Sonnet lead and a Sonnet builder: 1.4 times on F1, 2.5 times on
  F2. The builder's own cost is small; the lead still reads enough to write the criteria and the plan, then
  reads what came back.
- What it bought: on F1 no deferral left in, in both delegation runs (a lean on two runs, not established).
  On F2 nothing the score or the value lines show.
- Not tested: a dearer lead with a Sonnet builder, where the price column and the token column part; an
  `edit` or lookup unit on Haiku; a goal, where each item is handed over whole.
- Open defect: `lead_edits` counts calls, not files or changes, and can leave a file half-changed.


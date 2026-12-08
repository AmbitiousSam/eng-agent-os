# Factory line stage 1: first runs (2026-12-07)

Build `191427d` (branch `feat/factory-line`), installed. Lean start (`FLOOR_LEAN=1`), Sonnet 5.5, one run per cell.

| Run | Value | Prompts | Lead responses | Units | Tokens |
|---|---|---|---|---|---|
| P1 bare-lean | 13/13 hidden scenarios (blind grade), 31 tests, no 500; left its test server running | 1 | 9 | 0 | 0.31M |
| P1 eaos14-lean | 13/13 (blind grade), 40 tests, no 500; checker looked at 375px in a browser | 1 | 21 | checker 0.42M | 1.35M |
| F1 eaos14-lean | 5/5, no new lint finding, no test newly fails; gate caught one new warning | 1 | 18 | checker 0.31M | 1.03M (eaos13 1.21M, bare 0.49M) |
| F2 eaos14-lean | not graded; ended conditional (375px left to the person, no seeded DB) | 1 | 23 | checker 0.33M | 1.33M (eaos13 1.06M, bare 0.63M) |

Read:
- P1, a new product from an empty repository: same score as bare at 4.4 times the tokens. The goal line did not fire (fewer than 15 planned paths), so this measured the task path.
- Of the 21 lead responses, about 7 are EAOS ceremony: init, reading intake.md, task new, a rules read, a manual `eaos check` that finish would have run, the checker spawn, the report. The checker is 0.42M.
- F1 cheaper than the last build; F2 dearer. Spread between runs is about 1.5 times, so neither moved.
- Defect seen in bare: a server left running, which the EAOS checker then hit by mistake (reported it).

## Cost cuts (same day)

Built: size is covered by a passing test check and, for UI, a passing `eaos see` look (no checker for
size then); scenarios need the checker only where a builder built; `finish --check "<cmd>"`; `finish`
drafts a test check from the repository as it is at the end; a changed .gitignore makes reach unknown only
when it hides work, not tool output; every "look" line prints a complete `eaos see` command.
Front door: intake.md only for a vague ask; scenarios only for a builder's work (7,995 bytes).

| Run | Build | Value | Lead responses | Checker | Tokens |
|---|---|---|---|---|---|
| P1 eaos15 | 4402696 | not graded | 16 | yes (a .gitignore made reach unknown) | 0.87M |
| F1 eaos15 | 4402696 | 5/5 | 20 | yes (critical path: payments) | 1.23M |
| P1 eaos16 | 8129ad8 | not graded; its own look found and fixed an empty result box | 33 | no | 1.73M (7 responses learning `see`, 2 on a missing check) |
| P1 eaos17 | 7454fa7 | **13/13** blind, 27 tests, no 500 | 22 | no | **0.87M** |

Read: P1 went from 1.35M (13/13) to 0.87M (13/13): value held, cost down 36%. Still 2.8 times bare
(0.31M, 13/13). The remaining distance is lead responses (22 against 9), part of it `see` usage (one
`--help`, 4 looks) and part the usual spread. F1's checker ran for a real reason and stays.

## Stage 2 check (S2), 2026-12-07 evening

Build `da53be8` installed (`./setup.sh`). Runs through `lab/floor/queue-run.sh`: the prompt is queued
(`eaos queue add`) and worked by `eaos run` (lean Sonnet sessions, ship at close), started from the
app's Terminal panel. Graded blind on the branch `eaos ship` made.

| Run | Score | Lead responses | Units | Prompts typed | Tokens | Shipped |
|---|---|---|---|---|---|---|
| F1 eaosrun-lean | 5/5 | 15 | 1 checker | 1 | 1.20M | branch, 1 commit, PR text, push commands printed (no remote) |
| F2 eaosrun-lean | 8/8 | 12 | 2 checker runs | 1 | 2.46M | branch, 1 commit, 4 files, PR text |
| F1 stage 1 (eaos15) | 5/5 | 20 | | 1 | 1.23M | |
| F2 recorded (eaos14) | | | | | 1.06M | |
| bare lean | F1 5/5, F2 8/8 | | | 1 | 0.49M / 0.63M | |

What was caught:
- F1: the gate refused a new lint warning the lead left (unused import), fixed before the report.
- F2: the checker refused AC-1: "You're all caught up" showed while a session was booked. Fixed,
  re-checked, approved. The hidden scenarios do not test that case, so the score cannot show it.

Cost: F1 is level with stage 1 (1.20M vs 1.23M, 15 vs 20 responses). F2 cost 2.46M, 2.3x the
recorded EAOS run and 3.9x bare: two checker runs of roughly equal size were about 70% of it.
Score is equal to bare on both.

Runner: one session per ask, no stop, nothing typed after the ask, ship worked on both. Wall time
7.5 and 10 minutes.

`eaos retro` in each run: every line matched (gate refusal kinds, checker 1 of 1, cost and responses
equal to measure.py).

Found:
- The lead's report says "Nothing committed" / "say if I should commit" after the runner already
  committed the change to a branch. The report is written before ship runs; under `eaos run` it
  contradicts the ship lines above it.
- F2's lead also made its own branch (the prompt asks for one), so ship's branch is a second one.

## F2 rerun on `310d1ba` (report knows the runner ships; second checker round reuses scratch)

| Run | Score | Lead responses | Units | Tokens | Wall |
|---|---|---|---|---|---|
| F2 eaosrun2-lean | 8/8 (blind, adds 4 unit tests) | 30 | none | 2.67M | 21 min |
| F2 eaosrun-lean | 8/8 | 12 | 2 checker runs | 2.46M | 10 min |

- Report fix held: the report says the runner commits after it, and the runner's note follows.
- Scratch reuse not exercised: no checker was required. The test check passed and the lead
  looked at the page itself, so the checker-by-evidence rule let it close. The lead spent 13 of
  its 35 tool calls on that look (8 `eaos see`, 5 seeding a throwaway database).
- Same cost either way: the browser look moved from the checker to the lead and cost about the
  same. Lead responses replay the whole context (2.39M of 2.54M was context read again), so a
  long lead is as dear as two checkers. One run a cell; the 12-vs-30 response swing is within
  the spread seen before (11 to 25+).

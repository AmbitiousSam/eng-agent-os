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

## Priced with the cache (2026-12-11)

No new runs. `lab/floor/price.py` re-prices the floor runs on disk from their transcripts with the
price table in `routing.yaml` (as of 2026-12-11): each response on its own model, cache reads at the
hit price, 1h and 5m cache writes apart. Tokens are counted as `measure.py` counts them and match
its `measure.json` on every run. The `-p1` runs are the one-prompt bare runs kept before their
sessions were resumed for the correction; they are priced on the responses `measure.py` counted
then. Every response in every run was `claude-sonnet-5-5`: **no run had an unknown model** and
nothing was left unpriced. All model work is Sonnet 5.5 at $2 in, $10 out, $0.10 cache read, $4
cache write (1h).

| Run | Build | Tokens | Dollars | Hit rate | Lead $ | Unit $ | Host's $ |
|---|---|---|---|---|---|---|---|
| F1 bare, one prompt (`bare-p1`) | v4.5.8 era | 652,277 | $0.36 | 91.8% | $0.36 | $0 | $0.36 |
| F1 bare, corrected (`bare`) | v4.5.8 era | 1,121,729 | $0.74 | 88.6% | $0.74 | $0 | $0.74 |
| F1 EAOS v4.5.8 (`eaos`) | v4.5.8 | 1,406,289 | $0.48 | 95.8% | $0.48 | $0 | $0.53 |
| F2 bare, one prompt (`bare-p1`) | v4.5.8 era | 1,194,798 | $0.45 | 94.8% | $0.45 | $0 | $0.55 |
| F2 bare, corrected (`bare`) | v4.5.8 era | 1,502,823 | $0.82 | 90.3% | $0.82 | $0 | $0.92 |
| F2 EAOS v4.5.8 (`eaos`) | v4.5.8 | 1,556,426 | $0.66 | 93.8% | $0.54 | $0.13 | $0.66 |
| F1 bare-lean | | 489,514 | $0.34 | 91.0% | $0.34 | $0 | $0.34 |
| F1 eaos13-lean | | 1,207,674 | $0.70 | 92.0% | $0.50 | $0.19 | $0.70 |
| F1 eaos14-lean | | 1,033,366 | $0.61 | 91.9% | $0.45 | $0.17 | $0.61 |
| F1 eaos15-lean | stage 1 | 1,232,698 | $0.66 | 92.0% | $0.47 | $0.19 | $0.66 |
| F1 eaosrun-lean | stage 2 | 1,201,444 | $0.97 | 85.9% | $0.63 | $0.34 | $0.97 |
| F2 bare-lean | | 633,143 | $0.44 | 90.5% | $0.44 | $0 | $0.44 |
| F2 eaos13-lean | | 1,058,401 | $0.63 | 91.8% | $0.44 | $0.19 | $0.67 |
| F2 eaos14-lean | | 1,331,102 | $0.82 | 91.8% | $0.59 | $0.22 | $0.82 |
| F2 eaosrun-lean | stage 2 | 2,457,268 | $1.52 | 90.3% | $0.63 | $0.89 | $1.52 |
| F2 eaosrun2-lean | `310d1ba` | 2,666,073 | $1.03 | 95.3% | $1.03 | $0 | $1.03 |

Host's $ is the `total_cost_usd` the host reported at the run's last turn. It equals ours on 12 of
16 runs and is higher on the other four (F1 eaos, F2 bare-p1 and bare, F2 eaos13-lean). Only F1 eaos
was looked into: there the host's own counts show more cache read than the transcript keeps (1.65M
against 1.34M), so the host paid for responses the transcript does not hold. The other three gaps
were not checked and are not explained; F2 bare-p1 also had a failed first turn. On all four, ours
is the lower of the two figures.

EAOS over bare, per task:

| Task | EAOS run | Bare run | Tokens | Dollars |
|---|---|---|---|---|
| F1 | v4.5.8 | bare, one prompt | 2.16x | 1.36x |
| F1 | v4.5.8 | bare, corrected | 1.25x | 0.65x |
| F2 | v4.5.8 | bare, one prompt | 1.30x | 1.47x |
| F2 | v4.5.8 | bare, corrected | 1.04x | 0.81x |
| F1 | eaos13-lean | bare-lean | 2.47x | 2.03x |
| F1 | eaos14-lean | bare-lean | 2.11x | 1.78x |
| F1 | eaos15-lean | bare-lean | 2.52x | 1.92x |
| F1 | eaosrun-lean | bare-lean | 2.45x | 2.81x |
| F2 | eaos13-lean | bare-lean | 1.67x | 1.44x |
| F2 | eaos14-lean | bare-lean | 2.10x | 1.87x |
| F2 | eaosrun-lean | bare-lean | 3.88x | 3.47x |
| F2 | eaosrun2-lean | bare-lean | 4.21x | 2.35x |

Read:
- Counted in dollars, EAOS is dearer than bare by less than tokens say on 10 of 12 pairs. Most of
  EAOS's extra tokens are context read again at a tenth of the input price. What costs is writing
  the cache ($4 a million) and output ($10): a long lead whose context stays cached is cheap per
  token (eaosrun2: 4.21x tokens, 2.35x dollars, 95.3% hit).
- Two pairs go the other way. F1 eaosrun-lean (2.45x tokens, 2.81x dollars) has the lowest hit
  rate of any run, 85.9%, and wrote 165k of cache, the most of any F1 run. F2 v4.5.8 against
  one-prompt bare (1.30x tokens, 1.47x dollars): that bare run read 94.8% from cache.
- Against bare corrected to the same place (two prompts, the v4.5.8-era pair), v4.5.8 was cheaper
  in dollars on both tasks (0.65x and 0.81x) though dearer in tokens.
- The lean comparison still stands at 1.4x to 3.5x in dollars. Units (checkers) are 27% to 35% of
  the dollars on F1 lean runs and 59% on F2 eaosrun-lean.
- One run a cell, as everywhere in this file.

Reproduce: `python3 lab/floor/price.py` (add `--json` for every field; tests: `python3 lab/floor/test_price.py`).

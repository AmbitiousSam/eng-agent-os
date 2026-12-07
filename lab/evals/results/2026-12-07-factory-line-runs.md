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

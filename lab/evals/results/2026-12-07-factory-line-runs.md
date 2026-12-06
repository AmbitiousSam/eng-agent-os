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

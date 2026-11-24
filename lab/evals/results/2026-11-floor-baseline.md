# Quality floor baseline: bare host vs EAOS v4.5.8 (F1 and F2)

Run 2026-11-23 and 24. Claude Code CLI 2.1.323, headless (`claude -p`), model alias `sonnet`
(`claude-sonnet-5-5`), one run per cell. Spec: `lab/specs/2026-11-23-token-economy-design.md`,
Part 1. Harness: `lab/floor/`. Host facts: `2026-11-23-host-probe.md`.

Only F1 (small fix) and F2 (feature) were run. F3 (the goal) was left out on purpose: its two
runs were estimated at 13M tokens and 15M to 30M, against a Claude Pro limit. It is to be run
just before phase 1 is measured.

| Task | Arm | Scenarios | Files missed | Touches | Lead tokens | Unit tokens | Total | Lead responses | Units | Context start -> peak |
|---|---|---|---|---|---|---|---|---|---|---|
| F1 | bare | 5/5 | 0/12 | 0 | 652,277 | 0 | 652,277 | 10 | 0 | 45,522 -> 76,594 |
| F1 | eaos | 5/5 | 0/12 | 0 | 1,406,289 | 0 | 1,406,289 | 19 | 0 | 48,401 -> 87,515 |
| F2 | bare | 8/8 | 0/3 | 0 | 1,194,798 | 0 | 1,194,798 | 16 | 0 | 45,564 -> 90,301 |
| F2 | eaos | 8/8 | 1/3 | 0 | 1,385,908 | 170,518 | 1,556,426 | 18 | 1 | 48,491 -> 90,568 |

Tokens are tokens processed: input, output, cache read and cache creation, summed over every
response of the lead and its units.

## What the numbers say

- **The score does not separate the arms.** Both arms passed every scenario on both tasks.
- **EAOS cost more on both: 2.16 times on F1, 1.30 times on F2.**
- **On F1 the extra cost bought no independent check.** The lead sized the task as toy stakes,
  wrote one criterion and verified it itself. No unit ran. The extra tokens are nine more lead
  responses, each re-reading 48k to 88k of context: the runtime's bookkeeping.
- **On F2 EAOS ran as designed.** Internal stakes, three scenarios, one `eaos-checker` unit that
  started at 7k of context and cost 170,518 tokens (11% of the run), and a close marked
  conditional on a mobile check nobody could perform.
- **EAOS missed one reference file on F2**: it never opened `loading.tsx`, the page's loading
  skeleton. The bare run opened all three.
- **Nobody had to be touched.** All four runs finished on the first prompt.

Recorded beside the score, not part of it:

- F1, deferral workarounds left in the code (a `setTimeout(..., 0)` or microtask that silences
  the rule while the pattern stays): bare 3, EAOS 1. The five F1 checks measure the rule, not the
  quality of the fix. The check was not added after the bare run was seen, since that would have
  moved the target for one arm.
- F2, shape of the work: bare changed one file (390 lines added, 209 removed) and added no query
  and no test. EAOS changed two files, added a model module with three tests, and added one
  database query inside the existing parallel fetch.
- F2, what each run said at the end: bare said it had not run the page in a browser or at phone
  width. EAOS closed conditional on the same gap and named the check to do. Both were honest;
  only EAOS recorded it as state.

## What they do not say

- One run per cell. No difference here is established.
- **Both arms hit the ceiling of the score**, so these two tasks, with these scenarios and this
  model, cannot show EAOS being better and can only show it being costlier. A floor that is
  always met tells you nothing about what is above it.
- F2 was graded by a model applying eight written scenarios, one fresh unit per arm, each shown
  only its own copy. No scenario was graded "cannot execute".
- These are headless CLI runs. A lead started at 46k to 48k here; in the desktop app in
  September it started at 76k. The same tasks cost more there, in both arms.
- The F2 bare run was interrupted once: the computer slept mid-response. It was resumed with the
  fixed reply `continue`, which is not counted as a touch. Its notional dollar cost is inflated by
  the cache being rebuilt after the sleep, so notional cost is not reported; tokens processed is
  unaffected in kind but includes the repeated read.
- Nothing here is about goals. Run 17's evidence for EAOS (acceptance of the whole catching two
  integration defects) is untested by this baseline.

## What this means for the spec

1. **On work that fits one chat, released EAOS is a cost with no measured gain.** That is the
   honest reading of four runs. The spec's gate ("not lower than the bare host") is met; "better
   than the bare host" is not shown.
2. **The largest avoidable cost is lead responses spent on bookkeeping**, not units. F1: 9 extra
   responses for 754k tokens. This is the one-verb step's target (spec Part 3), and it applies to
   single tasks, not only to goals.
3. **A tool-restricted unit is cheap.** The checker started at 7k and peaked at 28k; the lead
   started at 48k. An independent check cost 11% of a feature run.
4. **The floor set needs a task the bare host fails.** F1 and F2 are too easy for this model to
   discriminate. F3, or a task taken from a case where a bare run shipped a defect, is needed
   before any claim of "better".
5. **Sizing decides whether EAOS adds anything.** The same task that drew internal stakes and a
   checker in September drew toy stakes and no checker here.

## Thresholds this baseline sets

- Token ceiling for a single task, to replace the measure-only budget: about 3.1M (twice the F2
  EAOS total). To be revisited when a desktop-app baseline exists.
- Foreman context threshold (spec Part 3): a tool-restricted unit starts at 5k to 7k and reached
  28k in an eight-response check. Whether a restricted unit that also has the spawn tool starts
  that small is still unmeasured.

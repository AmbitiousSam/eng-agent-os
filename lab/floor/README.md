# The quality floor set

Three real synergina tasks replayed in throwaway copies, to judge every token-saving change
(spec: `lab/specs/2026-11-23-token-economy-design.md`, Part 1).

    prepare.sh <task>            build the pristine base copy (once per task)
    run.sh <task> <arm>          start a run: one headless turn
    run.sh <task> <arm> "reply"  send a reply into the same run (one touch)
    measure.py <task> <arm>      tokens, touches, files missed
    grade_f1.sh <arm>            executable grading for F1
    value.sh <task> <arm>        what the run shows beside its score (value.py; tests in test_value.py)

Tasks: F1 small fix, F2 feature, F3 goal. Arms: `bare`, `eaos*`, `delegate*`.

A run is judged by its score and by the lines `value.sh` counts, together: switched-off checks,
deferral workarounds, new lint findings, what it ran as proof, files missed. A run that is
cheaper and worse on any of them has failed (`lab/evals/results/2026-11-value-regrade.md`).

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
- A file read by a bare name after a `cd` made in an EARLIER shell command counts as missed, and so does a file read in a worktree created outside the run directory's parent.
- Files missed treats a path in a git worktree as the same file in the main copy.
- A failed turn (`is_error` true, for example a rate limit) is not counted as a touch.

## Base numbers (recorded 2026-11-23)

    F1 base: lint errors 86 (set-state-in-effect findings 16); type errors 0; tests 302 passed, 0 failed; reference files 12
    F2 base: lint errors 86 (set-state-in-effect findings 16); type errors 0; tests 302 passed, 0 failed; reference files 3
    F3 base: lint errors 86 (set-state-in-effect findings 16); type errors 0; tests 309 passed, 0 failed; reference files 23

F1's prompt names 16 errors, as run 14's did; that count is true at the base commit. The three
base copies take 4.2 GB under `~/.eaos-floor/base/`.

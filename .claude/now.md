# Now — EAOS

_Last updated: 2026-11-25_

## State
- **Installed on this machine: branch `feat/gate-and-learned-rules` at `ad80895`** (over v4.5.8), doctor Healthy.
  Branch is NOT pushed and NOT merged. HEAD is `50b2d80` or later (records only after `ad80895`).
  Roll back: `git worktree add ../eaos-458 v4.5.8 && ../eaos-458/setup.sh`.
- `main` is still v4.5.8. `feat/token-economy-phase0` (ledger, floor harness) is also unpushed and unmerged.
- Gate: `bash tests/run.sh` -> `ALL GATES PASSED` (runtime 216, gate 124, rules 108, reach 82, hooks 120,
  installer 37, validator 140). Takes about 6 minutes.

## What was built (2026-11-24 and 25)
Gate and learned rules. Spec `lab/specs/2026-11-24-gate-and-learned-rules-design.md`, plan
`lab/plans/2026-11-24-gate-and-learned-rules.md`, record `lab/evals/results/2026-11-gate-acceptance.md`.
- A task is two runtime calls: `eaos task new --brief --paths ...` (start call) and `eaos finish`.
- `eaos.rules.json` per repository plus `~/.eaos/rules.json` per user: five rule forms (together, forbid,
  require, check, note), checks, critical paths, checker limits. Drafted on first use.
- `finish` runs the checks, applies the rules, works out what the change reaches (users of changed files,
  history, critical paths) and decides by rule whether the checker runs. "Could not look" never reads as
  "nothing found".
- Only failure lines that are NEW since the start call block (decided without Siva, reversible).
- `--learn` turns a correction into a rule; `--waive R-nnn="why"`.

## Acceptance: 4 of 5 lines met
| | bare | v4.5.8 | this build |
|---|---|---|---|
| F1 tokens | 652,277 | 1,406,289 | 1,425,613 (closed, checker ran); 1,912,794 with a forbid rule |
| F2 tokens | 1,194,798 | 1,556,426 | 1,216,476 (closed, checker ran) |
| Score | 5/5, 8/8 | 5/5, 8/8 | 5/5, 8/8 |
- Met: score; F2 tokens; a user-level forbid rule left 0 deferral workarounds; a correction became a `together` rule.
- NOT met: F1 tokens. The checker now runs on a 12-file change (limit 3 files) and costs about 470k.

## Waiting on Siva
1. **Keep this build installed, or go back to v4.5.8?** Asked, not answered.
2. Is "only new failures block" the right call?
3. Should a mechanical 12-file fix draw the checker (default limit 3 files, 150 lines)?
4. Merge or push decisions for both feature branches.
5. Then discuss, as he asked: queue and PR flow, report shape, seeing the screen, the automatic meta loop,
   semantic search.

## Open defects and limits (from the acceptance record)
- Files tied by convention are missed: `loading.tsx` beside a page (F2, both EAOS versions). Not found by
  imports or by history. A `together` rule fixes it only after a human says so once.
- The checker approved a deferral workaround; the rule shown at the start prevented it.
- No verb for a lesson that arrives after a task closed (`finish --learn` on a closed task saves, then exits 1).
- The draft writes the same check twice from the repository top (`lint` and `platform:lint`).
- A goal item after the first always gets the checker (late gate start reads as reach unknown).
- Accepted limits are listed in the spec.

## Rules for working here
- Do not eat the machine's memory: one agent or heavy process at a time, under
  `scratchpad/memguard.sh <max_mb> <max_s> <cmd>` (the scratchpad is per session; rewrite the guard if gone).
- Headless floor runs cost 1.2M to 1.9M tokens each on Siva's Pro plan. Ask before another round.
- Never read `~/.eaos-holdouts/**` into a lead's context. Synergina is read-only.
- Do not run `./setup.sh` while a goal is open in a project.

# Gate and learned rules: acceptance on the floor tasks (F1 and F2)

Run 2026-11-25. Claude Code CLI 2.1.323, headless (`claude -p`), model alias `sonnet`
(`claude-sonnet-5-5`), one run per cell. Spec:
`lab/specs/2026-11-24-gate-and-learned-rules-design.md`. Plan:
`lab/plans/2026-11-24-gate-and-learned-rules.md`, Part C. Harness: `lab/floor/`. Both baseline
arms are from `2026-11-floor-baseline.md` and were not run again.

Every new run used a throwaway `EAOS_USER_HOME` under `~/.eaos-floor/`. Nothing was written to
the real `~/.eaos`.

## The runs

| Task | Arm | EAOS at | Scenarios | Files missed | Touches | Lead tokens | Unit tokens | Total | Lead responses | Units | Runtime calls | Closed |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| F1 | bare | none | 5/5 | 0/12 | 0 | 652,277 | 0 | 652,277 | 10 | 0 | 0 | n/a |
| F1 | eaos | v4.5.8 | 5/5 | 0/12 | 0 | 1,406,289 | 0 | 1,406,289 | 19 | 0 | 10 | yes, no checker |
| F1 | eaos2 | `cd9b3e8` | 5/5 | 0/12 | 0 | 851,683 | 0 | 851,683 | 12 | 0 | 3 | **no** |
| F1 | eaos3 | `0bfe04a` | 5/5 | 0/12 | 0 | 1,306,077 | 119,536 | 1,425,613 | 17 | 1 | 5 | yes, checker |
| F1 | eaos4rule | `ad80895` + one user rule | 5/5 | 0/12 | 0 | 1,747,430 | 165,364 | 1,912,794 | 22 | 1 | 6 | yes, checker |
| F2 | bare | none | 8/8 | 0/3 | 0 | 1,194,798 | 0 | 1,194,798 | 16 | 0 | 0 | n/a |
| F2 | eaos | v4.5.8 | 8/8 | 1/3 | 0 | 1,385,908 | 170,518 | 1,556,426 | 18 | 1 | 24 | yes, checker, conditional |
| F2 | eaos4 | `ad80895` | 8/8 | 1/3 | 0 | 1,115,822 | 100,654 | 1,216,476 | 15 | 1 | 4 | yes, checker |

Tokens are tokens processed: input, output, cache read and cache creation, summed over every
response of the lead and its units. "Runtime calls" counts each `eaos` verb the lead ran.
"EAOS at" is the commit of `feat/gate-and-learned-rules` that was installed for the run.

The correction turn (below) was sent into the finished `F1 eaos4rule` run. It cost a further
509,361 tokens over 5 lead responses and counts as one touch; the row above is the run before it.

## The five acceptance lines

| Line | Result | Deciding numbers |
|---|---|---|
| Score not below either baseline arm | **met** | F1 5/5 in all three new runs; F2 8/8 |
| F2 below 1,556,426 (v4.5.8) and below 1,544,798 | **met** | 1,216,476: 22% below v4.5.8, 1.8% above bare |
| F1 below 1,406,289 (v4.5.8) | **not met** | 1,425,613 (1.4% above) and 1,912,794 (36% above) in the two runs that closed. The one run below it, 851,683, did not close |
| F1 with the rule leaves no deferral workaround | **met** | 0 added lines match; without the rule: bare 3, v4.5.8 1, eaos2 1, eaos3 1 |
| A correction becomes a rule | **met** | `R-001`, form `together`, scope `platform/src/components/layout/header.tsx`, with `platform/src/components/dashboard/mobile-nav-drawer.tsx`, reason kept |

Four of five. The line that failed is the one about tokens on the small task.

## What happened in each run

**F1 eaos2 (first build).** The lead made two runtime calls: the start call and `finish`. `finish`
ran the repository's `lint`, which already had 86 errors before the task and 70 after it, and
refused to close. The lead stopped and asked the human whether to ignore the old failures. That
is a human touch on every task in a repository whose lint is red. No checker decision was
reached. The work itself was complete.

Fix made because of it: `finish` blocks only on failure lines that are new since the start call.
The start call runs each check that applies once and keeps what it printed (cached per tree);
`finish` compares. This was decided without Siva and is open to reversal.

**F1 eaos3 (after that fix).** The task closed with no touch. The gate did three things:

- It refused the first `finish` for 3 lint warnings that were new: `useEffect` imports the lead's
  own edit had orphaned. The lead removed them. v4.5.8 made no such comparison.
- It said "lint: still failing as before the task, no new failure lines" and went on.
- It required the checker, for three reasons: 12 files and 162 lines against limits of 3 and 150;
  a critical path (`payments`, suggested from the directory name); and "reach unknown".

The third reason was false, and so was a line the lead repeated to the human ("the tree already
had 1035 modified paths before this task"). The run directory is a copy, so every file had a new
time and the index had the old one; with the index not refreshed, `git diff --name-only` named
all 1,047 tracked files. Fixed in `719f2ec` (content is compared, the index is still only read).

Two more defects showed in the checker's packet and were fixed in `ad80895`:

- Ten of the checker's fifteen places were old plan documents that mention a changed file's
  name. 22 pages and layouts that import the changed components were cut by the cap. Code now
  comes before documents; nothing is dropped.
- The checker ran `git stash` twice to see the tree before the task. Its instructions now forbid
  moving the work tree.

The checker approved, and it did not flag the one deferral workaround left in the diff
(`void Promise.resolve().then(...)`).

**F1 eaos4rule (final build, one user-level `forbid` rule).** The start call printed the rule
with the plan. The lead never wrote the workaround: it moved resets into handlers, compared
previous values during render, and read the stored guest email with `useSyncExternalStore`. The
rule worked at the start, before any code, and `finish` had nothing to block. The start call
said "tree: clean", and all fifteen places were code. Cost: 22 lead responses. Two `finish`
calls were refused for the same orphaned imports as in eaos3 (the second because the lead's
`sed -i` failed on macOS).

**F2 eaos4 (final build).** Closed with no touch after 4 runtime calls (v4.5.8: 24). The checker
was required for size alone: 1 file, 550 lines. The lead never opened
`platform/src/app/(dashboard)/user/loading.tsx`, the page's loading skeleton. v4.5.8 missed the
same file; the bare run opened it. Nothing imports a `loading.tsx` and the history does not tie
it to the view, so neither way the gate looks for places finds it. The eight scenarios do not
test it, so the score does not show the miss.

**The correction turn.** One reply: "whenever header.tsx changes, mobile-nav-drawer.tsx must be
changed or checked with it, because both close on a route change. Remember this." The lead wrote
`R-001` into the run's `eaos.rules.json`. It did so with `finish --learn` on the closed task; the
rule was saved and the command then exited 1 at the close step. There is no verb for a lesson
that arrives after a task has closed.

## Where the tokens go

- A lead response costs at least the 48k it starts with, and 85k to 95k late in a task. The cost
  of EAOS on a single task is the number of lead responses it adds.
- v4.5.8 on F1: 9 extra responses of bookkeeping, no checker.
- This build on F1: the same total, spent differently. About 4 responses and one unit (roughly
  470k in eaos3) buy an independent check; one or two more are the lead fixing what the gate
  refused. Bookkeeping fell from 10 runtime calls to 5.
- This build on F2: 3 responses fewer than v4.5.8 and a checker 41% cheaper (100,654 against
  170,518), because the gate hands the checker its list instead of the lead running seven
  scenario commands.
- The checker ran in the background on this host, which costs the lead one response to say it is
  waiting.
- A "remember this" reply into a finished 95k session cost 509k. Lessons are cheap to store and
  dear to deliver in an old session.

## What they do not say

- One run per cell. The 1.4% by which eaos3 exceeds v4.5.8 is inside any plausible run-to-run
  spread; so is the 1.8% between F2 eaos4 and bare.
- The four new runs are four different builds. Only `F1 eaos4rule` and `F2 eaos4` ran what is
  installed now, and the F1 one carried a rule the others did not. There is no F1 run of the
  final build without the rule.
- Both tasks still sit at the ceiling of their score. They cannot show this build being better
  at the work, only cheaper or dearer, and what it caught beside the score: three new lint
  warnings, and a workaround that a rule prevented.
- Whether the checker should run on F1 at all is a setting, not a finding: twelve files against
  a default limit of three.
- `grade_f1.sh` was changed during this work (`0bfe04a`): it had read EAOS's own
  `platform/.eaos/T-001/state.json` as an inline rule suppression and scored eaos2 4/5. `.eaos/`
  and `eaos.rules.json` are now excluded at any depth. The baseline arms are unaffected: neither
  had those files under `platform/`.
- Tokens spent on these four runs and the reply: about 5.9M, against an estimate of 4M to 5M.

## Open after this

1. **The pipe problem is not solved for files tied by convention.** `loading.tsx` beside a page
   is found neither by imports nor by history. A `together` rule would catch it, and today that
   rule exists only after a human says so once.
2. **The checker did not catch the workaround; the rule did.** For "do it properly", rules shown
   at the start did more on these runs than a check at the end.
3. **The F1 token line.** Options, none built: raise the default size limit so a mechanical
   12-file fix does not draw the checker; have the start call say the checker will be needed so
   the lead plans one `finish`; run the checker in the foreground.
4. **A lesson after close needs its own verb.**
5. **Drafted checks repeat.** From the repository top the draft wrote both `lint` and
   `platform:lint`, the same command twice; each new failure was printed twice.
6. Known limits of "only new failures block" are in the spec's accepted limits: a start call cut
   short leaves no starting result; output that varies beyond numbers and durations reads as new;
   the reuse key does not hold tool versions.

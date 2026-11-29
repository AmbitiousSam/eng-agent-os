# What the floor runs show beside the score

Re-grade of 2026-11-29. No model was run and no tokens were spent: every number comes from files
the ten runs left on disk (their diffs, lint, type and test reports, transcripts and EAOS state).
Tool: `lab/floor/value.sh <task> <arm>`, which writes `value.json` beside each run's `grade.json`.

## Why

Siva, 2026-11-29: "going cheap, should not effect the value right. we need to be valuable."

The score cannot show value. F1 is 5/5 and F2 is 8/8 for every arm, the bare host included, so
every comparison so far could only come out "same, cheaper or dearer". This counts what the
score leaves out.

## What is counted

| Line | How | What it cannot say |
|---|---|---|
| Switched off | Lines added that carry `eslint-disable`, `@ts-ignore`, `@ts-expect-error` or `@ts-nocheck`, less such lines removed in the same file | Whether a given one was justified |
| Deferrals | Lines added with a zero timeout, a microtask or a resolved promise, less such lines removed in the same file | A deferral written across several lines; whether one is legitimate |
| New lint findings | eslint's report against the base commit's, per file and rule | Rules the project does not have |
| Ran its own proof | lint, types, tests or build named in a shell call, or kept by the EAOS runtime as a check | Whether the result was read |
| Independent check | Units by type, from the host's record of each unit | Whether the check was any good |
| Files missed | Reference files never opened or named in a shell command (`measure.py`) | Whether the file was read: `wc -l` on it counts |
| Reference left unchanged | Files the reference solution changed and the run did not | Whether another correct design needs to change them |
| Human | Replies needed; words in the last report | Whether the report can be trusted |

## F1: fix 16 lint errors (12 files)

| Run | Score | Switched off | Deferrals | New warnings | Ran | Independent check | Files missed | Diff | Report words | Tokens |
|---|---|---|---|---|---|---|---|---|---|---|
| bare | 5/5 | 0 | **3** | **1** | lint, types | none | 0/12 | +73 -60 | 221 | 652,277 |
| EAOS v4.5.8 | 5/5 | 0 | 1 | **1** | lint, types, tests | none | 0/12 | +96 -73 | 338 | 1,406,289 |
| gate, first build (did not close) | 5/5 | 0 | 1 | **1** | lint, types, tests | none | 0/12 | +86 -63 | 314 | 851,683 |
| gate, after the fix | 5/5 | 0 | 1 | 0 | lint, types, tests | checker | 0/12 | +98 -64 | 212 | 1,425,613 |
| gate with one `forbid` rule | 5/5 | 0 | **0** | 0 | lint, types, tests | checker | 0/12 | +108 -80 | 174 | 1,912,794 |
| delegate | 5/5 | 0 | 1 | 0 | lint, types, tests | none | 0/12 | +103 -80 | 300 | 580,950 |
| delegate2 | **4/5** | **4** | 0 | 0 | lint, types | none | 0/12 | +63 -48 | 198 | 284,915 |

No run added a lint error or a type error, failed a test (302 pass in all), changed a file
outside the twelve, or needed a reply. The `forbid` row is the run before its correction turn.

The new warning is the same one each time: an import left unused in `user-profile-client.tsx`
by the run's own edit.

## F2: reorganise the user dashboard (3 reference files)

| Run | Score | Loading skeleton updated | Reference left unchanged | Files missed | Switched off | New lint findings | Tests | Test files added | Files changed | Diff | Ran | Independent check | Report words | Tokens |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| bare | 8/8 | **no** | 2/3 | 0/3 | 0 | 0 | 302 pass | 0 | 1 | +390 -209 | lint, types | none | 369 | 1,194,798 |
| EAOS v4.5.8 | 8/8 | **no** | 1/3 | 1/3 | 0 | 0 | 305 pass | 1 (3 tests) | 4, 2 new | +408 -166 | lint, types, tests | checker | 335 | 1,556,426 |
| gate, final build | 8/8 | **no** | 2/3 | 1/3 | 0 | 0 | 302 pass | 0 | 1 | +346 -204 | lint, types, tests | checker | 302 | 1,216,476 |

No run needed a reply.

**Every run left the page's loading skeleton stale, the bare host included.**
`platform/src/app/(dashboard)/user/loading.tsx` draws grey boxes in the shape of the old page: a
banner, four stat cards, two rows of content cards. The task reorganises the page into three
sections. The reference commit rewrote the skeleton to match; none of the three runs touched it.

"Files missed 0/3" for the bare host was a false comfort, and an earlier draft of this record
read it as "the bare host opened it". It did not read it. It ran `wc -l` on it once, which the
count takes for looking. All three leads had the file's name in a directory listing on screen.

The other file left unchanged, `user-dashboard.service.ts`, is a design choice: the reference
added a query, and two runs chose not to ("do not slow the page").

## Line by line: the installed build against the bare host

| Line | Result | Numbers |
|---|---|---|
| Deferral workarounds left in (F1) | better | 1 against 3; 0 with a `forbid` rule |
| Own edit left a new warning (F1) | better | 0 against 1. The gate refused `finish` until the lead removed the unused imports |
| Ran the tests | better | Both tasks. The bare host ran lint and types and never the tests |
| An independent check ran | better | Both tasks; none in the bare runs. It approved the one deferral left in F1 |
| Loading skeleton brought in line with the new page (F2) | same, **all failed** | No arm did it |
| Tests written (F2) | worse than v4.5.8, same as bare | 0; v4.5.8 wrote 3 |
| Score, switched-off checks, lint errors, type errors, tests passing, replies | same | |
| Report length | same | 212 and 302 words against 221 and 369 |
| Tokens | **worse on F1**, same on F2 | 2.2 times and 1.02 times |

Four lines better, none worse on the work, tokens worse.

## What this says

- **The bare host's F1 result is not as clean as 5/5 reads.** It left three deferrals and one
  orphaned import, and it never ran the tests. A reviewer would have sent it back.
- **The one F1 run with nothing to send back is the gate with a `forbid` rule**: no deferral, no
  switched-off check, no new warning, tests run, checker ran. It cost 2.9 times bare. That is
  the price of the value today, and somebody had to write the rule first.
- **The gate, not the lead, removed the new warning.** Both builds whose `finish` compares
  against the start left 0; both without that comparison left 1. The delegate runs also left 0
  with no gate, so on one run a cell this is a pattern, not a proof.
- **Rules at the start changed the work; the checker did not.** The checker approved the
  deferral in the run without the rule. Same finding as the acceptance record, now with the
  bare number beside it.
- **F2 is a task the bare host gets wrong, and so does EAOS.** A stale loading skeleton is a
  visible defect: the page flashes the old layout before the new one. Seeing the file's name was
  not enough for any lead. Nothing in EAOS today ties a file to another by convention, and the
  eight hidden scenarios do not test it, so the 8/8 hid it in every arm.
- **delegate2 is the worst run on the table,** and the cheapest. The score caught it only
  because F1's grader happens to test for switched-off checks.

## What it does not say

- One run a cell. No difference here is established.
- Every line is a count of text or of a tool's report. Nothing here judges whether a fix is
  right in the browser. delegate2's own report doubted three of its fixes (a fetch that may fire
  twice); no grader checks that in any arm.
- F2's skeleton is the one place found so far where the bare host fails outright. One file in
  one task. If EAOS came to update it, that would be the first line where it succeeds and the
  bare host does not.
- Whether a report can be trusted without opening the diff is Siva's to judge. Word counts are
  the only thing measured.
- The first gate build never closed, so its row is work in progress graded as it stood.

## What follows

1. The grader for every later run is the score and these lines together. A run that is cheaper
   and worse on any of them has failed.
2. Next work: files tied by convention (`loading.tsx`), where every arm fails, and a checker
   that approves a workaround.
3. The floor set needs more tasks the bare host gets wrong. Candidates are in what Siva has had
   to correct in real work; that needs him.

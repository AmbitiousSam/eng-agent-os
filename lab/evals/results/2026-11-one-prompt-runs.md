# One prompt to done: the proof runs

Runs of 2026-11-30 for `lab/specs/2026-11-30-one-prompt-to-done-design.md`, each with Siva's yes.
Build under test: `feat(report): the ask kept in the asker's words, the checker closes the task,
cost on every report` and the three small fixes after it, installed, doctor Healthy, gate
`ALL GATES PASSED`.

Bare's side of the comparison is in `2026-11-cost-to-done.md`.

## Step 5: an Opus checker that has the ask

Checker only. Fresh copy of the F2 base under the new build, the morning's diff of 2026-11-29
applied (snapshot `7bbc90dce4b3`), the ask kept from a transcript holding the task's prompt, and
the brief handed over exactly as `finish` printed it. Pass was fixed beforehand: it fails the
"Recent activity" section. Files: `~/.eaos-floor/meta/F2-opusask`.

| Checker | Had the ask | "Recent activity" holds no events | Stale skeleton | Verdict | Tokens |
|---|---|---|---|---|---|
| Sonnet, 2026-11-29 morning | no | not seen | passed | APPROVE | 127,304 |
| Sonnet | yes | not seen | passed | REJECT, doubtful reason | 164,666 |
| Opus | no | not seen | **failed** | REJECT | 282,696 |
| Opus, new build | **yes** | **failed** | **failed** | REJECT | 252,510 |

**Passed.** Its words on AC-1: "The asker named recent activity as one of three organising
sections, and only its heading was delivered." It rendered the view with data and read what the
section held: counts, links and the team card, with the recent applications under "Job search".
That is the defect of hidden scenario 4, which no checker had seen in three tries.

Also from this run:

- It found a second defect in the same criterion: a session that ended 25 minutes ago is still
  first in "Next up" as "coming up soon", with a Join button.
- It did not close the task. On REJECT the new brief tells it not to run `finish`, and it did not.
- **It did not repeat the overflow finding of the earlier Opus run.** It measured 320 px at 320 px
  with ordinary data and passed AC-2. The earlier run measured 590 to 616 px with a long title.
  The two are not in conflict, but only one of two Opus checkers tried a long title. A checker's
  finds are not the same from run to run.
- The two catches were written to the task's state as they were recorded, for the report's
  "Caught before you saw it" line.

One run. The person who designed the ask line had read scenario 4; the checker's brief was
printed by the runtime, not written for this test.

## Step 4: one full F2 run on the new build, lead on Sonnet, checker on Opus

`lab/floor/run.sh F2 eaos6oc` with `lab/floor/agents/eaos6oc.json` (the installed checker text
with `model: opus`). A probe beforehand confirmed that such a definition puts the checker on Opus
while the lead stays on Sonnet. Graded by a fresh unit with the fixed prompt, as every F2 run.
Files: `~/.eaos-floor/meta/F2-eaos6oc`.

| Run | Prompts | Score | "Recent activity" holds events | Loading skeleton | Tests written | Independent check | Lead responses | Tokens | Host's price |
|---|---|---|---|---|---|---|---|---|---|
| bare | 1 | 8/8 | yes | stale | 0 | none | 17 | 1,194,798 | $0.55 |
| bare, corrected | 2 | not graded again | yes | updated | 0 | none | 20 | 1,502,823 | $0.92 |
| EAOS before (`eaos5`), Sonnet checker | 1 | 7/8 | **no** | stale | 5 | approved | 14 | 1,253,617 | $0.58 |
| **EAOS new build, Opus checker** | 1 | 8/8 | yes | **stale** | 4 | rejected once, then approved | 13 | **2,439,451** | **$1.67** |

Where the new run's tokens went: lead 1,046,359 in 13 responses; checker, first round, 469,979 in
15 responses; checker, second round, 923,113 in 22 responses. Price: Sonnet $0.53, Opus $1.13.

### What worked

- **One prompt, and the report has the new shape.** It opens with the ask in the asker's words,
  then one line for each thing asked, and ends with prompts, what was caught, and cost.
- **The criteria were written as what the person sees, one for each thing named.** AC-3 reads
  "'Recent activity' section shows upcoming sessions (with join link and Calendar link), recent
  applications, and unread notifications". The run before wrote "organised into three sections".
  The section now holds events, and hidden scenario 4 passes.
- **Closing took three lead responses where it took five.** `finish`, the checker in the
  foreground, the report. The checker closed the task itself; there was no "waiting" response and
  no second `finish`. With one rejection in between, the whole run still took 13 lead responses
  against 14 before; without it the count would have been 11.
- **The checker's catch reached the report**, from the task's state.

### What did not

- **The skeleton is stale again.** This Opus checker answered "not relevant: imports only
  Skeleton, not in the diff". Two Opus checkers on another tree failed the same file. Three Opus
  runs, two catches.
- **Mobile was not looked at.** This checker wrote "no browser tooling here" and closed the
  criterion as needing a person; the task closed conditional. Both earlier Opus checkers opened
  headless Chrome on the same machine.
- **It cost twice bare and more than bare with its correction, on tokens and on price.** The
  checker is now 57% of the run. The second round cost twice the first: after a one-line fix it
  checked everything again from nothing.
- The one thing it rejected (recent applications missing from the job-search section) came from
  the lead's own criterion, not from the ask.

### Read plainly

On this task the new build does not earn its cost. It reaches in one prompt what bare reached in
one prompt (8/8, stale skeleton), adds four tests and an independent check, and costs 2.0 times
the tokens and 3.0 times the price. Bare with one correction fixed the skeleton for less.

What the build itself added is cheap and did what it was built for: the lead's side fell (1.05M
with a rejection in it, against 1.13M without), and the misreading that failed the last run did
not happen. What is dear is the Opus checker, and above all its second round.

### What this points at next (not built, not approved)

1. **A second round that does not start from nothing.** The lead can continue the same checker
   (the host keeps a unit and its context addressable) with "these files changed, AC-2 was the
   failure", in place of a fresh one that re-derives every verdict. The second round was 923k of
   the run's 2.44M.
2. **The skeleton needs something specific and early**, as before: a note or `together` rule for
   `loading.tsx` beside a page. No checker, on either model, catches it reliably.
3. The checker's model stays inherited. On Sonnet it is cheap and misses; on Opus it judges, at
   this price. Which of the two a real task gets is decided by the model of the session.

One run a cell.

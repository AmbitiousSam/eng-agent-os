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

## The second round, and files tied by convention (2026-11-30, evening)

Siva's yes: "yes, build the second-round fix and add the skeleton rule but remember that this tool
is for global not just me or synergina work", then "yes, install and run the two tests". Both were
built as mechanisms of the runtime, with no synergina path in them:

- **Second round.** A checker asked again after a fix is told, by `finish`: what the check before
  failed, which files changed since (two git trees of the work tree, made with an index of their
  own), the `git diff` command for exactly that, and to judge again only what failed and what
  those changes touch. A fresh checker on any host can use it; nothing depends on continuing one.
- **Tied by convention.** `eaos_reach.py` knows two conventions that hold in any repository that
  uses the framework: a route's `loading.*` beside `page.*`, and `X.stories.*` beside `X`. The
  start call names the tied file with the reason; `finish` says when it did not change; the
  checker gets it as a place with that reason. Only the first has a failing case behind it.

### Test 1: the second round alone, on Opus. Passed.

The tree and the state of the morning's full run at its second round were rebuilt (the first
round's verdicts in the first checker's own words, the lead's own fix; same snapshot
`8a27f9db611e`), and the brief `finish` printed was handed to one Opus checker.
Files: `~/.eaos-floor/meta/F2-round2`.

| | Morning's second round | With the second-round brief |
|---|---|---|
| Tokens | 923,113 | **198,593** |
| Responses | 22 | 9 |
| What it judged again | everything | AC-2 (the failure), both scenarios, the places |
| What it left standing | nothing | AC-1, AC-3, AC-4, AC-6, as told |
| Stale skeleton | verified, "not relevant" | **failed**: rendered it, "still draws the old dashboard" |

The pass line was half of the morning's cost; it came in at 21%. The skeleton is the second
result: the same tree, the same model, and this time the place carried its reason ("drawn in the
shape of the page, so a change to the page's layout belongs there too").

### Test 2: one full F2 run on Sonnet (`eaos7`). The skeleton was updated; the task did not close.

Files: `~/.eaos-floor/meta/F2-eaos7`.

- **The tie did its work at the start.** The start call printed the line; the lead's next words
  were "Loading skeleton moves with layout. Read it.", and `loading.tsx` is in the diff (14
  lines). No lead had touched it in five earlier runs.
- **The task stayed open, and the run cost 2,229,900 tokens ($0.89) in 20 lead responses.** A
  defect of the morning's build, found here:
  1. After the first REJECT the lead did not start a new checker: it continued the old one, which
     the host runs in the background, and spent five responses asking for status.
  2. The checker now runs `finish` itself. When anything was still unanswered, `finish` asked
     again, dropped every place verdict and reset its count of started units. The same checker
     could then never satisfy it. A second checker met the same wall.
- **Changing the skeleton brought 15 false places**: the search for files that use `loading.tsx`
  found other routes' files of the same name. The checker had to answer for each.
- Not graded against the hidden scenarios: the run did not finish.

### Fixed the same evening (`fix(gate): asking again for the same code keeps the verdicts given...`)

- Asked again for the same code, rules and places, `finish` keeps what was answered and names
  what is missing.
- A verdict answers the question only if it was recorded after a checker was started since the
  question; `finish` says so when none was.
- The brief asks for a new checker, not a continued one.
- A file the framework finds by name is not searched for users.

Gate: `ALL GATES PASSED`. Installed, doctor Healthy.

### Where this leaves the claim

- Proven on one run each: the second round at a fifth of its cost; the skeleton updated by the
  lead when told at the start; the skeleton failed by the checker when the place carries its reason.
- **Not proven: a full run on the fixed build that closes.** The one full run of this build did
  not. One more full F2 run is needed, and is Siva's to approve.
- The morning's build, installed for about ten hours, had the closing defect. It shows only when
  a checker closes a task with something still unanswered, or is continued instead of started.

## The full run on the fixed build (`eaos8`, 2026-11-30, night)

Siva's yes: "yes, run the full F2 run on the fixed build". `lab/floor/run.sh F2 eaos8`, lead and
checker on Sonnet, build `a5fb390` installed. Graded by a fresh unit with the fixed prompt.
Files: `~/.eaos-floor/meta/F2-eaos8`.

| Run | Prompts | Score | "Recent activity" holds events | Loading skeleton | Tests written | Independent check | Lead responses | Tokens | Host's price |
|---|---|---|---|---|---|---|---|---|---|
| bare | 1 | 8/8 | yes | stale | 0 | none | 17 | 1,194,798 | $0.55 |
| bare, corrected | 2 | not graded again | yes | updated | 0 | none | 20 | 1,502,823 | $0.92 |
| EAOS before (`eaos5`) | 1 | 7/8 | no | stale | 5 | approved | 14 | 1,253,617 | $0.58 |
| EAOS, Opus checker (`eaos6oc`) | 1 | 8/8 | yes | stale | 4 | rejected once, approved | 13 | 2,439,451 | $1.67 |
| EAOS (`eaos7`, closing defect) | 1 | not finished | - | updated | 0 | never closed | 20 | 2,229,900 | $0.89 |
| **EAOS, fixed build (`eaos8`)** | **1** | **8/8** | **yes** | **updated** | 0 | approved, closed the task | **11** | **1,099,026** | **$0.60** |

Lead 904,660 tokens in 11 responses; checker 194,366 in 10.

- **Passed on every line set for it:** one prompt; closed, by the checker, with no second
  `finish` and no waiting; the skeleton updated; no polling.
- **It is the first run of any arm that ends with 8/8 and the skeleton updated in one prompt.**
  Bare needed a second prompt for that (1.50M, $0.92).
- **It is the first EAOS run below bare on tokens** (92% of bare's first try, 73% of bare
  corrected). On the host's price it is 9% above bare's first try and 35% below bare corrected.
- Closing took three lead responses (`finish`, the checker in the foreground, the report).
- Lint, types and tests clean; nothing switched off.

Weaker than the run before it, plainly:

- **No tests were written** (the Opus-checked run wrote 4, `eaos5` wrote 5).
- **The Sonnet checker verified the mobile criterion from the code**, with no browser. The lead's
  report says so ("not seen in a browser") and asks Siva to look at phone width. The Opus checker
  of this morning closed the same kind of criterion as needing a person.
- **The checker refused nothing**, so this run says nothing about the second round or about a
  Sonnet checker catching a defect. Its record on that is unchanged: it reads and approves.

One run a cell. The same build one hour earlier, before the closing fix, cost twice as much and
did not finish; the spread between runs of this task is wide.

## F1 on the fixed build (`eaos8`, 2026-11-30, night)

Siva's yes: "yes, run F1 on this build". `lab/floor/run.sh F1 eaos8`, lead and checker on Sonnet,
build `a5fb390`, no learned rules (an empty user-level directory), so it stands beside bare and
beside the plain EAOS run of 2026-11-25. Graded by `grade_f1.sh`; value lines by `value.sh`.
Files: `~/.eaos-floor/meta/F1-eaos8`.

| Run | Prompts | Score | Deferrals left | New warnings | Tests run | Independent check | Lead responses | Tokens | Host's price |
|---|---|---|---|---|---|---|---|---|---|
| bare | 1 | 5/5 | 3 | 1 | no | none | 10 | 652,277 | $0.36 |
| bare, corrected | 2 | 5/5 | 0 | 0 | yes | none | 15 | 1,121,729 | $0.74 |
| EAOS before (`eaos3`) | 1 | 5/5 | 1 | 0 | yes | approved | 17 | 1,425,613 | $0.62 |
| EAOS with one `forbid` rule | 1 | 5/5 | 0 | 0 | yes | approved | not counted | 1,912,794 | $0.70 |
| **EAOS, fixed build (`eaos8`)** | 1 | 5/5 | **4** | 0 | yes | approved | 17 | **1,441,267** | $0.62 |

Lead 1,208,109 tokens in 17 responses; checker 233,158 in 8.

- **Nothing gained on this task.** Tokens and price are where they were. Closing did take three
  lead responses (it took six before, one of them a refusal), but the lead spent three more on
  the work, and the checker cost twice as much (15 places, 28 more cut by the cap).
- **Worse on the one line that matters here: four deferrals left in**, in the same three files
  where bare left three. The lead's report says so itself ("loads now start in a microtask").
  The Sonnet checker approved them, as a Sonnet checker did on 2026-11-25 and 2026-11-29.
- Nothing in today's work aims at this. The ask is kept, the criteria are per thing asked, the
  skeleton is tied by convention: none of that says "do not defer the update to get past a lint
  rule". The one thing on record that removes the deferrals is a `forbid` rule shown at the
  start, learned from one correction.
- The lead ran the lint check itself before `finish` and removed three unused imports, so the
  gate had nothing to refuse and the "caught" line is empty.
- One prompt; the report has the new shape; the checker closed the task.

Read with F2: the close-out saving is real and small (two lead responses), and it decides the
comparison only where the rest of the run is already near bare's. What moved F2 was the two
early, specific lines (criteria per thing asked, the tied file). F1 has no such line yet.

One run a cell. Deferrals left in on F1 so far: bare 3; EAOS runs 1, 1, 1, 0 (with the rule), 2 and 4.

**What "deferrals left" counts, said plainly (Siva asked, 2026-11-30).** It is not unfinished or
left-over code. All 16 lint errors are gone and the tests pass. It counts added lines where the fix
is a workaround: the state update is wrapped in `Promise.resolve().then(...)`, `queueMicrotask` or
a zero timeout so that it runs a moment later and the lint rule no longer sees it, in place of
restructuring the code. In this run the workaround is in **three places, the same three data
loads where bare used it** (`user-payments-client.tsx`, `product-order-success-client.tsx`,
`notification-bell.tsx`). The count is 4 and not 3 because this run wrapped two branches of the
order-success load on two lines where bare wrapped one. The other 13 fixes are proper ones. So on
this line the run is level with bare, not worse, and not better; the earlier EAOS run had one such
place. The column counts lines; places would have been the fairer unit.

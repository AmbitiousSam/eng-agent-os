# Design: one prompt to done (the ask kept, fewer lead responses, and the cost shown)

Approved by Siva on 2026-11-30 ("sure"; "yes fo all 3"; "yes, install and run the two Opus proof
runs, and full testing"). **Built, installed and run the same day.** Results:
`lab/evals/results/2026-11-cost-to-done.md` and `lab/evals/results/2026-11-one-prompt-runs.md`.

**What was built differently from the draft below**

- The ask is read from the host's transcript when the hook binds a chat to a task. No new hook
  event and nothing stored outside the task. The reader is `eaos/runtime/eaos_ask.py`.
- Siva's objection to keeping the prompt as typed ("a less intuitive prompt or a simpler prompt
  may lead to confusion as well"): the ask is shown, never used as the specification. The lead's
  criteria stay the working reading; the two stand side by side in the checker's brief and in
  the report. An ask under 12 words carries the two prompts before it, so "yes, do it" arrives
  with what it answers.
- B2 was dropped: the line it meant to trim is already one line.
- Added: the lead starts the checker in the foreground (`run_in_background: false`, seen working
  in a run of 2026-11-28). With the checker closing the task, closing takes three lead responses.
- `finish` prints the report's opening and closing lines only for a task whose ask was kept, so
  a setup without the hooks prints what it printed before.

**What the runs said, in one line each**

- Bare with one correction: F1 1.12M tokens, $0.74; F2 1.50M, $0.92.
- An Opus checker that has the ask failed the "Recent activity" section. A Sonnet one did not.
- Full F2 run, new build, Opus checker: one prompt, 8/8, 13 lead responses, criteria written for
  each thing asked. Skeleton still stale. 2.44M tokens, $1.67: it does not earn its cost on this
  task. The dear part is the checker's second round.

The draft, as reviewed:


## Why

Siva, 2026-11-30: "yes this is better but eats a lot of token. so we need to be able to present in
a way that yes it eats more tokens than bare but it does everything in one turn with one prompt,
instead of 2-3 guided prompts in bare. so this way we justify the cost increase (but still we try
to keep it as less as possible)".

Three things follow, and this design has one part for each:

1. **The work has to be right from one prompt.** The failed F2 scenario was made at the start: the
   lead turned "recent activity" into "three sections exist", and nobody downstream had the
   asker's words to hold it against (`lab/evals/results/2026-11-eaos5-runs.md`).
2. **EAOS's own steps have to cost less.** They are measured below.
3. **The cost has to be shown beside what it bought**, on every task, in the report Siva reads.

The checker's model stays inherited from the session that calls it (Siva, 2026-11-30).

## What the runs on disk say

No model was run for this section. Every number is read from the transcripts of earlier runs.

**A run's tokens are its lead responses times its context.** Between 90% and 94% of the lead's
tokens in every run are context read again on each response.

| Run | Lead responses | Lead tokens | Checker | Total | Host's price |
|---|---|---|---|---|---|
| F1 bare | 10 | 652,277 | none | 652,277 | $0.36 |
| F1 EAOS (`eaos3`) | 17 | 1,306,077 | 119,536 (6 responses) | 1,425,613 | $0.62 |
| F2 bare | 17 | 1,194,798 | none | 1,194,798 | see note |
| F2 EAOS (`eaos5`) | 14 | 1,126,313 | 127,304 (6 responses) | 1,253,617 | $0.58 |

Note: F2 bare ran as two invocations that reported $0.40 and $0.55; whether the second includes
the first is not known, so F2 is not compared on price here.

**The checker is not where the tokens go.** It is 8% to 10% of a run. The lead is the rest.

**Closing a task costs five lead responses, each at the largest context of the run.**

| Lead response | F2 `eaos5` context | What it did |
|---|---|---|
| 10 | 88,984 | `eaos finish`: checks run, checker required, packet printed |
| 11 | 90,297 | starts `eaos-checker` |
| 12 | 91,565 | text only: "waiting for the checker" (the host runs units in the background) |
| 13 | 92,560 | `eaos finish` again |
| 14 | 93,534 | the report |

That is 456,940 tokens, 36% of the run. F1 `eaos3` is the same shape: 440,850 for the same five
steps, plus one earlier `finish` (83,086) that the gate refused for three new lint lines. That
refusal is not waste: it is the unused import the bare run left in.

**Before any work, a response on this machine reads 45,522 tokens** (bare) or 48,400 (EAOS). F1
bare's ten responses read that fixed part ten times: 455,000 of its 652,277. EAOS adds 2,900 to
it. The other 45,000 is the host's own start: tools, plugins, skill lists, instruction files.

**One guided prompt on record cost 509,361 tokens.** It is the correction turn of the F1 run with
the `forbid` rule: five lead responses at about 100k each. A correction on a bare run would start
from a smaller context (77k), so about 0.4M. That is an estimate from one turn.

## Part 1: the ask is kept, and the work is stated as what the asker will see

### What is built

- **The hook keeps the asker's words.** On each prompt the host hands the hook, the hook appends
  the prompt, as written, to a file under `.eaos/` for that session. No model tokens. The lead
  does not retype it, so it cannot be reworded.
- **`task new` takes the latest prompt of the session as the task's ask** and stores it in the
  task's state. No new flag, no new call.
- **Prompts that arrive while the task is open are stored as follow-ups.** Their count is the
  number of guided prompts the task needed. This is the measure Siva asked for, taken on real
  work with no floor run.
- **The front door tells the lead how to write criteria:** one for each thing the ask names, as
  what the person will see or be able to do there. "A section named Recent activity exists" is
  the form to avoid; "Recent activity lists the latest events" is the form wanted.
- **The checker's packet carries the ask** on one line, marked as the asker's own words.
- **The report opens with the ask and, under it, one line for each thing named: what you get.**
  A misreading then shows in the first five lines Siva reads. In the failed run that line would
  have read "recent activity: counts of unread notifications and pending payments".

### What is not built

- No question to Siva before work starts. It would be a second prompt. Where the ask leaves
  something open, the lead decides, and the report's "what you get" line says what it decided.
- No matching of criteria to phrases of the ask by the runtime. The failed criterion did name
  "recent activity"; matching words would have passed it.
- No separate spec-writing unit. It adds a unit and two lead responses, and no run supports it.

### What is known and not known

- Known: handing the ask to a Sonnet checker changed nothing (one replay).
- Known: an Opus checker with the same prompt as the morning's judged the work, and still passed
  the criterion as written (one replay).
- Not known: whether an Opus checker that has the ask catches "Recent activity". One replay,
  about 0.3M tokens on Opus.
- Not known: whether the criteria instruction changes what a lead writes. The floor cannot show
  it cheaply: the scenario failed in one run of four with no change at all.
- To confirm in the host's documentation before building (rule of 2026-09-19): the prompt event
  carries the prompt's text, and fires in headless runs.

## Part 2: fewer lead responses

### B1. The checker closes the task

When the checker has recorded every verdict and all pass, its last command closes the task and
prints the report's skeleton. The lead's next response is the report. The second `eaos finish`
goes away.

- Saves one lead response at the top of the context: about 90k tokens, 6% to 7% of a run.
- A REJECT closes nothing; the lead gets the reasons, as now.
- The gate has already run in the first `finish`. If the tree changed since, the close is refused
  and the lead runs `finish` as today.

### B2. Less printed into the lead's context

`finish` printed "1035 path(s) already modified before this task began were not judged" with
names, twice, in the F1 run. Lines like it are cut to one count. Small: every line printed is
read again on each later response.

### B3. Outside EAOS, and the largest number here: the 45k start

Every response of every run, bare or EAOS, reads the host's 45k start. It is 70% of F1 bare.
Plugins and skill lists that a project does not use are part of it. Switching unused ones off
for synergina lowers every run. This is a setting of Siva's, not a change to EAOS; running
`/context` in a terminal session there shows what the 45k is made of.

### What is not done, and why

- **The runtime does not start the checker itself.** It would take closing from five responses
  to two. It is the headless checker that was built and deleted in September: the host owns its
  units.
- **The checker is not put on a cheaper model.** A weaker reviewer rejects sound work and passes
  defects (the Sonnet replays; the video's author found the same with Haiku).
- **The checker is not skipped more often.** On Sonnet it added little; on Opus it found two real
  defects. The limits (3 files, 150 lines) stay.

### What this adds up to

B1 and B2 take F1 from about 1.43M to about 1.33M: 2.0 times bare, from 2.2. F2 from 1.25M to
about 1.16M: level with bare's 1.19M. The gap on F1 that remains is work the bare run did not do:
the tests, the refused finish, the checker. Part 3 is how that is shown.

## Part 3: the cost is shown beside what it bought

### On every task: three lines at the end of the report

Built by the runtime from state it already has; the lead writes none of it.

```
One prompt.                                   (or: 2 prompts: the ask and 1 follow-up)
Caught before you saw it: gate refused once (3 new lint lines, fixed);
  checker rejected once (stale loading skeleton, mobile overflow; fixed).
Cost: 1.25M tokens (1.15M of it context read again), 14 lead responses, checker 127k.
```

- "Caught before you saw it" lists each refusal by the gate and each REJECT by the checker, with
  its reason. Each is a correction Siva did not have to find and type.
- Tokens come from the ledger, which already exists. Where the ledger cannot measure, the line
  says "not measured".

### Once, on the floor: what bare costs to reach the same place

The claim "one prompt against two or three" needs bare's side measured.

- Resume the two bare runs on disk (F1, F2) with the correction a reviewer would have to send,
  written from the value lines already recorded (`2026-11-value-regrade.md`). F1: three
  deferrals, one unused import, tests never run. F2: the loading skeleton.
- Measure tokens, responses and the value lines again after each prompt.
- Estimate: about 0.4M to 0.5M tokens for each prompt, on Sonnet.

The table that results, with today's numbers and the estimate in brackets:

| F1 | Prompts | Deferrals left | New warnings | Tests run | Tokens |
|---|---|---|---|---|---|
| bare | 1 | 3 | 1 | no | 652,277 |
| bare, corrected | 2 | (0) | (0) | (yes) | (about 1.05M) |
| EAOS | 1 | 1 | 0 | yes | 1,425,613 |
| EAOS with one `forbid` rule | 1 | 0 | 0 | yes | 1,912,794 |

Read plainly: on tokens, EAOS is level with bare at about two guided prompts, and behind at one.
What it saves at one is Siva's review: finding three deferrals in a diff before the prompt can be
written. If the measured rows say otherwise, the record says so.

## Proof, and when to stop

| Step | Cost | Pass | If it fails |
|---|---|---|---|
| 1. Build Part 1, B1, B2 and the three report lines, with tests | no model tokens; gate `ALL GATES PASSED` | | |
| 2. Replay on real `.eaos` state before installing (rule of 2026-11-27) | none | task opens, closes, report shows the lines | fix before install |
| 3. Bare's cost to done, F1 and F2 | about 1M, Sonnet | the corrected rows are measured | none: it is a measurement |
| 4. One full F2 run, checker on Opus, lead on Sonnet | about 1.5M, more if the checker rejects twice | closes in one prompt; skeleton and overflow fixed in the final tree; after the APPROVE the lead needs one response, not two | B1 is taken out if the close by the checker is refused or loops |
| 5. Opus checker with the ask, replay | about 0.3M | it fails "Recent activity" | the ask stays for the report only |

Steps 3, 4 and 5 each need Siva's yes. Step 1 needs his yes to this design.

One run a cell throughout. A pass here is a reason to keep going, not a proof.

## For Siva to decide

1. Is the report's opening (the ask, then what you get for each thing named) the shape you want?
   It was on your list to discuss later; Part 1 needs a first version of it now.
2. Prompts are kept in `.eaos/` in the project, as typed. That directory is not committed. Is
   that acceptable?
3. Which of steps 3, 4 and 5 to run, and in what order. My order: 3 first (it is the table you
   asked for), then 4.

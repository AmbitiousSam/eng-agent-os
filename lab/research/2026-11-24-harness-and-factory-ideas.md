# Harness and software-factory sources: ideas for EAOS

Five sources Siva brought on 2026-11-24, after the phase 0 baseline
(`lab/evals/results/2026-11-floor-baseline.md`) showed released EAOS costing 1.3 to 2.2 times a
bare host on single-chat tasks for the same score. They are an idea bank, not a decision. Each
idea below names the EAOS change it suggests and what our own runs say about it.

Four of the five are from vendors selling factory products; their claims of benefit are their
own and mostly unmeasured. The ideas are still usable.

## Sources

| # | Source | Kind |
|---|---|---|
| S1 | Pento, "From Agent Harnesses to Software Factories" (L. Piñeyro, 2026-09-24), pento.ai/blog/agent-harness | Vendor essay |
| S2 | Warp, "What Is a Software Factory, and How Does It Compare to Agentic Loops?" (2026-08-13), warp.dev/articles/software-factory-vs-agentic-loop | Vendor article |
| S3 | Dru Knox (Tessl), "Harness Engineering: How to Build a Software Factory", AI Engineer World's Fair 2026, youtube.com/watch?v=X6l4lpA0_NY | Talk, last third is a pitch |
| S4 | Zach Lloyd (Warp), "Engineer Your Coding Agents Like Any Other System", same event, youtube.com/watch?v=0LeT996Hz3E | Talk with product demo |
| S5 | Dex Horthy (Factory), "12 Rules for a Software Factory That Doesn't Ship Slop", same event, youtube.com/watch?v=-NFMsM2y0Vk | Talk; cites Slop Code Bench |

## Vocabulary worth adopting

- **Harness** (S1): the finished agent: loop, system prompt, tools, context management,
  permissions, subagents. Claude Code and Cursor are harnesses. EAOS is not one, and
  `project.md` already says the host is the agentic OS.
- **The layer you own** (S1, S5): business rules, guardrails, tests and evals. S5: verification
  cannot be bought, because only the owner knows how their code should be tested.
- **Autonomy, automation, quality** (S3), in that order. Autonomy is how often a human must
  correct the agent. Automation is how much can run without review, which is trust. An agent can
  one-shot a task while its owner still reads every line.
- **Inner, outer and meta loops** (S3). Inner: while the agent works; must be cheap. Outer: once,
  when the work is up; may be expensive because it replaces human review. Meta: outside
  development; turns mistakes that got through into changes to the other two.
- **Forward pressure and back pressure** (S5). What starts work without a human; and what lets an
  agent climb to a better result before a human looks.
- **Expected pain** (S5): chance a thing changes later, times how hard it is to change. It sizes
  how much planning a task deserves.
- **Comprehension debt** (S1) and the **review asymmetry** (S5): producing a large change costs
  almost nothing, reading it costs what it always did.

## Ideas, ranked by what our own evidence supports

### 1. Nothing of EAOS in the inner loop (S3: the inner loop must be cheap)
Our evidence: F1 baseline. EAOS spent nine extra lead responses on runtime calls, 754k tokens,
for no checker and no score gain. The checker, an outer-loop item, cost 11% of a run on F2.
Change: on work that fits one chat, EAOS makes no per-step runtime calls. The host and the
repository's own checks are the inner loop. This subsumes the "one-verb step".

### 2. A per-repo rules file replaces stakes guessing (S1, S5)
Our evidence: the same lint task drew internal stakes and a checker in run 14 and toy stakes and
no checker in the F1 baseline. A guess made fresh each time is not a rule.
Change: one file per repository stating which kinds of change a human must read (auth,
payments, migrations, anything named), which a machine may verify alone, and the commands that
verify. The gate check reads it. Planning depth is sized by expected pain (S5), not by a
three-word stakes label.

### 3. Back pressure that costs no tokens: lint rules grown from corrections (S5)
Our evidence: agents satisfied the check in front of them twice, the `loose()` helper in run 16
and three `setTimeout(..., 0)` deferrals in the F1 bare run. The model checker approved the
first; no score caught the second.
Change: when a correction exposes a pattern, it becomes a lint rule or an executable check in the
repository, not a sentence in a checklist. A deterministic rule runs every time, in the inner
loop, for free.

### 4. One strong gate check, run once, when the work is up (S3 outer loop, S5 back pressure)
Our evidence: goal-level acceptance caught two integration defects every item check had passed
(run 17). Item-level checks were the weak ones.
Change: spend the checker where the work is complete, against the rules file and the intent, and
make it execute. This is the stronger-checker spec, with a clearer place in the flow.

### 5. The agent must be able to run and see the product (S2 verify by computer use, S3 agent-ready infrastructure, S5 rule on testing)
Our evidence: every UI run closed conditional because nothing could look at a screen (runs 14,
15, 17, and the F2 EAOS baseline run).
Change: a per-repo recipe for starting the app and capturing a page, usable by the gate check.
S3 warns this layer is always worse than expected and cannot be planned.

### 6. The report is built for fast human understanding (S5: efficient understanding; review asymmetry)
Our evidence: none measured yet. Siva asked for this before any source said it: outcome first,
what changed, why, no blabber, detail on request.
Change: the report-shape spec, with S5's test for it: reading the report must cost less than
reading the diff. Visual where it helps (S5 "align visually").

### 7. A meta loop that is not a person (S3, S4 online evals and self-improvement by PR)
Our evidence: seventeen run reviews, each turned into a fix by hand, are a meta loop done
manually. `lab/evals/results/` is its log.
Change: after a task, what the human corrected is captured and proposed as a rule, a lint rule
or a check, as a change to review. Starts as a habit with a template before it is automated.

### 8. Steer by automation metrics, not only by score (S3, S4)
Our evidence: the baseline measured autonomy (touches were 0 in all four runs, both arms) and
could not separate the arms. It did not measure how much Siva would still have to review.
Change: track manual takeovers, human review comments per change, and changes started without a
human. The ledger and `lab/floor/` already give tokens, touches and files missed.

### 9. Benchmark on your own tasks, with the layer removed as one arm (S4)
Our evidence: this is `lab/floor/`, built in phase 0. Its first answer: on F1 and F2, removing
EAOS loses nothing and saves tokens.
Change: keep it, and add a task a bare host fails. A floor both arms always meet cannot show
"better".

### 10. Forward pressure: a queue that starts work, ending in a pull request (S2 triage, S3 control plane, S5)
Our evidence: `lab/floor/run.sh` already starts a headless agent from a prompt in an isolated
copy. The probe showed print mode, resume, nested spawn and hooks all work on CLI 2.1.323.
Change: an issue or a queue entry starts a headless run in an isolated copy; the result is a
pull request; Siva's comments on it are the record the meta loop reads. Largest change on this
list, and the one the host increasingly provides. Limited on a Pro plan by tokens per task.

### 11. Record every run (S4)
Our evidence: only four EAOS transcripts were left on disk when the ledger was designed; the
host had cleaned the rest.
Change: keep the ledger; consider keeping a content-free copy of each run's accounting, as
`lab/scripts/sanitize_transcript.py` already does for one.

## What the sources warn against that EAOS has done

- A factory is not a team of AI teammates or a personal agent swarm (S4). EAOS v1 to v3 were
  persona teams; the September study reached the same conclusion.
- Unattended agents degrade a codebase over time (S5, Slop Code Bench best score about 16%). A
  design that removes the human from every gate is not the goal. S1 calls the kept gate a "lit"
  factory.
- Over-planning (S5): hours on a spec for a change that would have been two prompts.
- Harness work is unplanned and competes with shipping (S3). It needs a budget or it never
  happens; EAOS's "runs are means" rule is the same point from the other side.

## What none of the sources address

Token cost. None gives a per-task cost, and none claims a factory uses fewer tokens than a bare
loop on one task. A factory spends more per task (review, verify, triage) to save human
attention and rework. On Siva's plan that trade has a ceiling, and it is the reason idea 1 is
first.

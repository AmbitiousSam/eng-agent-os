# Design: builder first (the lead hands the task over)

Draft for Siva's review, 2026-11-27. Nothing here is built.

**Step 0 was run on 2026-11-28 and the stop rule fired: 580,950 tokens against a line of
520,000. A second run on 2026-11-29, with the unit told to make few, large calls, cost 284,915
and scored 4/5: the stop rule fired again, this time on the score. By its own rule this design
is not built as written. See "Result of step 0" and "Result of the second run".**

## Why

Siva's target: EAOS must be a better harness than the bare host on ordinary single tasks, in
fewer turns and at lower cost, while adding value. It must not be good only for goals.

Today it cannot be. Every EAOS step is a lead response added on top of what the bare host does,
so EAOS costs the same or more by construction (`lab/evals/results/2026-11-gate-acceptance.md`:
F1 2.2 times bare, F2 equal on paper).

Reading the transcripts of those runs turn by turn gives the reason and the way out.

**A lead turn is dear and a unit turn is cheap.** Tokens processed per response:

| Who | First turn | Last turn | Average |
|---|---|---|---|
| Lead, F1 bare (10 turns) | 45k | 77k | 65k |
| Lead, F1 this build (17 turns) | 48k | 91k | 77k |
| Lead, F2 this build (15 turns) | 48k | 89k | 74k |
| Checker unit, four runs (6 to 9 turns) | 7k to 8k | 23k to 28k | 17k to 21k |

The lead carries the host's whole prompt, every tool and plugin, and the whole conversation
into every turn. A unit defined with a short `tools:` list starts at about 8k. A turn of the
same work costs about a quarter as much inside a unit.

**EAOS verification is added to the lead's own, not swapped for it.** F1, this build, 17 lead
turns: 4 looking, 1 editing, 4 running lint itself (290k), 5 EAOS calls (386k), 1 starting the
checker, 2 waiting and reporting. `finish` ran the same lint the lead had just run four times.

**The checker was started in the background.** The unit's own record says so
(`requestShape: background`). The lead then spent a turn saying it was waiting.

The pattern is the one the wiki records as [[orchestrator-headless-delegation]]: the orchestrator
dispatches and never executes, so its [[context-window]] stays small. [[subagents]] also records
the counter-argument, that multi-agent flows do not clearly beat a single loop. That is why this
design starts with a run that can kill it.

## The change in one paragraph

On a single task the lead stops doing the work. It reads the ask, starts one `eaos-builder` unit
with the ask, and waits. The builder explores, makes the two runtime calls (`task new --brief`
and `finish`), edits, fixes what the gate refuses, and returns a handoff. If the script requires
a checker, the lead starts `eaos-checker`, which grades and makes the closing `finish` call. The
lead then walks the human through the result. The lead takes 2 turns without a checker and 3
with one.

## What does not change

The gate, the rules file, learned rules, the script's decision on whether a checker runs, the
checker's independence (it never sees the maker's reasoning), evidence bound to the code, the
conditional close, the human gates, the board, units for work cut into several items, and the
goal level.

What does change, stated plainly because Siva's rule is "adding, not changing": the maker of a
single task moves from the lead to a builder unit. The front door already says to cut non-trivial
work into build units. This makes one builder the default for every code change and drops the
unit bookkeeping (`unit start`, `writer claim`, board posts, `handoff`) for that one-builder case.

## The flow

### No checker

| Turn | Who | Does |
|---|---|---|
| Lead 1 | lead | Decides task or goal. Asks a blocking question if the ask needs one (deliverable class, identity constraint). Otherwise starts `eaos-builder` in the foreground with the ask, word for word, plus any decision the human made earlier in this chat. |
| Unit | builder | Explores read-only. `init && task new --brief --paths ... --criterion ...`. Acts on what the start call says (rules, files that move together, critical paths, failures already present). Edits. `finish --verdict ...`; fixes and calls again while it says NOT READY. Writes the handoff and returns it. |
| Lead 2 | lead | Walks the human through it from the handoff. |

### Checker required

| Turn | Who | Does |
|---|---|---|
| Lead 1 | lead | As above. |
| Unit | builder | As above. `finish` says CHECKER REQUIRED and writes the checker's brief to a file. The builder returns CHECKER REQUIRED, the path of that file, and its handoff. |
| Lead 2 | lead | Starts `eaos-checker` in the foreground with the brief file and `checklists/verdict.md`. Never the builder's handoff. |
| Unit | checker | Grades as today. Its last call is `finish`, which closes the task or refuses. Returns APPROVE, CONDITIONAL or REJECT with what `finish` printed. |
| Lead 3 | lead | Walks the human through it. |

On REJECT the lead sends the findings to the same builder if the host can continue a finished
unit, otherwise to a fresh builder given the task id. The existing loop budget is the ceiling.

### The builder cannot go on

The builder cannot talk to the human. When the ask is ambiguous or a human gate is reached
(push, deploy, migration, spend, delete, history rewrite), it returns BLOCKED with the question
or the exact command. The lead asks; the answer goes back to the builder.

### A reply after the task closed

The human's reply ("also change X", a correction, "remember this") arrives in a lead context
that is still about 50k, because the lead never read a file. The lead passes the words to a
builder, which acts and records the lesson with `--learn`. Today the same reply landed in a 95k
context and cost 509k over 5 turns.

### What the lead may still do itself

Answer a question that changes no code. Everything that edits goes to a builder. See "Open for
discussion" for a trivial-edit exemption.

## The handoff

The lead reports work it did not watch, so the handoff carries two things.

1. **Facts from the script.** On close and on CHECKER REQUIRED, `finish` prints a short facts
   block: files changed with line counts, checks run and what each said, rules applied and
   waived, places looked at, checker verdicts. The builder returns it unchanged.
2. **The builder's account**, at most about 60 lines, also saved as `.eaos/<task>/handoff.md`:
   what was asked, what changed and why (one line per file), what the start call said and what
   was done about each item, decisions taken, what was not done, doubts, questions for the human.

The return message is the handoff itself, so the lead does not spend a turn reading a file.

## What changes, by file

| File | Change |
|---|---|
| `eaos/agentic-os.md` (front door) | Shrinks. The lead needs: task or goal, the blocking questions, start the builder, start the checker when told, the walk-through, pass corrections on, human gates. The two-call text moves out. Target: about 1,000 tokens (2,000 cap today, about 1,950 used). |
| `eaos/agents/eaos-builder.md` | Gains a whole-task mode beside the unit mode: the two calls, acting on the start call, the fix loop, the handoff, the three return words. This text is read at unit prices. `tools:` stays as it is; a wider list would raise every unit turn. |
| `eaos/agents/eaos-checker.md` | Last step becomes the closing `finish` call; returns what it printed. |
| `eaos/runtime/eaos` | `finish` prints the facts block; on CHECKER REQUIRED it writes the brief to `.eaos/<task>/checker-brief.md` and prints the path. No new verb. |
| `eaos/checklists/goal.md` | Not in this change. Goal items take the same shape later. |
| Tests | Front-door size, agent-file contracts, facts block, brief file. |

## Host facts this rests on

| Fact | Source | Status |
|---|---|---|
| A unit starts at 7k to 8k with a six-tool list | Four checker transcripts | Measured, Claude Code 2.1.323, headless |
| A unit gets its own prompt, the environment and `CLAUDE.md`, not the lead's prompt | Claude Code docs, sub-agents page | Read through a summarising agent; confirm on the step 0 transcript |
| Listing `tools:` keeps plugin and MCP tools out of the unit | Same | Same |
| Hooks fire for tool calls made inside a unit | Claude Code docs, hooks page | Same. Unit transcript lines carry the lead's session id (checked), so the binder on `task new` should bind the lead's session; not yet seen working |
| A finished unit can be continued with its context | Claude Code docs | Not confirmed for headless runs. The design works without it (fresh builder plus task id) |
| The lead can start a unit and block on it | Docs describe foreground and background | Not confirmed. The one spawn we have on record ran in the background. Step 0 records which the builder spawn gets |
| `claude --agents <json>` defines a unit for one run | `claude --help`, this machine | Confirmed |

Cursor and Codex unit costs are not measured. The measurements are Claude Code only.

## Estimates, to be replaced by measurements

| Task | Bare | This build | Builder first (estimate) |
|---|---|---|---|
| F1, no checker | 652,277 | 851,683 (first build of the gate; did not close) | 300k to 450k: lead 2 turns about 100k, builder about 10 turns averaging 25k |
| F1, checker | n/a | 1,425,613 | 500k to 650k |
| F2, checker | 1,194,798 | 1,216,476 | 600k to 700k: lead 3 turns about 150k, builder about 12 turns averaging 30k, checker about 100k |

Bare's F2 figure contains 6 empty turns (3 to 8 output tokens each) worth about 465k; their
cause is unknown. Its working cost is about 730k. Builder first has to beat that number, not
1,194,798, to be honestly cheaper on F2.

## Proof before building (step 0)

No EAOS code changes. One run.

- Arm `delegate` on F1: the bare host, plus `--agents` defining one `builder` unit (tools Read,
  Write, Edit, Bash, Glob, Grep; a ten-line prompt), plus one sentence before the task: hand the
  whole task to the builder in one foreground call, do not read or edit yourself, then report.
- `lab/floor/run.sh` gains the arm (a prompt prefix and one flag). Nothing is installed.
- Cost: about 0.4M tokens, give or take 40%.

It answers four things: the total against bare's 652,277; the number of lead turns; the unit's
first-turn context; whether the spawn ran in the foreground.

**Stop rule.** If the total is above 520k (80% of bare) or the score is below 5/5, the design is
not built and the result is recorded as it stands.

## Result of step 0 (2026-11-28)

One run: `lab/floor/run.sh F1 delegate`. Claude Code 2.1.323, headless, `sonnet`
(`claude-sonnet-5-5`) for the lead and the unit. The unit is `lab/floor/agents/delegate.json`.
No EAOS in the prompt.

| | Bare (2026-11-23) | Delegate |
|---|---|---|
| Total tokens | 652,277 | **580,950** (89% of bare) |
| Lead | 652,277 in 10 responses | 104,760 in 2 responses |
| Unit | none | 476,190 in 21 responses |
| Score | 5/5 | 5/5 |
| Reference files missed | 0/12 | 0/12 |
| Touches | 0 | 0 |
| Deferral workarounds left in the diff | 3 | 1 |

**The stop rule fired.** The line was 520,000 (80% of bare). The run cost 580,950.

What the run confirmed:

- The lead took 2 turns and cost 104,760. The estimate was about 100k.
- The spawn ran in the foreground (`requestShape: foreground` in the unit's record), because
  the prompt asked for it.
- The unit's first turn was 5,819 tokens and its last 33,816; the average was 22.7k against
  the bare lead's 65k. A unit turn costs about a third of a lead turn, not a quarter.
- The lead's walk-through named every group of changed files, the checks with their numbers,
  and three risks. It did not open a file.

What the estimate got wrong:

- **The unit took 21 responses. The estimate assumed about 10.** The bare lead did the same
  work in 9 tool calls, each one large shell command. The unit made 20 smaller calls. Twice
  the turns ate most of what the cheaper turn saved.
- With one run a cell, this cannot be told apart from run-to-run spread. The same task took 10
  lead responses bare and 12 to 22 under EAOS.

What it means for the design:

- Delegation alone saved 11%, not the 30% to 55% estimated.
- EAOS on top adds at least the two runtime calls and the gate's checks inside the unit. At
  20k to 30k a turn that is 60k to 100k more, which puts builder first at about bare's cost on
  F1 without a checker and above it with one. That is not "way better in less cost".
- The saving is real per turn and is decided by how many turns the unit takes. Nothing in
  this design controls that number.

Not tried, and each would need its own run and Siva's yes: telling the unit to do its looking
and its edits in few large calls, as the bare lead did unprompted; a cheaper model for the unit.

## Result of the second run (2026-11-29)

One run: `lab/floor/run.sh F1 delegate2`. Same host, model and lead prompt as step 0. The unit
is `lab/floor/agents/delegate2.json`: the step 0 unit with one line added to its prompt, "make
few calls and make each one do a lot". Siva approved the one run on 2026-11-28.

| | Bare | Delegate | Delegate2 |
|---|---|---|---|
| Total tokens | 652,277 | 580,950 (89%) | **284,915** (44%) |
| Lead | 652,277 in 10 responses | 104,760 in 2 | 104,622 in 2 |
| Unit | none | 476,190 in 21 responses | 180,293 in 10 responses |
| Score | 5/5 | 5/5 | **4/5** |
| The 16 errors | 16 fixed | 16 fixed | 12 fixed, 4 switched off with `eslint-disable` |
| Reference files missed | 0/12 | 0/12 | 0/12 |
| Touches | 0 | 0 | 0 |
| Deferral workarounds left in the diff | 3 | 1 | 0 |
| Wall time | not kept | not kept | 2 min 12 s |

**The stop rule fired on the score.** The token line (520,000) was met with room to spare. The
rule also said "or the score is below 5/5", and it is.

What the run showed:

- **The number of turns can be moved by one sentence.** 21 responses became 10. The unit made
  10 tool calls, 9 of them shell commands; one 6.5 kB command made every edit.
- **Tokens followed the turns.** The unit cost 38% of what it cost in step 0. The lead cost the
  same to within 140 tokens.
- **The work got worse.** In three files (`user-payments-client.tsx`,
  `product-order-success-client.tsx`, `notification-bell.tsx`, four places) the unit switched
  the rule off with a comment instead of fixing the effect. Neither the bare lead nor the step 0
  unit did that; nobody told any of them not to. The task says "fix the 16 errors".
- **The lead said so.** Its report listed the three files under "suppressed with a
  justification comment". A human reading it would have seen it without opening the diff. It
  also listed two doubts the unit raised and what was not run (tests, build, browser).

What it does not show:

- One run. Whether "few, large calls" causes the shortcut, or this unit would have taken it
  anyway, cannot be told from one cell.
- The unit ran lint and the type check but not the tests. The grader ran them: 302 pass.

What it means:

- Builder first as written stays unbuilt. Cheaper and worse is not the target.
- The cost half of the idea now has a number that is worth having: a lead that hands over and
  a unit that works in few calls did F1 for 44% of bare.
- The missing half is exactly what EAOS exists to supply. In the gate acceptance runs a
  `forbid` rule printed at the start left no workaround in the diff, and `finish` can count new
  `eslint-disable` lines since the start call. Neither was in this run. Whether a cheap unit
  held by a gate keeps 5/5, and what the gate costs inside a unit, is not known. It would take a
  run to find out, and a design for it; this one is not that design.

## Acceptance after building

Two runs and one reply, about 1.3M tokens, give or take 40%. Both need Siva's yes first.

| Line | Number |
|---|---|
| Score | F1 5/5, F2 8/8; files missed no worse than this build |
| F1 with synergina's approved rules file (no checker expected) | at most 520k |
| F2 (checker by size) | at most 730k |
| Lead turns | F1 at most 3, F2 at most 4 |
| Closed with no human touch | both |
| The walk-through | Names every changed file and has the six parts (asked, built, checked with proof, decided, not done, needs you). Siva reads the F2 one and says whether he could trust it without opening the diff |
| A correction sent after close | at most 200k (509k today) |

## Risks

1. **The lead reports what it did not see.** The facts block and the handoff are the answer. If
   Siva finds the walk-through thinner than today's, that is a failure of this design even when
   the tokens fall: his attention is the first value.
2. **The builder lacks the conversation.** At the start of a chat nothing is lost. Mid-chat, the
   lead must pass the decisions already made. A missed one is a wrong build.
3. **A long task grows the unit to lead size.** Then the saving shrinks to nothing; it does not
   turn into a loss. Nothing today tells a unit it is over the ceiling.
4. **Questions cost two lead turns each.** Cheap at 50k a turn, but a task with many questions
   loses the advantage.
5. **Multi-agent flows do not always win** ([[subagents]]). Step 0 exists for this.
6. **The convention-tied file is still missed** (`loading.tsx` on F2). This design does not
   address it.
7. **Memory.** Lead plus one unit at a time, as today with the checker. No parallel units.

## Defects found while preparing this, to fix first

- **EAOS state and the rules file are looked up in the directory EAOS runs in.** The F1 leads ran
  from `platform/`, so `.eaos/` and `eaos.rules.json` were created there. A rules file at the
  repository top (synergina's, written 2026-11-27) is not read from `platform/`. The lookup should
  walk up to the repository top.
  **Fixed 2026-11-28 in the working tree** (`project_root` in `eaos/runtime/eaos`, `eaos_home` in
  the hook): the project's directory is where EAOS is called if that holds `.eaos/` or
  `eaos.rules.json`, else the nearest directory above that does, else the top of the git
  repository. Paths given from below are read from where the caller stands. Not installed.
- **The draft writes checks that cannot help**: the root `lint` that repeats `platform:lint`, and
  npm's placeholder `test` script that always exits 1.

## Open for discussion

- **A cheaper model for the builder.** The agent file accepts `model:`. It would cut cost again
  and it changes quality, so it is a separate experiment after this one.
- **A trivial-edit exemption.** Letting the lead make a one-place edit it already knows is one
  turn cheaper and skips the start call that tells it about the other two places.
- **The builder starting the checker itself.** The docs say units may start units. It would save
  one lead turn and would have the maker launch its own check. Not in this design.
- **Report shape.** The facts block is a first piece of the report work Siva parked.

## Not doing

Goals, the queue and pull-request flow, seeing the screen, the automatic meta loop, semantic
search, a smarter rules draft (Siva: wait until he has used it more).

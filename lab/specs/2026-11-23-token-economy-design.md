# Design: token economy (ledger, foreman, earned tiers, code map)

Sections approved by Siva in the 2026-11-23 brainstorm. Written spec awaiting his review.
First of five foundation specs (see "Out of scope" for the other four).

## Why

Siva's aim for EAOS as a personal tool: hand a task off, go and do product and architecture
thinking, come back to work that is finished and can be trusted. He runs one task at a time today
because an unwatched task goes wrong in the middle and checking on it breaks his own thinking. He
also hits session limits often, so token cost decides how much he can delegate at all.

Two conditions he set:

1. Lower token use must not lower quality. The target is to be better than a bare host (Cursor,
   Claude Code without EAOS), not merely cheaper.
2. He never runs a command or reads a status view. He says what he needs; EAOS does the rest.

## The human surface (rule for this and every later spec)

The human touches EAOS at three points only:

1. He says what he needs.
2. He gets the report.
3. He is interrupted only for a decision that is his: product, architecture, a destructive action,
   or spend well above normal.

Every `eaos` verb is the agents' tool. No design may depend on the human running one.

## Evidence this design rests on

From `lab/evals/results/2026-09-18-v4-first-runs.md` and the transcript of the first real goal
(session `05025071`, 2026-09-19), measured 2026-11-23:

- Host baseline: 73-85k tokens of context exist before EAOS does anything. The front door is about
  1.6k of it.
- The goal run: 66 lead responses, 14 spawns, lead context 76k at the start and 177k at the peak.
- What the lead did in that run: 28 runtime verbs, 14 spawns, 6 other shell commands, and zero file
  reads, searches or edits.
- What entered the lead's context from the work was small: unit reports about 20k tokens, tool
  results about 16k, spawn prompts about 11k.
- The lead's cost driver is response count. Each response re-reads the whole context. The lead
  processed about 8.7M tokens; about 5M of that (58%) is the 76k baseline paid 66 times.
- The 13 units processed another 6.9M tokens in 189 responses: builders 5.1M, checkers 0.9M,
  readers 0.9M. The run's total was 15.6M: 56% lead, 33% builders, 11% checkers and readers.
- A unit's first response in the goal run had 9.3k tokens of context, against 76k for the lead.

Limits of this evidence: one goal run; only four EAOS transcripts remain on disk; the baseline was
measured in September and the host now loads more plugins and connectors.

## Host facts (Claude Code)

Checked against the Claude Code docs on 2026-11-23 through summarized page fetches. Phase 0 starts
with a probe that confirms each one on the installed version.

| Fact | Docs say |
|---|---|
| A subagent can start its own subagents | Yes, up to three layers below the main conversation |
| The main conversation can continue a subagent with its context intact | Yes (`SendMessage`) |
| The model can be chosen per spawn; the spawn hook sees it in `tool_input.model` | Yes; aliases `haiku`, `sonnet`, `opus`, `fable` |
| A hook receives the subagent's own transcript path when it stops | Yes (`SubagentStop`, `agent_transcript_path`) |
| A hook on the Agent tool receives the unit's token total | Reported, not confirmed |
| A tool-restricted subagent starts with a smaller context | Not documented; the run record supports it |
| Hooks fire for spawns made inside a subagent | Not documented |

**Probe results, 2026-11-23** (`lab/evals/results/2026-11-23-host-probe.md`), on the updated
command-line install, 2.1.323:

- A unit can start its own unit, and hooks fire for that nested spawn.
- The main chat can continue a unit with its context intact, in print mode too.
- The model can be chosen per spawn, and the Agent result carries a token total.
- **A unit starts small only when it is tool-restricted.** A lead started at 49k to 56k and a
  `general-purpose` unit at 50k, but an `eaos-reader` unit (six tools) at 5.4k. Part 3's saving
  therefore rests on the foreman being tool-restricted. Whether a restricted unit that also has
  the spawn tool stays small is the first thing phase 1 must measure.
- The baseline moves with the host version: the same headless lead started at 22k on CLI 2.1.112
  and at 49k to 56k on 2.1.323. On 2.1.112 a unit could not start a unit at all.

The probe is rerun on whichever host and version a phase targets before that phase is planned.

Cursor and Codex: none of the above is verified. On those hosts this design gives: `inherit`
models, no foreman, the code map working (it is files and a script).

## Part 1: the quality floor

**Rule.** No token-saving change becomes the default unless quality holds on a fixed set of real
tasks. A change that lowers quality is removed, not tuned.

**The set.** Three tasks from the run record, each pinned to the commit before the work began:
one small fix (run 14), one feature (run 15), one goal (run 17). Runs happen in a throwaway copy
of the repository and never touch a synergina branch. The copy holds the files of the base commit
and no git history, so no arm can read the reference commit. Run 14's fix was never committed;
its reference files are the files that carry the lint findings at the base commit.

**Hidden scenarios.** Written once per task by a clean unit from the task's spec and its reference
outcome, before any arm runs. Stored outside every workspace, next to the E0 holdouts. Never
pasted into a session.

**Arms.**

1. Bare host: the same Claude Code configuration, with the prompt given as written and EAOS not
   invoked. A Cursor run of the same arm is optional and manual.
2. EAOS as released (v4.5.8).
3. EAOS with the change under test.

**Measures.**

| Measure | Definition | Role |
|---|---|---|
| Quality | Hidden scenarios passed, graded by a clean checker with executed evidence | Floor |
| Files missed | Files that exist at the base commit and were changed by the reference commit, and that the run never opened | Should fall |
| Touches | Human messages after the first prompt | Should fall |
| Tokens | From the ledger: lead and units, input, output, cache read | Should fall |

**Gate.** A change passes when both hold:

- Floor: on every task its scenario pass count is at least arm 1's and at least arm 2's. If it
  fails by exactly one scenario on one task, that task is rerun once for both arms and the rerun
  decides.
- Target: the foreman and earned tiers must lower the token total against arm 2. The code map has
  its own target, stated in Part 5.

**Cost.** Six runs for the baseline (arms 1 and 2 on three tasks), three per change after that. The set is kept at three tasks
because this spends Siva's session limits. Single runs are noisy; the rerun rule is the only
allowance for that.

**Launching runs.** The phase 0 plan decides how. The target is no manual step for the Claude Code
arms.

## Part 2: the token ledger

**What it is.** An append-only record, `.eaos/ledger.jsonl`, written by hooks. Internal: no human
reads it.

**One record per lead stop and per unit:** task id, unit id, role (lead, foreman, reader, builder,
checker), model, responses, context at start and at peak, tokens in, out and cache read, verdict
where there is one, host, and whether the numbers were measured or are unmeasured.

**What a chat is.** A chat is identified by the id of its first model response, not by its
session file. Resuming a chat makes the host write a new session file that begins with a copy of
the old history; keyed by session file, one of Siva's chats (four files) would have been counted
as 1,158 responses where 338 exist. A chat that moves from one task to another has its use
divided between them. Where the ledger cannot know the division, it marks the task's number as
not exact; it never reports a guess as exact, and a task's use is never negative.

**Sources.** The Stop hook already reads the lead's transcript for context size
(`eaos-hook.sh`); it is extended to sum usage. The spawn hook records the model of every spawn.
Unit totals come from the unit's transcript path at `SubagentStop`, or from the Agent tool's
result if the probe confirms it carries a total.

**Who reads it.**

- The runtime, to choose a unit's starting tier (Part 4) and to judge whether a task runs hot.
- The lead and the foreman, which receive the remaining budget inside the step instruction the
  runtime already gives them.
- The quality floor runs.

**When a task runs hot,** the runtime acts in this order without asking anyone:

1. It serves stored cards in place of fresh reading where hashes match.
2. If the task still cannot finish inside the ceiling, the current item is finished, the task
   stops cleanly, and the report carries one line: what is done, what is left, what continuing
   would cost. Whether to continue is the human's decision.

**What the human sees.** Nothing about tokens on a normal task. One line in the report, with the
reason, when a task cost more than twice the median of earlier tasks of the same level and stakes
in that project; this needs at least five earlier tasks, and before that the line never appears.
If he asks what something cost, the lead answers from the ledger.

**Budget.** Phase 0 measures and warns only. A binding ceiling is set from the baseline runs, not
by guess: the fixed spawn cap stalled run 17 for that reason.

**Host baseline.** Recorded as its own figure and reported by the doctor when it grows. EAOS does
not change the host's configuration. Measured 2026-11-23: a headless lead in an empty project
starts at 22k tokens on CLI 2.1.112 and at 49k to 56k on 2.1.323; a lead in the desktop app
started at 76k in September. The baseline is set by the host's version and configuration
(plugins, connectors, skill lists), and it changes when either does.

## Part 3: the foreman

**When.** Goals run under a foreman. Single tasks run as today. The goal level is already the
signal for work larger than one chat, and the model has sized work correctly in every recorded
run, so there is no new size estimate.

**What it is.** A fourth agent definition, `eaos/agents/eaos-foreman.md`, with shell, read and
spawn tools only. It edits no product file.

**Flow for a goal.**

1. The main lead does intake and locks the intent with the human. Unchanged.
2. The main lead starts one foreman with the goal id.
3. The foreman loops per item: ask the runtime for the step, start the builder, start the
   checker, record the verdict.
4. The foreman returns one short report.
5. The main lead starts the acceptance checker for the whole goal, then reports to the human.

Depth: main chat, foreman, builder or checker, reader. That is three layers below the main chat,
the documented limit.

**Independence.** The item checker still receives only the spec and the board. The acceptance
check is started by the main lead, never by the foreman.

**When the foreman stops.**

- A decision that is the human's: it returns the question; the lead relays it and then continues
  the same foreman.
- Its context passes a threshold: it returns and a fresh foreman continues from the board. The
  threshold is set in `routing.yaml` after phase 0 measures a foreman's starting context.

**State.** Everything the foreman knows is on the board. Nothing a later foreman needs may exist
only in an earlier one's context.

**Two changes for every host, with or without a foreman.**

- One runtime verb per item step: close the item, open the next, state what to start and on which
  model. Run 17's 28 single-verb responses are the recorded need for this verb.
- A fixed short shape for a unit's report to whoever started it.

**Expected effect (an estimate to be tested, not a result).** Main lead responses fall from 66 to
about 6; the foreman makes the other 40-50 at a much smaller context. The lead's 8.7M tokens fall
to about 2M for the lead and foreman together. The units' 6.9M are untouched by this part, so the
run's total falls from 15.6M to about 9M. Cutting the units' share is the job of earned tiers and
the code map.

## Part 4: earned tiers

**What it does.** The runtime chooses the model for each builder and reader from the project's
own verdict record. Nothing is declared per role and the human chooses nothing.

**Ladder.** `models.ladder` in `routing.yaml`, cheapest first. The top of the ladder in use is the
model the human chose for the session; entries above it are ignored. The lead and the checker
always run at the top. The foreman runs one step below the top; it receives no verdict, so it has
no cell and does not move.

**Record.** `.eaos/tiers.json`. One cell per project, unit role and stakes level. A cell stores,
per tier, attempts and first-pass approvals.

**Rules.**

1. No record: start at the bottom for toy and internal stakes, one step below the top for
   production.
2. The checker rejects a unit: the rebuild runs one step up.
3. Two rejects in the last five attempts at a tier: the cell starts one step up from then on.
4. Five clean passes in a row at a tier: the next unit tries one step down, once.

**Enforcement.** The step instruction names the model and the reason. The spawn hook compares
`tool_input.model` with the runtime's choice and refuses a mismatch, naming the right one.

**Readers.** No checker grades a reader. A reader starts at the bottom; if the asker cannot use
the answer it asks again one step up, and that counts as a fail in the reader's cell. This signal
is weaker than a verdict.

**Mode and dependency.** `models.mode` stays `inherit` and becomes `earned` only after two things:
the stronger-checker spec is built, and the quality floor passes with tiers on. Earned tiers make
the checker the only judge of cheap work, and in run 16 a checker approved metric gaming. Hidden
scenarios remain a second gate that needs no judgment.

**Limits.** Few runs means a cell takes weeks to settle. A reject caused by a vague spec promotes
the model wrongly; that errs toward more spend, not worse work. Claude Code only.

## Part 5: the code map

**Purpose.** A unit starts from a map, not a blind search. This addresses Siva's observation that
Claude Code misses files that Cursor, with its semantic index, finds.

**Store.** `.eaos/map/`, two layers.

| Layer | Answers | Built by | Cost |
|---|---|---|---|
| Structure graph | What uses this; what breaks if it changes | graphify's parser, when graphify is installed | No model tokens |
| Cards | Where is the code about X | A bottom-tier reader, one short card per module | Small, once per module |

**A card holds:** path, content hash, two or three lines on what the module does, its key names,
and the words a user sees on screen for it.

**How cards are made.** Lazily: when a task touches an area, never as a full pass over the
repository. What a reader learns about a module is added to that module's card.

**Staleness.** A card is used only while the file's hash matches. The graph is refreshed by script
when the code snapshot differs from the one it was built on.

**Use.**

- Intake: the runtime gives the reader the cards whose text matches the task's words, plus their
  graph neighbours, inside a size cap.
- Builder: receives the blast radius of the files it plans to change.
- Checker: receives the files that depend on what changed and must grade or dismiss each.

**graphify.** Third-party; EAOS keeps its no-dependency rule. Used when present, never required.
Without it there is no structure layer, units search as today, and the doctor says so. The plan
keeps graphify's output under `.eaos/map/`, out of the project tree.

**Limits.** Card search is keyword matching over card text, weaker than a semantic index. Whether
graphify parses TypeScript and TSX well is unverified; phase 2 starts with a probe on synergina.

**Gate.** The quality floor set runs with and without the map. The map stays only if files missed
falls and reader tokens do not rise.

## Build order

Each phase passes the quality floor before the next starts.

| Phase | Contents | Why here |
|---|---|---|
| 0 | Host probe, ledger (measure only), the three-task set, baseline runs | Nothing else can be judged without it |
| 1 | One-verb item step, short unit reports, foreman | Largest measured saving |
| 2 | Code map | Needs the files-missed baseline from phase 0 |
| 3 | Earned tiers | Blocked on the stronger-checker spec |

The first implementation plan covers phase 0 only. Its results can change phases 1 to 3.

## Code layout

The runtime is about 3.9k lines in one file. The ledger, the tier rules and the map each go in
their own stdlib module beside it, with their own tests. The main script only dispatches to them.
The installer, doctor and validator learn the new files.

## Failure handling

| Failure | Behaviour |
|---|---|
| A hook fails | Fails open, as today. The ledger records "unmeasured", never zero. |
| The foreman stalls or dies | The lead starts a fresh one from the board. |
| Hooks do not fire for spawns inside a unit on a host | No foreman on that host; the lead runs the loop with the one-verb step. |
| graphify is absent or cannot parse the project | No structure layer; cards still work. |
| A spawn names the wrong model | The hook refuses and names the right one. |

Standing rule kept: EAOS is not updated while a goal is open in a project.

## Tests

- Ledger: sums checked against saved real transcripts.
- One-verb step: leaves the same state on disk as the verb sequence it replaces.
- `TestWhatTheLeadSeesAgrees` extended to the foreman's view.
- Tier rules and card hash invalidation: table tests.
- Before any release: audit, `goal next` and `status --packet` replayed on a copy of a real
  `.eaos/`.
- Acceptance for each phase: the quality floor runs.

## Out of scope

Each of these is its own later spec:

- The report shape for the human: outcome first, changed, why, decided alone, separately, next;
  no size cap; full walkthrough on request. Whether to borrow the rules of `ayghri/i-have-adhd`
  into an EAOS checklist or to depend on that plugin is left open.
- A stronger checker.
- The delegation brief, unattended runs and a cross-task inbox. The choice between the delegation
  contract and the early-checkpoint approach is left open.
- Decision quality.
- Seeing screens.
- Cursor and Codex beyond what "Host facts" states.

# Design: the lead delegates, the builder can ask, and each role has a model

Approved by Siva on 2026-12-04 ("approve all five, write the spec"), after "Narrow, early" for the
ask path and "go ahead with 2" for `lead_edits`. **Built on `feat/delegation-and-role-models`; not yet installed.** Plan: `lab/plans/2026-12-04-delegation-and-role-models.md`.

**What was built differently from the draft below**

- **The mode is called `tiered`, not `roles`.** `tests/validate-eaos.py` already accepts `inherit|tiered` and `setup.sh` already installs agent files unstripped under any mode but `inherit`.
- **Agent files in the repository keep no `model:` line** (the validator requires that). `setup.sh` writes the line at install from `routing.yaml`.
- **`--decided` is required only on a task whose gate is on.** No existing test starts a unit on such a task.
- **A READY handoff is also refused for a broken learned rule**, not only a failing check. `finish` would refuse it anyway; the builder now hears it while it can still fix it. This is the `delegate2` failure (a rule switched off in 4 of 16 places) met at the unit.
- **`finish` already skips a check that passed against the same tree** (`gate_run`, "this exact command already passed against this exact code"). The handoff runs the same commands through `eaos check`, so nothing more is needed for "not run twice".
- **The models go on the report's cost line**, read from the ledger, so the report still ends with three lines and the front door's wording stands.
- **A person's answers are already counted**: they are typed in the chat, and the prompts line counts follow-ups from the transcript.
- **No new ledger fields.** Questions, answers, the lead's edits and restarted units are in each task's `state.json` (`units[].questions`, `lead_edits`, `lead_edits_refused`, a cancelled `edit` unit).
- **`eaos index` is also printed by the start call.**
- **After review (2026-12-05): a READY handoff on a gated task is held only against what the handoff ran.** The older `required_checks` loop no longer applies there, so a repository with no `test` check can hand off, and a check that fails as it did before the task does not block.
- **A rule is waived through the lead's answer**: `unit answer --waive R-nnn="why"`. It is recorded as `finish --waive` records it and applied at that unit's handoff and at `finish`. `unit handoff --waive` is refused on a gated task.
- **`unit start` refuses a brief over 1,000 tokens** when the lead's own `--decided` and `--unknown` lines are what can bring it under. There is no `--ref`: the lead names a file in one line.
- **`lead_edits` counts edits that landed**: a content hash is kept per call and an earlier call whose file is unchanged is dropped. On a goal the item in progress is counted. Known limit: edits issued in parallel can be undercounted.
- **A question is accepted only from a unit at work with no open question.** The five-line message is for READY; a QUESTION prints `U-nnn QUESTION` and its questions, and a BLOCKED handoff prints its own line.
- **Outside git** the READY message says `Changed: not read` and no check runs, as at `finish`.
- **The suites run on `tests/fixtures/routing.yaml`**, so changing a shipped model does not fail the gate. The validator refuses a kind on `inherit` behind a pinned agent file.
- **After the first real run (F1 `eaos9`, 2026-12-05: better work, 4.03M tokens against 1.44M).**
  The opening map is no longer the lead's first act: when the ask and a command or two name the files, the
  lead goes on without a reader (the map cost 680k and designed the fix, which the builder then read for
  again). A map reader locates and does not design. Reader and builder are spawned in the foreground (two
  lead responses were spent waiting). `--criterion` may be repeated and an id the task does not have is
  refused (three flags had kept only the last). What the lead wrote for a unit is never cut in the brief (a
  long `--decided` line had lost its end to an ellipsis). The front door gives `unit cancel` its `--reason`.
  Record: `lab/evals/results/2026-12-delegation-runs.md`.
- **After the second pair of runs (F1 and F2 `eaos10`: the same work at 1.4 and 2.5 times the tokens), an
  experiment, 2026-12-05.** Delegation is by tier, not by default: `delegate: tier` in `routing.yaml` hands
  the work to a builder only when the lead's model is dearer than `roles.build` (`models.order`, cheapest
  first). The lead's model is read from the host's transcript. A lead on the builder's model or a cheaper one
  builds itself: `lead_edits` does not count, and `unit start --kind build|edit` is refused without
  `--anyway "<why>"`. `always` is the rule as it was; `never` turns delegation off. A goal item is always
  handed over. An unknown model is the rule as it was. Also: `lead_edits` counts files, not edit calls (a
  change of three hunks had been cut in the middle); READY and a `finish` refusal print the next command;
  the checker's brief names the checks already run on this exact tree and carries the exact `verify` and
  `board post` forms. Why, with sources: `lab/research/2026-12-05-harness-loop-graph-research.md`.
- **After `eaos11` and the Fable-lead run (good work, no saving; the bill is the count of lead responses),
  2026-12-05, Siva's order.** (1) `finish` comes before proof. Where a checker runs, the lead's verdicts
  were never used, yet the front door and the READY line asked for them and a Fable lead spent five
  responses proving what the checker then proved again. Now `finish` is called bare; it answers CHECKER
  REQUIRED (the checker proves the criteria) or VERDICTS NEEDED (no checker: the lead proves them, with the
  command printed). READY's `next:` is the bare `finish`. (2) `init` says who builds before anything is
  read, and tells a lead that hands the work over to find which files change and not read them through;
  the front door asks for several files in one call. (3) A brief over 1,000 tokens starts with a note on
  stderr; the refusal moves to 1,500 (a refusal cost a whole lead response). This reverses "refuse a brief
  over 1,000", decided with Siva on 2026-12-04, on his word.
- **After F1 `eaos12` (a checker ran `npm i jsdom` in its scratch folder and worked a test harness for 58
  responses, 3.95M tokens; the same brief had cost 0.56M the run before), 2026-12-05, Siva's word.** Every
  checker's brief now gives the size of the change and an aim in commands (10, plus one a file, plus half
  the listed places, at most 40), and says: install nothing; a short scratch script with what is installed
  is fine, a harness that must be built is not, and what cannot be shown that way is
  `manual_confirmation_required` with what a person must try. The agent file and the verdict checklist say
  the same, forbid weakening one's own test to make it pass, and no longer tell the checker to run the suite
  again when the brief says it already ran on this tree. The aim is told, not counted: a checker cut off
  mid-way would leave no verdicts. Given up: on a project with no DOM test library, behaviour is again left
  for a person to confirm.

## Why

The named defect is what the lead hands down, not the builder's model. Today a builder gets the
unit, the criteria and a board view, and its only way out when unsure is `--blocked`
(`eaos/agents/eaos-builder.md`). Four records point the same way:

- Specific, early instruction changed the work (a criterion per thing asked, the tied-file note,
  a `forbid` rule). Late, general checking on a weak model did not.
- ECC's own trials: a fact that sits in the repository was found unaided in every arm; a fact
  only in the person's head passed 0 of 48 times without being obtained.
- A unit turn costs under half a lead turn on the same model (`delegate`: lead 52k a turn, unit
  22.7k). Whole-task delegation on F1: 581k and 5/5, then 285k and 4/5 when the unit was told to
  go fast, against 652k bare. One run each, Sonnet lead and Sonnet unit, no EAOS in the loop.
- Exploration was 31% of the last F2 run, all of it carried in the lead's context afterwards.

There is no run of a Haiku unit on record. Everything below about Haiku is a default to be
judged in real use, not a result.

This replaces the unbuilt `2026-11-27-builder-first-design.md`, the note "delegation is
unnecessary for work that is not complex", and, for four unit kinds, the September rule that no
agent pins a model.

## 1. Roles and models

`eaos/runtime/routing.yaml` holds a model per unit kind:

```yaml
models:
  mode: tiered       # `inherit` still works: every spawn on the session's model, as before
  roles:
    lead: inherit
    build: sonnet    # a builder
    edit: haiku      # a builder on mechanical work: text, copy, language, renames; no logic
    read: haiku      # a reader on a lookup: where is X, who calls Y
    map: sonnet      # a reader on the opening map (section 5)
    check: inherit   # the checker is never weaker than the lead
lead_edits: 2
```

- Unit kinds grow from `build | read | check` to `build | edit | read | map | check`.
- Under `roles`, `setup.sh` writes the `model:` line into the installed agent files
  (`eaos-builder` sonnet, `eaos-reader` haiku, `eaos-checker` none) and the doctor checks they
  match. `edit` and `map` use the same two agent files with the model given at the spawn.
- `unit start` prints the model to spawn with. On Claude Code the spawn hook refuses a spawn
  whose model differs.
- An `edit` unit that meets a judgement call stops with a question (section 3); the lead
  restarts the item as `build`. The spawn budget already counts one rebuild a unit.
- `lead_edits`: the guard counts the lead's edits to project files while a task is open and no
  unit holds the pen. The third is refused with "start a unit". `0` means the lead never edits.
- The report's closing lines name the model that built and the model that checked, and say so
  when they are the same. On a Sonnet session the checker is Sonnet judging Sonnet, which
  approved a defect twice in replays. This design does not fix that; it shows it.
- Host advisor (Claude Code `/advisor`): EAOS neither sets nor strips it. Units inherit what the
  person set. It reads the maker's reasoning, so it is not the checker.

## 2. Builder brief

`unit start` prints the brief; `eaos unit brief <task> <unit>` prints it again. The lead passes
it as it is and writes none of it by hand.

| Section | Source |
|---|---|
| Asked | the person's own words, already kept by `eaos_ask.py` |
| Item, criteria | `--title`, `--criterion` |
| Decided | `--decided "<text>"` (repeatable) plus board decisions in scope |
| Unknown | `--unknown "<text>"` (repeatable) |
| Rules, tied files | what the start call answered for the unit's paths |
| How to ask | the conditions in section 3 |

- Left out: repository facts the unit can read for itself, and the lead's transcript.
- `unit start` refuses a `build` or `edit` unit with no `--decided`. `--decided none` is
  accepted and recorded.
- Under 1,000 tokens. Longer detail goes in a file with a `--ref`.

## 3. Ask path

A builder cannot interrupt. It stops with a question, the lead answers, the same builder goes on.

**When a builder may ask**
- Once, in one batch, after reading and before its first edit: two readings of the ask; a choice
  that belongs to the person; something the brief lists under Unknown that the work turns on.
- Once more, later, only for a hard conflict: the work must leave its paths, break a rule,
  switch off a check, or a criterion cannot be met as written.
- Never for a repository fact. Otherwise it assumes, and lists the assumption (section 4).

**Runtime**
- `unit handoff <task> <unit> --question "<text>"` (repeatable). The unit is `asked` and keeps
  the pen. A third question handoff from one unit is refused; it hands off blocked.
- `unit answer <task> <unit> --text "<answers>" [--from person]`. Each answer becomes a board
  decision, so siblings and the checker see it. The unit is active again.
- `finish` refuses while a unit is `asked`.

**The lead**
- Answers itself when the ask, a recorded decision or the repository settles it.
- Passes to the person only what no record holds: once, batched, each with its own recommended
  default. That costs a prompt; a wrong guess cost a prompt and 0.3M to 0.5M tokens in the
  one-correction runs. `--from person` answers count in the report's prompts line.
- An answer that will hold next time also goes through `--learn`.

**Resuming.** Claude Code continues the same agent with its context (seen in the host's own
tool description, 2026-12-03). A host that cannot: spawn again with `unit brief`, which now
carries the answers under Decided.

## 4. Completion contract

- A unit's final message is the deliverable. `unit handoff` prints it and the unit returns it
  unchanged:

  ```
  U-nnn READY | QUESTION | BLOCKED
  Changed: <files, from git>
  Checks: <category and result, from the runtime>
  Assumed: <--assumed, or none>
  Not done: <--not-done, or none>
  ```

- Whoever spawns, collects: the lead reads that message and deals with every `Assumed` and
  `Not done` line before `finish`. It does not open the unit's files to work it out again.
- One unit for the whole task, unless the parts are independent or the work cannot fit one
  context. Goal items already split this way.
- Builder calls to the runtime go from five or more to one. `unit start` claims the pen for a
  `build` or `edit` unit. `unit handoff --ready` runs the required checks and the board diff
  itself, then releases the pen. `finish` does not run a check again on a tree that has not
  changed since the handoff.
- `eaos-builder.md` shrinks to: read the brief, ask or build, hand off, return the message.
- `eaos/agentic-os.md` stays under 2,000 tokens. "Work in units" is rewritten around this and
  gets shorter, since the runtime now does steps the lead was told to do.

## 5. Reader first, and an index that already exists

- For work beyond the `lead_edits` allowance, the lead's first act is one `map` reader given the
  ask. It returns at most 400 words: files to change, files tied to them, how the area is
  tested, and what it could not settle. The lead takes its paths to the start call and carries
  no file dumps.
- What the map could not settle is the first and cheapest place for a question to the person,
  before any unit exists.
- `eaos index` prints any index found in the repository (a graphify output directory, a codemap
  file with a freshness header) with how far behind `HEAD` it is, or says plainly that none was
  found. `eaos-reader.md` tells a reader to run it first. The start call prints the same line.
- The map is asked for before the task exists, so there is no unit to print its model. `eaos
  index` prints that too (`map` from `routing.yaml`), and the lead runs it before the spawn.
- EAOS builds no search and writes no codemap in this design.

## Hosts

| | Claude Code | Cursor, Codex |
|---|---|---|
| model per spawn | refused on mismatch by the spawn hook | to verify from host docs; else inherit |
| `lead_edits` | refused by the guard | advisory, no hooks |
| resume after an answer | same agent continues | to verify; else spawn again with the brief |

## Proof, with no floor runs

- Gate tests for each runtime change, in `bash tests/run.sh`: the brief's contents and its
  refusal without `--decided`; the question and answer states and the third-question refusal;
  the handoff message; one check run per unchanged tree; the `lead_edits` count; models written
  and checked by `setup.sh` and the doctor under both modes; the front door's token budget.
- `TestWhatTheLeadSeesAgrees` extended to an `asked` unit: status, packet and audit tell one story.
- Replay of audit, `goal next` and `status --packet` on a copy of a real `.eaos/` before install.
- Real use. The ledger already records the model of each unit. Added to what is recorded:
  questions per unit and who answered, lead edits refused, `edit` units restarted as `build`.
  Read after about ten real tasks.
- Rule for undoing a default: if more than one `edit` unit in three is restarted as `build`,
  set `edit: sonnet`.

## Not in this design

- Semantic search for large monorepos. Siva's point stands and is not answered here.
- A generated codemap, or one that grows from each task's map.
- A stronger checker than the session's model, or any change to how the checker judges.
- A rule that a pinned model never exceeds the session's. On a Haiku session `build: sonnet` is
  a model the person did not choose; they can set it to `inherit`.

## To verify in the plan, before the code that depends on it

1. The spawn hook's input carries the per-spawn model, and a way to tell which unit a spawn is for.
2. The guard can tell a lead's edit from a unit's by the pen alone.
3. Cursor and Codex: model per subagent spawn, and continuing a subagent.
4. Whether the ledger counts host advisor tokens. Until known, the cost line may read low when
   an advisor is on.

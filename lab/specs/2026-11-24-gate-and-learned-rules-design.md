# Design: two runtime calls, a rules file, and learned rules

Sections approved by Siva in the 2026-11-24 brainstorm; written spec approved by him the same
day, with the items under "Open for discussion" left open.

These are three additions to EAOS. They do not change what EAOS does: the task and goal levels,
the board, units, the independent checker, executed evidence and the conditional close all stay.

## Why

The first controlled comparison (`lab/evals/results/2026-11-floor-baseline.md`) showed released
EAOS reaching the same score as a bare host on two single-chat tasks while costing 2.16 times
(F1, a small fix) and 1.30 times (F2, a feature) the tokens. Three findings from those runs and
from earlier ones drive this design:

1. **Bookkeeping responses.** A lead response re-reads the whole context, 50k to 90k tokens in
   these runs. F1 EAOS spent 4 of its 19 responses only calling the runtime (310,975 tokens, 22%
   of the run). F2 EAOS spent 9 of 18 (704,109 tokens, 45%). In F2 the feature itself took 9
   responses, fewer than the bare run's 17.
2. **A guessed stakes level.** The same lint task drew internal stakes and a checker in run 14,
   and toy stakes and no checker in the F1 baseline. A guess made fresh each time is not a rule.
3. **Mistakes that repeat.** Agents satisfied the check in front of them twice: a `loose()`
   helper in run 16, which a checker approved, and `setTimeout(..., 0)` deferrals in the F1 bare
   run, which no score caught. Nothing carried the first lesson to the second.

Behind the third sits the problem Siva named: a human who knows the codebase knows that a change
in one place needs matching changes in two others; an agent reads only what it thinks it needs,
fixes the one place, and every check on that file passes. Later he may learn of a fourth place
nobody knew. The design has to tell the agent before it edits, enforce what is known, and take
in what is learned afterwards.

Ideas 1 to 3 of `lab/research/2026-11-24-harness-and-factory-ideas.md` are the source.

## Decisions taken in the brainstorm

| Question | Decision |
|---|---|
| When does this run? | Only when the human types `/agentic-os`. No always-on hook. |
| What triggers the checker? | A critical path, the size of the change, or its reach: any one. Strict: unknown reach counts as wide. |
| Who decides a correction becomes a rule? | The agent adds it; the human sees it in the report and the diff and deletes what is wrong. A rule waived twice is flagged for him to keep or remove. |
| How many runtime calls? | Two per task: one before the first edit, one at the end. A third only when the checker runs. |
| Token cost | Must fall from today's EAOS. See "Mileage rule". |

## The mileage rule

The unit of cost is the lead response, not the size of a command's output. One extra runtime
call costs about 70k tokens whatever it prints; work done inside the script costs none.

Nothing in this spec ships unless the floor harness shows, for the new version:

- the score is not lower than today's EAOS or the bare host;
- where the gate decides no checker is needed, tokens are within about 30% of the bare host;
- where the checker runs, tokens are at most the bare host plus about 350k, and below today's
  EAOS. A checker costs roughly 340k each time: about 170k for the unit and two more lead
  responses.

Estimates from the baseline runs, to be replaced by measurements:

| Task | Bare | EAOS today | This design |
|---|---|---|---|
| F2 feature (checker runs) | 1.19M | 1.56M | about 1.1M |
| F1 small fix, no checker | 0.65M | 1.41M | about 0.9M |
| F1 small fix, checker runs | 0.65M | 1.41M | about 1.3M |

F1 touches 12 files, so under the strict size rule the checker runs and F1 costs about what it
does today. Today's 1.41M bought no independent check; this would. Siva accepted that trade.

## Part 1: the rules file

**Where.** `eaos.rules.json` at the repository root, committed with the code. JSON because the
runtime is standard library only and must run on Python 3.9, which reads neither TOML nor YAML.

**Four parts.**

| Part | Holds |
|---|---|
| `checks` | The repository's own verify commands (lint, type check, tests), each with the paths it applies to |
| `critical` | Paths the owner marks as sensitive, each with a one-line reason and, optionally, a mark that it is deploy-shaped or about money |
| `checker_when` | The size limits above which the checker runs. Built-in defaults: more than 3 files, or more than 150 changed lines. |
| `rules` | The learned rules (Part 4) |

**What it replaces.** The stakes label the lead chose. The file and the diff decide.

**Path patterns.** Every place in the file (a rule's `scope` and `with`, a critical entry's
`paths`, a check's `when`) is a path or a pattern, matched the same way:

- The only wildcards are `*` and `**` (any run of characters, `/` included), `?` (one
  character) and `**/` (no directory, or any number of them). Every other character is itself:
  brackets and parentheses are literal, so `app/(dashboard)/[id]/page.tsx` means that one path.
- A pattern that names a directory covers everything under it: `src/payments`, `src/payments/`
  and `payments` all cover `src/payments/eu/charge.ts`. A trailing `/` means a directory only.
- A pattern may start at any directory, so a bare name matches any path component:
  `billing-webhook.ts` covers `src/lib/billing-webhook.ts`. A leading `/` pins the pattern to
  the root. A leading `./` is ignored. Matching is case-sensitive.

**Rule ids.** The file keeps a counter, `last_id`, that only goes up. The id of a removed rule
is never given to a new one, so a repository's `off` list or an old waiver cannot land on a rule
it was not written for.

**Three levels.**

| Level | Belongs there | Lives |
|---|---|---|
| Repository | Anything naming this codebase's files, commands or domain | `eaos.rules.json` in the repository |
| The user, all repositories | Lessons about a language or framework, or about how he wants agents to work | `~/.eaos/rules.json`, outside the directory the installer owns, never overwritten by an install |
| EAOS itself | Lessons true for any user and any code | The checker definition and the checklists, changed only by an EAOS release |

Both files have the same format and one reader. The gate applies both. A repository may switch
off a user-level rule by its id.

**First version.** Written by the script, with no model tokens, on the first start call in a
repository that has none. It reads the commands the repository declares (`package.json` scripts,
`pyproject.toml`, a `Makefile`) and suggests critical paths from directory names such as auth,
payment, billing, migration and secret. Suggested critical paths are active at once, so a draft
errs toward checking. The human is never required to edit the file before work begins.

**Missing parts.** No `checks` that apply to the changed paths: the gate says so, and the
existing rule still holds, that a task which changed files needs one executed check before it
can finish. A check that fails exactly as it did before the task (Part 3, "A check that fails")
counts as that executed check. No `critical` or `checker_when`: the built-in limits apply.

**A part that cannot be read.** Never skipped. A rule, a check, a critical entry or a limit the
reader does not understand is a problem of the file (see "Failure handling"). If one reaches
the gate all the same, a rule is a violation, a check fails, a critical entry covers every path
and a limit counts as 0.

**Commands.** A command runs only from the repository's file, where a diff shows it. `checks`
and `require` rules in the user-level file are never run; both calls name them as ignored.

**Not in the file.** Anything about one task, and prose beyond one-line reasons.

## Part 2: the start call

**When.** Once, immediately before the first edit. By then the lead has explored and knows what
it plans to change. It replaces the working-tree check the lead already makes at that moment, so
it adds no response.

**Command.** The existing `eaos task new` with `--brief`, carrying in one call: the title; the
acceptance criteria (`--criterion "AC-1: ..."`), and scenarios when the work changes behaviour
(`--scenario "title | given | when | then"`); the paths the lead plans to change (`--paths`,
which already exists). No new verb for a task: the hook that binds a chat to its task recognises
`task new`, and that part of the hook is not to be touched. A task created without `--brief` has
no gate and behaves as it did before. A goal item, which the runtime creates itself, makes its
start call with `eaos rules <item> --paths ...`.

`eaos rules <task> --paths ...` turns the gate on for a task that already exists, so the task
may have been edited before the gate could see it. The call compares the code with the snapshot
taken when the task was created. If they differ, or the task has no such snapshot, the tree line
says so, the reach is unknown at `finish` and the checker runs. For a task that is not a goal
item, the paths already modified at that moment go on the checker's list. A goal item starts
after other items' work, so for it only the reason is given.

The call also records the starting commit and a content hash of every file that is already
modified or untracked, in the directory it runs in and in the rest of the git repository. The
task's existing starting snapshot is a single hash and cannot say which files changed. When git
cannot list what was already modified, the call says so in one line, and everything that differs
from the starting commit will count as the task's change. The starting point is taken once:
asking again with `eaos rules <task> --paths ...` prints the answer and moves nothing.

**Files already modified at the start.** One that matches a planned path is the task's change,
and the gate judges all of it: editing first and calling second does not take an edit past the
rules. The tree line says how many were taken this way. The others are somebody else's work.
They are not judged while they stay as they were, and `finish` says how many in one line, only
when there are any.

In the same record the call keeps where the work tree stood: the branch checked out, the tips of
the other local branches, the stash entries, and a hash of `.git/info/exclude`. The gate uses
them to tell whether work was moved out of the tree during the task (Part 3, "When reach is
unknown").

It records a hash of `eaos.rules.json` as well, and the id and a hash of every user-level rule in
force in the repository (Part 4, "Safeguards").

**The checks as they stand before the task.** In a repository whose lint, types or tests are
already red, a gate that stops on any failing check stops every task, and each one comes back to
the human. So the call that turns the gate on runs each check that applies to the planned paths
once: every check when no paths were given, and the command of a learned required-check rule
that is in scope. They run one at a time, with the time limit `eaos check` has. For each check
the call keeps its name, its command and its exit code. For one that fails it also keeps the
lines it printed, as a multiset: from each line the colour codes, the path of the working
directory, every number (line and column, a count), a duration with its unit and its brackets
(`(12 ms)` after a test, printed only when it was slow), the plural of the word a count
stands before (`1 problem` where `2 problems` stood is no new line) and the amount of white
space are taken out, empty lines are dropped, and what is left is stored as a short hash with
a count. Two runs that fail the same way give the same multiset, wherever the failures now sit.

A check has no starting result when it timed out, did not run to its end (it could not be
executed, was not found, or a signal ended it), printed nothing, printed more than 5,000
different lines, or changed files while it ran. A check that cannot run is not a check that
fails as before: `finish` blocks on it, as it always did. Files a check wrote at the start
count as already there, not as the task's change. A check named for files that lie under a
planned directory or pattern (`src/**/*.ts`, with `src` planned) is run at the start too.

This is kept beside the task in `.eaos/T-nnn/checks-start.json`, not in its state. The result
of a check is also kept under `.eaos/checks-start/`, named by its command, the starting commit
and the hashes of the files already modified, so a second task that starts from the same tree
does not run the check again. The start call therefore takes as long as the checks it has to
run, once per tree.

**Planned paths that name nothing.** Paths are read from the directory the call runs in. When
that directory is below the top of the git repository, and a planned path names nothing as
given but does once the directory's own prefix is taken off (`platform/src/app/page.ts`, given
from `platform/`), the path without the prefix is used and one line says so. Without this no
rule could match such a path, and a file already modified could not be taken as the task's. A
planned path that names nothing at all (no file, no directory, no tracked file it covers, and
not plainly a file to be created in a directory that exists) stays as given, and one warning
line lists up to three such paths and how many there are.

Both calls only read git. No git command they run takes the index lock or rewrites the index,
so another session may stage or commit in the same repository meanwhile.

**What the script does.**

1. Creates the EAOS state and the rules file if either is missing.
2. Creates the task and records the criteria and scenarios. Ids are fixed here, as today, and
   scenarios recorded here count as written before the build.
3. Reads the working tree.
4. Runs the checks that apply to the planned paths, unless another task already ran them from
   this same tree, and keeps what the failing ones printed.
5. For the planned paths, looks up what applies: learned rules in scope, files that history says
   usually change with them, critical paths they reach, and the checks the gate will run.

**What it prints.** A capped answer. Illustration:

```
T-014
tree: 3 uncommitted paths not from this task (branch feat/x)
planned: platform/src/lib/plan-resolver.ts
  rule R-007 change-together: billing-webhook.ts, usage-job.ts, export-job.ts
  history: usually changes with entitlement.ts (7 of 9 commits)
  critical: reaches **/payments/** (money)
  note R-012: no setTimeout(..., 0) in effects
gate will run: lint, typecheck, test
when done: eaos finish T-014
```

When every check passes, the answer is exactly this. When one or more already fail, one line is
added before the last, and no more: `already failing before this task: lint; finish will block
only on failure lines that are new`. A check that has no starting result is named in that same
line with the reason, and `finish` will block while it fails.

**The cap.** It limits what is printed, never what is enforced: the gate applies every rule in
scope whether or not it was shown. The ceiling is the existing lead board budget (1,500 tokens);
a typical answer is a few hundred. Order when space is short: change-together rules and critical
paths first, because they prevent a missed place; then history couplings; then forbidden
patterns and notes, which the gate catches cheaply. Anything left out is counted on one line
(`+9 more rules apply, all enforced at the gate: eaos rules T-014`), which the lead may fetch at
the cost of one response. That read-only listing is the one new verb in this design. A plan with so many paths that the answer overflows badly is reported
in one line as a sign the work may be a goal; the lead still decides.

**Goals.** Each item is its own task and makes its own start call for its own paths. An item is
created when the goal is cut into items, so by its start call the code has usually changed: its
gate is then late (see "Command"), and its checker runs.

**Limits.** It answers only for the paths named. Unplanned edits are picked up by the gate. The
history line needs git history. A lead that edits a planned path before calling it still gets the
gate on that edit; the lessons then arrive as a catch, not a warning. An edit made before the
call to a path that was not planned is not judged: it is counted at the start and said at
`finish` (see "Files already modified at the start").

## Part 3: the gate

**Command.** The existing `eaos finish`, called once when the lead believes the work is done. No
new verb.

**What the script does, in order, with no model tokens.**

1. Works out the change: every file that differs from the task's starting snapshot, new files
   included, EAOS's own state directory excluded. If git cannot say what changed (a command
   fails or times out, the index is corrupt, the starting commit is gone), the gate stops there
   with one line: nothing is learned, waived, run, recorded or closed.
2. Runs the checks from the rules file that apply to those paths and records each against the
   current code, as `check` does today. This keeps "a check must execute after the last edit"
   without the lead having to remember it. A check that fails is held against what it printed
   at the start call (see "A check that fails").
3. Applies the learned rules to the change.
4. Works out the reach: files the rules tie to the change; files history says usually move with
   it; files that use what changed; and whether any of these sit in a critical path.
5. Decides whether the checker runs.
6. Records verdicts and closes, or stops and says why.

**A check that fails.** The gate stops on new failures, not on old ones.

| At the start call the check | At `finish`, when it fails |
|---|---|
| passed | Not ready, in the one line there always was. |
| failed, and what it printed was kept | The new lines are those there are more of now than at the start. None: one line says the check is still failing as before the task with no new failure lines, it does not stop the finish, and it counts as the executed check a task that changed files needs. Some: not ready, and only the new lines are printed, as the tool printed them, at most 15 and then a count, with the path of the full log. An exit code that says the check did not run to its end (126 or more, or ended by a signal) is a new failure whatever it printed. Another exit code than at the start, with no new line, is said in that one line and does not block: some tools exit with the number of failures. |
| has no starting result: it was not run then (it did not apply to the planned paths, or it was added since), or see Part 2 | Not ready, and the line says there is no starting result to compare with, and why. |

A check that failed at the start and passes now is a pass. The closing line of `finish` and the
report name every check that was already failing, so the human's walkthrough is honest about it.
A check found failing as before is not run again by a later `finish` on the same code.

When a planned path was already modified at the start call, or the gate was turned on late for
a task that is not a goal item, what the check printed "before the task" was taken with this
task's edits already in the tree, and a failure they added looks old. The comparison is still
made, but nobody has told old from new: the reach is unknown, the checker runs, and those paths
are on its list.

**What decides the checker.**

| Condition | Checker |
|---|---|
| The change touches or reaches a critical path | Runs |
| The change is over the size limits | Runs |
| History says a file usually moves with a changed file, and it did not | Runs; that file goes on the checker's list |
| Reach could not be worked out, or the lookup passed its time cap | Runs |
| The rules file was edited outside the runtime, a user-level rule was removed or changed outside the task, or the task itself removed or weakened a rule (Part 4, "Safeguards") | Runs |
| A learned rule in scope needs judgment | Runs |
| The lead recorded scenarios | Runs; scenarios need a checker's verdict, as today |
| None of the above | Does not run. The executed checks and rules are the evidence. |

A history coupling never blocks by itself: it is a probability, so it sends the work to the
checker. A rule the human taught is knowledge, so it blocks.

**When reach is unknown.** "Could not look" is never read as "nothing found". Each of these
makes the reach unknown; the gate names which, the checker runs, and the paths go on its list:

| What the gate could not look at | On the checker's list |
|---|---|
| A path changed in the git repository outside the directory EAOS runs in: no rule or check saw it | That path |
| A changed file whose added lines were not read or not all read (binary, a new file over 1 MB, unreadable, a repository inside this one, a diff that does not add up): no forbidden pattern was looked for in it | That file, with the reason |
| A changed file whose users cannot be searched for (a language other than JS/TS and Python, a script with no extension, a name used in more than 200 files, a lookup that failed or ran out of time) | That file |
| History that cannot be read (no commit yet, git failing) | Every changed file |
| Another branch is checked out than at the start call | Nothing: the work may be on the other branch |
| A local branch other than the task's own has a tip that no branch had at the start, and that is not the tip of the task's own branch (work committed aside, and the branch switched back) | Nothing: the branch is named in the reason |
| The stash holds an entry it did not hold at the start call | Nothing |
| A `.gitignore` is among the changed files, or `.git/info/exclude` is not what it was | The `.gitignore`: the checker says what it hides now |
| The branch, the stash or the ignore file could not be compared with the start (git failing, a task started before they were recorded) | Nothing |
| The gate was turned on after the task's code had changed (Part 2) | The paths already modified then, unless the task is a goal item |
| Not a git repository | Nothing: the gate cannot see the change at all, and says so |

Commits on the branch the task started on, and a stash entry that was already there, are no
reason: that work is in plain sight. The check for moved work does not see a commit that was
made and then dropped from every branch (reset, or its branch deleted), a new `.gitignore` that
ignores itself, the user's global ignore file, or a tracked file git was told to skip
(`skip-worktree`, `assume-unchanged`).

The list holds at most 15 places, the heaviest first: the rules themselves (the rules file
edited outside the runtime, a rule removed in the task); anything in a critical path; the places
a waived change-together rule let go, and what history ties to the change; files that use a
changed file; and last what the gate could not look at. When the cap cuts the list, the
places cut are kept in the task state and written to `.eaos/T-nnn/places-cut.txt`. The line
that counts them names that file, and the checker says in its own verdict how it covered them.

**Three outcomes,** each a short capped message.

- **Done.** Verified, or conditional with what is left for the human. The task closes.
- **Not ready.** A check has a failure it did not have before the task, or a learned rule is
  broken; each is named. The lead fixes it and
  calls again, or waives a rule with a recorded reason. Waivers are counted (Part 4). Only a
  change-together or a forbidden-pattern rule can be waived. A waiver for any other rule, or for
  one that cannot be applied, is refused in one line and not recorded.
- **Checker required.** The message is the checker's brief: the criteria and scenarios, the list
  of places it must account for, the snapshot and the commands. The lead starts `eaos-checker`
  with it and calls `finish` again when the checker has recorded its verdicts.

**The checker's obligation.** Every place on the list gets one of three answers, with evidence:
changed; checked and unaffected; or not relevant. An unanswered place fails the check. This is
what stops a checker grading from the diff alone, as happened in run 14.

**How the refusal is made real.** Until now "checker required" was an instruction in the front
door. The gate registers one criterion per place on the list (`P-001`...) and one for the check
itself (`CHK-1`); `finish` already refuses while a declared criterion has no verdict. Where the
hooks are installed it also requires that a subagent was started after the gate asked. If the
code changes after the check, those verdicts are dropped and the gate asks again.

**Stakes.** They stay in the runtime, computed by the gate: no checker needed is today's toy;
checker needed is internal; a critical path marked as deploy-shaped or about money is
production, which keeps the security checklist and the executed rehearsal. The lead may raise
the level and may not lower it. `--stakes` is still accepted on `task new`.

## Part 4: learned rules

**A lesson** is anything the human says that the repository does not show: a place that must
also change, a pattern not to use, a check that must run, a way the checker should judge. It may
come from a mistake the agent made or from something the human learned elsewhere.

**Recording, with no extra response.** The lead passes the lesson in whichever runtime call it
makes next, the start call or `finish`, as one structured argument:

```
--learn '{"form":"together",
          "scope":["platform/src/lib/plan-resolver.ts"],
          "with":["billing-webhook.ts","usage-job.ts","export-job.ts"],
          "why":"plan changes must reach billing, usage and export"}'
```

The script validates it, gives it an id (`R-` in the repository file, `G-` in the user's),
chooses the level (it names a repository path: repository; it is about a file type, or the human
said "everywhere": user), writes it, and at once checks the codebase and recent history against
it, printing one line: where it is already broken, or that it is clean.

**The same argument carries a rule's whole life.** "There is a fourth place" widens the existing
rule in place. "That rule is wrong" removes it. "Keep it", after a flag, marks it kept.

**Five forms.** The lead uses the strongest that fits.

| Form | Checked by | Blocks `finish` |
|---|---|---|
| Change-together | The script, on the list of changed files | Yes |
| Forbidden pattern | The script, on added lines only | Yes |
| Required check | The script, by running the command | Yes |
| Checker instruction | The checker, when the change is in scope | Through the checker's verdict |
| Note | Nobody; shown at the start call | No |

**Safeguards.**

- A new forbidden pattern that already matches more than 20 places in the codebase is stored as
  a note and flagged. A rule that fires everywhere is noise.
- A rule waived twice is listed in the report for the human to keep or remove.
- Every rule added, widened or removed in a task is listed in that task's report and shows in
  the diff of the rules file.
- A rule that runs a command (`require`) is always stored in the repository file, never at the
  user level, so a diff shows it to the human. Otherwise a model could plant a command that runs
  in every repository.
- `eaos.rules.json` is left out of the code snapshot: teaching or waiving a rule never voids a
  check or sends finished work back to the checker.
- The file is watched by hash instead. The start call records its hash, and the runtime updates
  the record after each write it makes itself (the draft, a lesson, a waiver, from this task or
  another one open in the repository). At `finish`, any other difference, the file being removed
  included, is reported as "rules file edited outside eaos": the checker runs and the file is the
  first place on its list. Once the checker has accounted for it, that edit is settled; a later
  edit is a new one and sends the work back.
- The user-level file is outside the repository, so no diff shows an edit to it. The start call
  records each user-level rule in force in the repository: its id and a hash of what it asks.
  At `finish`, a recorded rule that is gone or different, and that this task's own lessons did
  not touch, is named in the reason; the checker runs and the file is on its list. A rule added
  meanwhile is not looked at, because a session in another repository may have learned it. A
  waiver or a `keep` recorded by another session does not make it another rule.
- A lesson that removes a rule, or makes an existing rule ask for less, still happens and is
  still reported. The task it happens in goes to the checker: the rule id is in the reason, what
  the rule asked is on the checker's list, and a check made before the removal does not answer
  for it. Removing a rule is the one way past it that is not a waiver. Today only `remove` does
  this; widening and `keep` take nothing away.
- A lesson is looked at against the tracked files before it is kept. A place that matches no
  file, or a bare name in `with` that several files carry, is stored with a warning. A pattern
  that cannot be run over the codebase within its time budget is rejected and not stored. The
  one-line answer says "clean" only when every file in the rule's scope was read.

**From the checker.** When the checker fails something no rule covered, the lead records it the
same way, marked as coming from the checker.

**The fourth place nobody knew.** It cannot be caught at the time, by this or by a person. It
costs one turn, once: the human says it, EAOS fixes it in that turn, the rule is widened, and the
script reports where the codebase or recent history already broke the widened rule.

**The weak point.** Recognising that the human just said something worth learning is done by the
model, from one instruction in the front door. Nothing forces it. Two limits on the damage: the
human can say it outright ("remember this"); and the floor harness tests it.

## Accepted limits

Known, and left as they are.

- **The gate trusts `.eaos/T-nnn/state.json`.** The starting point, the hashes and the
  checker's verdicts are all there, and a lead with a shell can edit the file. A signature
  would not help: the key would sit on the same disk.
- **Without the session hooks the lead can record the checker's verdicts itself.** The
  requirement that a subagent was started after the gate asked exists only where the hooks are
  installed.
- **`keep` on a flagged rule is permanent.** A rule marked kept is never flagged again, however
  often it is waived afterwards.
- **A bare file name in `with` is satisfied by any file of that name.** `usage-job.ts` is met by
  a change to any `usage-job.ts` in the repository. A warning is given when the rule is learned
  and several files carry the name.
- **Work hidden on purpose stays hidden.** A commit that is then reset away, a side branch that
  is deleted after switching back, an ignore file that hides itself and its directory, a file
  marked `skip-worktree`, and the user's global ignore file are not seen. The gate is built for
  a lead that looks through a pipe, not for one that hides its work; the second is a matter for
  the checker and for the human reading the diff.
- **Files already modified before the start call, outside the planned paths, are not judged.**
  `finish` says how many there were.
- **A failure that moves is not seen when the tool's lines do not carry the path.** Failure
  lines are compared without their numbers. One error fixed and the same error, with the same
  message text, added elsewhere in that file, or in another file that already had failures, is
  the same multiset of lines when the tool prints the path on a line of its own, or not at all.
  A line that carries its path is seen, and so is the first failure in a file that had none.
- **A starting result is as old as its tree, not as its tools.** It is reused by command, commit
  and modified files. A linter upgraded in an ignored directory meanwhile is not in that name.
- **Output that differs from run to run in more than numbers** (a random id, a temporary
  directory name, the name of the day) reads as new failure lines, and blocks. So does a total
  line that changes its wording with the count, beyond a plural: `tsc` says "Found 1 error in
  src/a.ts:3" where it said "Found 2 errors in 2 files".
- **A check that applies only to paths that were not planned has no starting result.** If it
  already failed, `finish` blocks on it as it did before this comparison existed.

## Fitting it in

- **Front door.** The "Start" section is rewritten around the two calls and `--learn`, and stays
  inside its 2,000-token budget. The stakes paragraph goes.
- **Unchanged.** The goal level, the board, units, the checker's definition, every hook.
- **Code layout.** Two standard-library modules beside the runtime, each with its own tests, as
  with the ledger: one for rules (read, validate and write both files; apply the five forms to a
  diff), one for reach (history coupling, users of a changed file, critical-path matching).
  `task new` and `finish` call into them; the main script grows only by that wiring. Installer,
  doctor and validator learn the new files.

## Failure handling

| Failure | Behaviour |
|---|---|
| A rules file is not valid JSON, or holds anything the reader does not understand (a mistyped form, a key given twice, a part of the wrong type) | The start call still creates the task, says what is wrong in one line and carries on with what it understood. No lesson is stored and the file is not written until it is fixed. `finish` stops and names the problem. A broken file must never silently mean "no rules", and the runtime never overwrites a file it did not understand. |
| Git cannot say what changed | `finish` stops with one line. Nothing is recorded or closed. |
| A check command cannot run | That check is "could not run". The task can only close conditional, as today. |
| A check times out at the start call, or the call is stopped while its checks run | The check has no starting result: `finish` blocks while it fails, and says why. The gate is already on by then. |
| No git history, or history that cannot be read | The start call says so. At the gate the reach is unknown, so the checker runs. Rules and usage lookups still work. |
| A reach lookup passes its time cap | Treated as unknown, so the checker runs |
| A `--learn` entry is malformed | Rejected with the reason. The rest of the call still happens. |
| The user-level rules file is missing | Created on the first user-level lesson |

## Tests

- Each rule form against small crafted diffs.
- Reach against a throwaway git repository with a written history.
- The start output: cap, order, and the "+N more" line.
- All three `finish` outcomes, and the checker's obligation on the list.
- A check that fails before and after, with and without new lines; the reuse of a starting
  result; and that a repository whose checks pass prints not one line more.
- `TestWhatTheLeadSeesAgrees` extended to the start output and the `finish` message.
- Every existing runtime test keeps passing; `--stakes` is still accepted.
- Before release: replay on a copy of real `.eaos/` state.

## Acceptance, on the floor harness

| Run | Must show |
|---|---|
| F1 and F2 with the new version | Score not below either existing arm |
| F2 | Tokens below today's EAOS and below the bare host plus 350k |
| F1 | Tokens below today's EAOS |
| F1 again, with a user-level rule against the `setTimeout` deferral | No such workaround left in the code |
| A two-turn run where the second turn is a correction | The rule is in the file |

About five runs and 5M tokens on a Claude Pro plan, run one at a time with Siva's go-ahead.

## Out of scope

- An always-on, hook-triggered gate.
- A lasting map or semantic index of the codebase. Here the whole picture comes only from the
  human's rules and from commit history; coupling by meaning that neither records stays invisible.
- A queue and pull-request flow, the report shape, seeing the screen, an automatic meta loop.
- Corrections given in chats that did not start with `/agentic-os`.

## Open for discussion

Raised by Siva on approving this spec. None of these is built here.

- **Search by meaning, as a step and not an index.** Before the start call, when the change is to
  a shared concept, the lead looks for every place that concept lives and feeds the result into
  the planned paths. On Cursor the host has such a search. On Claude Code it would be a small
  read-only unit; the probe measured a tool-restricted unit starting at about 5k tokens.
- **To discuss once these changes are done and measured:** a queue and pull-request flow, the
  report shape, seeing the screen, and an automatic meta loop.

## Dependency

The three additions do not need the token ledger to work. Measuring them does: `lab/floor/` and
the transcript reader it uses are on the unmerged branch `feat/token-economy-phase0`. This work
is cut from that branch. Doing so merges nothing into `main` and installs nothing.

---
description: Run the Engineering Agentic OS on a task (v4 — the model leads; EAOS constrains actions and evidence, not reasoning).
argument-hint: <task description>
allowed-tools: Task, Agent, Read, Write, Edit, Bash, Glob, Grep
---

# EAOS

Task: **$ARGUMENTS**

EAOS gives you three things you cannot give yourself: working state that outlives a
context (the board), a check made without your reasoning (the checker), and evidence that
cannot be talked into existence (the runtime). Everything else is your judgement. This file
is loaded once; follow-up messages are plain conversation. **Do not re-run this command in
a live context.** In a fresh context on an existing task, run `eaos status --packet <task>`
first.

`E=~/.claude/eaos/bin/eaos` (or `eaos/runtime/eaos` in a checkout). Its exit codes
are binding: 0 ok · 1 refused (budget, gate, not ready, blocked) · 2 usage · 3 conditional ·
4 lock busy, retry. No CLI installed → tell the human to run `setup.sh` and stop.

## Task or goal?

Fits one chat: a **task**, continue below. Bigger (a product, a feature set, a backlog, an
investigation that will spawn work): a **goal**, load `checklists/goal.md` and follow it. If the
argument is `next`, `status` or `accept`, it means the open goal: `$E goal next|status <goal>`.

## Two calls

Explore read-only first. **Immediately before your first edit**, one call:

`$E init && $E task new "<title>" --brief --kind feature|bug|chore|incident|question --paths <files you plan to change, comma-separated> --criterion "AC-1: <what must be true>" [--scenario "<title> | <given> | <when> | <then>"]`

It answers for those paths: work already in the tree that is not yours (never stage, commit or
revert it; new branch unless told otherwise), rules this repository has learned, files history says move with yours, critical paths
you reach, and the checks the gate will run (it runs them once now: allow it their time). **Act
on it before you edit: it is how you learn the change belongs in three places, not one.**
Criterion ids are fixed here: the spec's own when it has them, else `AC-1..AC-n`; nobody invents
others. **One criterion for each thing the ask names, written as what the person will see or do
there** ("Recent activity lists the latest events", not "there is a Recent activity section").
Where the ask leaves something open, decide, and say so in it. Add scenarios (end-to-end expectations) when behaviour
changes; builders never read them.

When the work is done, one call:
`$E finish <task> --verdict "AC-1=verified: <what ran, what happened>"`
It runs the repository's checks, applies the learned rules, looks at what the change reaches,
and decides by rule whether an independent checker runs:
- `NOT READY` (1): a check has failures it did not have before the task, or a learned rule is
  broken. Fix and call again; a rule that truly does not apply here: `--waive R-nnn="why"`.
- `CHECKER REQUIRED` (1): start `eaos-checker` **in the foreground** (`run_in_background: false`)
  with exactly the brief printed plus `checklists/verdict.md`, **never your transcript or claims**.
  On approval it closes the task itself: report, with no further call. `finish` again only
  after fixing what it rejected, or if its reply does not say the task closed.
- closed: 0 verified, 3 conditional. Nothing to do after all?
  `$E episode close <task> --abandon --reason "..."`.

**Learn.** When the human corrects you, or says something the repository does not show (another
place that must change, a pattern not to use, a check that must run, how to judge something),
pass it in your next call so it is not repeated:
`--learn '{"form":"together|forbid|require|check|note","scope":["<path or glob>"],"with":[...],"pattern":"<regex>","cmd":"...","text":"...","why":"<one line>"}'`
(only the field its form needs; strongest form that fits; `{"op":"widen|remove|keep","id":"R-nnn"}`
changes a rule). Tell the human each rule added, widened, removed or flagged.

Two words in the ask are never assumed: a deliverable class (*workflow, pipeline, CI/CD, deploy,
release, migration, rollout*) is a blocking question unless the codebase shows the house
pattern; an identity or attribution constraint (author, e-mail form, "only my name") becomes an
acceptance criterion. Never add `Co-Authored-By` or "Generated with" trailers unless asked. Read
`checklists/intake.md` for anything beyond a trivial change.

## Work in units

Trivial or small work: do it yourself. Otherwise cut the task into units of one plan item:

1. `$E unit start <task> --title "<item>" --kind build|read|check --scope <globs> --criterion AC-n` → `U-nnn`
   (the criterion it serves: a unit serving nothing is scope creep, a criterion nobody serves is dropped)
2. Build units claim the pen: `$E writer claim <task> --unit U-nnn`. **One writer per
   workspace.** Parallel build units only on disjoint scopes in separate worktrees.
3. Post what others need on the board, never in prose to yourself:
   `$E board post <task> --type finding|decision|risk|question|claim --summary "<≤400 chars>" --ref <file> [--unit U-nnn] [--severity ...] [--invalidates U-nnn]`
   A finding that breaks another unit's assumption carries `--invalidates` that unit.
4. Before any handoff: `$E board diff <task> --unit U-nnn` and reconcile each entry
   (`$E board reconcile <task> U-nnn --entry B-nnn --disposition acted|not-applicable --note`).
5. Evidence, not claims: `$E check <task> --category test --cmd "<project test command>"`
   (also lint, type, build, rehearsal). It binds to the code snapshot; edit the code and it
   is void. Then `$E unit handoff <task> U-nnn --ready`, or `--blocked --reason` when stuck.

Spawn help through the Agent tool with these definitions and **only** these inputs:
- `eaos-builder` — a build unit. Give: the unit, criteria, `$E board view --for unit --unit U-nnn`,
  `checklists/build.md`. Nothing from your transcript.
- `eaos-reader` — research or a second opinion, read-only, any number in parallel within
  `budget.max_parallel_readers`. Give: the question, scope, `checklists/research.md`.
- `eaos-checker` — only when `finish` says CHECKER REQUIRED, as above.

If this host truly cannot start a fresh context, say the check needs a new chat and stop. Never
grade your own work.

The spawn budget follows the work: read it from `$E status`, never from `config.json`.  If no checker slot remains, the
task is BLOCKED on the human (`$E loopback --class hard_blocker`), never "checked by me".

**Human gate, always, before doing any of these:** push or merge to a shared branch, deploy,
run a migration, spend money, delete data, and **rewriting history on any branch you did not
create in this task** (rebase, force-push, filter-branch, amend of a pushed commit). Prepare
it, show the exact command, and stop.

## Checklists (load on demand from `~/.claude/eaos/checklists/`)

goal · intake · build · research · review · security · test-adequacy · verdict · deploy-rehearsal ·
operability · incident · reporting. Load one when its trigger applies.

## Finish

`finish` refuses until every criterion, every place the checker was given and every scenario has
a verdict with evidence: `verified | failed | blocked | not_reproducible |
manual_confirmation_required`. Nothing that did not execute is `verified`; every high or
blocking risk on the board has one too (`--criterion R-B-nnn`). Then tell the human. **Open with
the `Asked` line `finish` printed, then one line for each thing asked: what they get. End with
the three lines printed under it (prompts, what was caught, cost), as they are.** Between: what
was built, checked with proof, decided, not done, what needs them. Lines not in the reply you
got: `.eaos/<task>/artifacts/final-report.md`.

## Context

Watch `$E status --packet`: when it says OVER CEILING, finish the current unit, hand off,
and tell the human to start a fresh session with the packet. Detail belongs in files with a
`--ref`, never in the board summary or your own narration.

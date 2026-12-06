---
name: goal
description: Load when the ask is bigger than one chat (a product, a feature set, a backlog, an investigation that will spawn work); covers the plan in one call, the lock, how the runtime carries the goal from item to item, and acceptance of the whole.
sources: [lab/specs/2026-09-17-eaos-v4-architecture.md, lab/specs/2026-12-06-factory-line-design.md, lab/evals/results/2026-09-18-v4-first-runs.md (T-017 invented its own backlog; T-029 forced a goal into one chat)]
---

# Goal checklist

A goal is a task of kind `goal`. It owns the intent; ordinary tasks do the work. Nothing is carried
between chats except `.eaos/`.

## 1. Plan it in one call, then stop for the person
- Write one plan file from `templates/plan.md`, outside the repository's tracked files (for example
  `.eaos/plan.md`): requirements `R-1..n`, design decisions `D-1..n` (`checklists/design.md`),
  constraints, non-goals, acceptance `A-1..n`, a `## Context` section with what only the person knows,
  and `## Items`. One checkable statement a line, the id first. Acceptance lines are end-to-end and
  observable ("an 8-day-old link does not redirect"), not "tests pass".
- Default to assumptions and record them. At most three blocking questions, in one round.
- Write the file and record it in the same command: `cat > .eaos/plan.md <<'EOF' ... EOF; $E goal plan --file .eaos/plan.md`.
  It makes the goal, checks that every requirement is served, and prints the contract.
- **Show the person what it printed and stop.** A wrong contract executed faithfully is the worst
  outcome here. The runtime refuses a lock in a chat where nobody typed since the plan.
- To change the plan before the lock: edit the file and run the `goal plan <goal> --file` call it printed.

## 2. The lock makes the items
- After the person's yes: `$E goal lock <goal>`. It makes one task an item, in file order, and prints
  the first with its start call.
- After the lock the contract changes only through `$E goal amend --file ... --reason "<who asked, why>"`.
  Never reinterpret a requirement quietly; never edit `.eaos/<goal>/intent.md` by hand.
- Work found later: `$E goal item <goal> --title "..." --kind investigate|build|fix|ship --serves R-1 [--honours D-1] [--after T-nnn]`.
  An `investigate` item may serve nothing. `$E goal check <goal>` says whether the plan still covers the contract.
- An item of kind `ship` is work (a release note, a version bump). It is not the verb `eaos ship`,
  which the person runs after the goal closes.

## 3. From item to item
- Each item is its own task under the normal front door: the start call the runtime printed
  (`$E rules <item> --paths ...`), a builder, `$E finish <item>`, the checker when the gate asks for one.
- When an item closes, `finish` prints `GOAL <goal>: n/m items closed` and a `next:` line. Do what it
  says: start the next item in this chat, with no report in between. `$E goal next` prints the same.
- Before you stop for a person: `$E goal wait <goal> --reason "<what they must decide>"`.
- When the `next:` line says to stop for a fresh chat, stop and say so (`/agentic-os next`).
- Independent items on disjoint scopes may go to parallel builders in separate worktrees; the pen rule holds.
- An item that closes without a pass blocks the goal. Fix it with a new item; do not reopen verdicts.

## 4. Acceptance
- When every item closed with a pass, the `next:` line gives one sentence. Start a new `eaos-checker`
  in the foreground with exactly that sentence. It fetches its own brief (`$E goal accept <goal>`),
  grades every `A-n` and `D-n` by execution, and closes the goal.
- `$E goal status <goal>` prints requirement -> items -> verdicts, the acceptance lines and the decisions.
- `$E finish <goal>` refuses while any item is open or failed, any requirement lacks an item, the
  contract changed after the lock, or any acceptance or decision line is ungraded.

# Design: the factory line (a goal that runs itself, a screen check, ship, a queue, and what the records say)

Written 2026-12-06 from four designs and a critique of each. **Not built.** Plan:
`lab/plans/2026-12-06-factory-line.md`. Anchors were read on `2d3c388` (branch
`feat/delegation-and-role-models`). Nothing here was run.

The owner's ask: any software ask in (bug, feature, product-size goal), verified and shipped out, with
little human attention. Efficiency up, cost down. The harness half exists. This closes eight gaps.

## What is measured, and what follows from it

- Every lead response replays 20k (lean start) to 135k tokens. Cost is the count of lead responses.
- A unit starts at about 8k. Runtime work costs no tokens.
- The checker is about half of EAOS's extra cost over a bare host.

So every mechanism below does its work in the runtime, prints one `next:` line where the lead must act,
and adds no lead response. Nothing is added to the front door (7,989 of 8,000 bytes used).

## Rules every part keeps

- python3 standard library only; runs on Python 3.9.
- An exit code is a rule. Prompt text is a wish.
- "Could not look" is never "nothing found". It is said, recorded, and never a pass.
- Hooks fail open on infrastructure errors. Only a named policy verdict blocks.
- General mechanisms only. Host-specific parts are marked in `routing.yaml` adapters.
- Push, merge, deploy, migration, money and delete stay with the person.
- Old `.eaos` state still reads. Every new key is read with `.get`.
- A closing instruction is never inside a capped list. `_capped` cuts from the end; the lines that say
  how to finish are printed after it.

## G1: the goal line runs itself

**Built**

- `eaos goal plan [<goal>] --file <plan.md>`: one call records the contract, the design decisions, the
  context draft and the items. It makes the goal task when no id is given. Items are staged; no item
  task exists before the lock. A plan that does not cover its requirements is refused and nothing is
  recorded. A second call with no id replaces the plan of the one goal that is planned and not locked.
- `eaos goal lock <goal>` makes the item tasks in file order and prints the first item with its start
  call. A lock that died midway is finished by calling it again; nothing is made twice.
- The lock is the person's. Where the chat's transcript is known and the call does not come from a
  terminal, `lock` refuses while no prompt was typed since the plan. With no transcript it allows.
- One helper says where a goal stands. `goal next`, `goal accept`, the lock, the close of an item and
  the Stop rule all print its lines. The start call is `eaos rules <item> --paths ...` everywhere.
- When an item closes, `episode close` (so also `finish`, and `--abandon`) prints `GOAL <id>: n/m items
  closed` and the next step, marked for the lead. When it cannot work that out it says so.
- `eaos goal accept [<goal>]` prints the acceptance brief. After the last item the lead gets one line:
  start a checker with "Run eaos goal accept <goal> and do what it prints". The checker pulls its own
  brief; the lead never copies it.
- An acceptance or decision line that failed, or was graded before the last item closed or the last
  amendment, goes back on the list to grade. Nothing failed is ever said to stand.
- `eaos goal wait <goal> --reason "..."` marks the goal as waiting on a person.
- Stop rule: `eaos goal hold <task> --session <sid> [--transcript <path>]`, asked by the Stop hook.
  Exit 1 with `GOAL NOT DONE` only when a locked, intact goal has a ready item or ungraded acceptance.
  Everything else is exit 0 and silence.
- The hook binds a chat on `goal plan` (the goal) and on `rules <item> --paths` (the item). A chat bound
  to an item moves to its goal when the item closes.
- Goal-size signal: the start call prints `GOAL-SIZE` when a new task plans more than 15 paths, and
  `init` names open goals with their `goal next` call.

**The Stop rule lets the chat stop (exit 0) when**

- the goal is not locked, its contract changed, it is blocked, closed, or marked waiting;
- the next item is blocked, is of kind `ship`, or has a unit at work, asking, blocked or stale;
- the spawn budget of the goal or the item is spent;
- an acceptance or decision line failed;
- the lead's context at the last stop is over `goal_continue_below_tokens` (70,000);
- the session was started by `eaos run` (`EAOS_QUEUE_ID`);
- the person typed after the last step (the lock, an item's close, the last hold), or the transcript
  given could not be read;
- this session was already held for this step, or the step was held twice by anyone;
- anything could not be read.

**Not built**

- No approval token. "Show the person and wait" is a rule only where a transcript is known.
- No goal-size refusal and no criteria threshold. The paths threshold alone has runs either side of it
  (F1: 12 reference files, F3: 23).
- No auto-spawn of a checker, no parallel items, no plan diffing, no conversion of a task into a goal.

**Limits accepted**

- Hosts without hooks (Cursor, Codex) get the `next:` lines and no Stop rule.
- The context number is written at Stop only. Inside one long turn it is stale.
- Items are not under the lock hash, as today.
- `goal next` on a goal with no items now says `NO ITEMS` (exit 3), not `ALL ITEMS CLOSED` (exit 0).
- Not verified: that the host shows Stop-hook stderr to the model when `stop_hook_active` is already
  true. The bound (once a step and session, twice a step in all) holds either way.

## G5: what only the person knows

**Built**

- `eaos.context.md` in the project directory. At most 1,500 bytes are printed. It is a regular file or
  it is reported as unreadable; a link, a pipe or a directory is never opened.
- Printed by: the start call, `goal plan`, the unit brief, the checker brief, the acceptance brief. An
  item of a goal gets one reference line at its start call, not the text again.
- Drafted once from the plan's `## Context` section when no file exists. Never overwritten. The drafted
  text is printed by `goal plan`, so the person's yes at the lock covers it.
- The lock records the hash of what was shown (`.eaos/context.json`). Every print says one of: shown to
  the person at the lock of T-n; not shown to the person at a goal lock; changed since it was shown.
- It is outside the code snapshot and outside "what changed", like `eaos.rules.json`.
- The context never causes a brief refusal and never pushes a closing line out of a brief.

**Not built:** a verb, validation of the text, a commit of the file.

**Limit:** the installed build `ad8dca7` counts the file as a change until this build is installed.

## G6: design decisions

**Built**

- `D-n` lines in the contract, parsed like `R-n` and `A-n`. `goal.decisions` in state.
- An item names what it must honour: `honours D-1` in the plan, `--honours` on `goal item`. An unknown
  id is refused. `goal check` reports it.
- The unit brief and the item's checker brief print the requirement and decision lines in the
  contract's words. A departure fails CHK-1.
- Acceptance grades every `D-n` on the goal. `finish <goal>` refuses while one has no verdict.
- `goal status` shows a decision table when the goal has decisions.
- `checklists/design.md`: boundaries, data model, scale numbers, caching, failure modes, UX states.

**Not built:** a verdict for each decision on each item. The decision is graded once, on the goal.

## G2: verify by using the product

**Built**

- `eaos see <task> (--url <local> | --file <page>) [--serve "<cmd>"] [--widths 375,1280] [--step ...]`.
  It uses a Chrome, Chromium, Edge or Brave already on the machine, headless, over
  `--remote-debugging-pipe`. Module `eaos_see.py`, standard library only.
- Steps: `click <css>`, `type <css> := <text>`, `wait <text>`. They run at the first width. Later widths
  load and capture.
- It captures a PNG, the rendered text, the document's HTTP status, console errors, uncaught errors and
  dialogs, and writes one record among the task's checks (`category: "see"`) bound to the snapshot.
- Exit 0: looked and nothing failed. Exit 1: a step did not hold, HTTP 400 or more, an uncaught error,
  a dialog, a blank page with no step, the page left this machine, or the snapshot moved. Exit 3: could
  not look, recorded as unavailable. Exit 4: another look holds the lock; nothing recorded.
- A look is citable only when it passed against the current code **and** at least one `wait` step held.
  A look with no step says so and cannot be cited.
- `eaos verify --check <id>` and `finish --verdict "AC-1=verified@<id>: ..."` cite a check or a look.
  `scenario grade --check` uses the same helper. `verify --require` names a cited look that is void.
- The record says who served the page: this run, a process already running, or a local file. When it
  was not this run, the output and the citation say it may not be this code.
- One look at a time on the machine: `flock` on `$EAOS_USER_HOME/see.lock`. The kernel frees it on any
  death. Nothing is killed from a file.
- A watchdog child kills the server and the browser when `eaos see` dies by any signal, SIGKILL included.
- The whole verb is bounded at 80 seconds, under a host's 120-second command limit.
- The checker brief, the acceptance brief and `VERDICTS NEEDED` say in one line whether a browser is
  here, only when a UI-type file changed.
- A `manual_confirmation_required` verdict recorded while a browser was here and nothing looked is
  marked `no_look`. Nothing is refused. `eaos retro` counts it.

**Not built**

- Remote URLs, logins beyond typed steps, screenshot diffing, network mocking, Firefox, Safari.
- A rule that forces a look. A look counted as the task's executed check. Any front door text.
- Retention of old pictures. Remembering the last `--serve` that worked.

**Limits accepted**

- POSIX only. Elsewhere it reports that it could not look.
- Clicks and typing are DOM calls, not pointer or key events.
- Console errors are reported and do not fail a look.
- Sub-resources may load from the internet. Only the page's own address is held to this machine.
- A local app holding real keys still sends real mail. Test data only.
- **Not verified, needs one hand run before the verb is built:** that Chrome here accepts
  `--headless --remote-debugging-pipe`; what signal the host's Bash tool sends at its timeout; that the
  browser exits when its pipe closes; that an open `confirm()` blocks `Runtime.evaluate`. If the pipe
  fails, the transport is replaced inside `eaos_see.py`; the tests drive a fake and still hold.

## G3: ship

**Built**

- `finish` records what the task changed, with a content hash a file (`gate.changed`), on the passing
  path inside the gate. No second diff.
- `eaos ship <task|goal> [--branch NAME] [--stay]`:
  1. refuses unless the work closed `verified` or `conditional-manual`;
  2. writes the PR text to `.eaos/<id>/artifacts/pr-body.md` from the report's own lines;
  3. refuses when a recorded file changed since, or cannot be hashed;
  4. creates its own branch `eaos/<id>-<slug>` from where the tree stands, commits exactly the recorded
     paths (one commit a task; a goal gets one commit an item), and goes back to the starting branch (with `--stay` it stays on the new branch; a stopped ship
     still goes back; `eaos run` never passes it);
  5. prints the exact `git push` and `gh pr create` commands.
- It runs the push and the PR itself only when `eaos.ship.json` **on the remote's default branch, asked
  at that moment with `git ls-remote --symref origin HEAD`**, holds `{"allow": ["push", "pr"]}`.
- It pushes only a branch it made, holding only its own commits, that does not touch `eaos.ship.json`
  or `eaos.rules.json`. Otherwise it prints the commands.
- It never merges and never commits to or pushes the default branch. An existing branch that is not
  this task's is refused. When the default branch cannot be told, nothing is pushed.
- A pushed branch whose PR could not be opened is exit 0 with the command printed.
- Conditional work opens a draft PR. An item of a goal ships with its goal.
- `--with T-a,T-b`: plain tasks that changed a file in common ship as one unit on the first task's
  branch. Tasks linked by a shared file share one commit naming each task; the rest get one commit
  a task. Each file must hash as the last close (in `runs.jsonl` order) that touched it recorded. A
  file one task found already changed counts as the unit's only when another task of the unit found
  it unchanged at its start; changed before all of them, it is refused as the person's. The other
  tasks record `ship.with`, and `ship` of one of them alone or with `--with` is refused. The first
  task keeps the unit (`ship.together`), so a rerun after a stop ships the whole unit without
  `--with`. A shipped unit takes no new task: `--with` a task that was not part of it is refused.
- `finish` prints one line addressed to the person: `for the person: eaos ship T-n ...`.

**Not built:** merge, auto-merge, deploy, tag, force-push, rebase, another remote than `origin`, another
forge than GitHub through `gh`.

**Limits accepted**

- A file already modified when the task began and planned by it is committed whole (existing rule).
- When two items of a goal touch one file, the first commit carries the final content.
- A task worked with the gate off cannot be shipped by `ship`.
- A deliberate push to the default branch from a session defeats the grant. That is the human gate
  itself being broken, not drift; `ship` cannot see it.

## G4: little attention, lean start

**Built**

- `.eaos/queue/Q-nnn.json` and `eaos queue [list|add|answer|done|drop]`.
- `eaos run`: one fresh top-level Claude Code session an ask, and one a goal item, started lean:
  `--tools "Task,Bash,Read,Edit,Write" --strict-mcp-config --mcp-config '{"mcpServers":{}}'`.
- `EAOS_QUEUE_ID` in the session's environment stamps every task it makes. Outcomes are read from disk,
  never from the turn's text.
- A goal: the first session plans it and stops. The person locks it in a terminal. Each item gets a
  session with `/agentic-os next`; the last step gets `/agentic-os accept`.
- A queued session cannot lock a contract (`goal lock` exits 1 under `EAOS_QUEUE_ID`), and the Stop rule
  never holds it: the runner starts the next item fresh at 20k.
- An ask is done when every task it stamped closed with a pass. Then the runner runs `eaos ship`: once
  a task, or once for each group of its tasks whose recorded changes share a file (`ship --with`).
- The run stops at the first ask that waits or failed, prints the turn's last message, and names three
  ways on: `queue answer`, `queue done --reason`, `queue drop`. A failed ask blocks the queue.
- An answer resumes the last session. The session id is recorded before the host starts.
- One runner a project: `flock` on `.eaos/queue/.running`. The host session is in its own process group,
  killed after every turn, on a signal, and by the watchdog when the runner is killed.
- It refuses to start a fresh ask on a tree with uncommitted product changes, and stops when a shipped
  ask left any behind.
- No permission flag is passed unless the person types `--permission-mode`. A note says so when no
  settings file here seems to allow Bash, Edit and Write.
- It refuses to run inside a session (`EAOS_QUEUE_ID`) and without a terminal unless `--unattended`.

**Not built:** a daemon, schedules, priorities, parallel asks, worktrees, auto-reply, retry, cost caps,
a runner for Cursor, Codex or the desktop app.

**Limits accepted**

- Lean loses Glob, Grep, SendMessage and every MCP server. `--no-lean` is the way back.
- A closed lid stalls a session. The timeout uses a monotonic clock, so sleep is not a false timeout.
- `--unattended` and `EAOS_RUN_HOST_BIN` are seams a session could use. Named in `HOOKS.md`.
- **Not verified, read `claude --help` before the runner is built (no model spend):** the
  `--permission-mode` values, and the shape of `permission_denials` in a headless turn.

## G7: docs kept current

What exists: `together` rules, and the user search that already finds writing that names a file.
What was missing: the search result was thrown away at the start call, a change with no checker told
nobody, the checker read "uses" for a document, and nothing counted how often writing is left.

**Built**

- Start call: one line naming writing that names the planned paths **and has changed in at least two of
  the last 300 commits**. The rest is a count. It is kept in `gate.applies`, so the builder's brief has it.
  A file whose imports the search cannot express (`.sh`, `.go`) is looked for here by its whole name as
  a quoted path, so writing that names `main.ts` does not count as naming `main.go`.
- `finish` with no checker: records `gate.docs_left` and says once, as a fact for the report, which
  living writing names a changed file and was left.
- With a checker: the document is already a place; its reason now reads "names X; not changed, may be
  out of date". Nothing is recorded as left, because somebody judged it.
- `eaos retro` lists writing left by three or more tasks and prints a `note` lesson first, quoted for the
  shell whatever the path holds.
- This repository's own drift is fixed (`HOOKS.md` hook count, binder wording, fail-closed table).

**Not built:** an instruction to edit documents at finish (it cost lead edits and could force a
checker), a README convention, writing in the "beside" list, a prose-path search.

**Not changed:** writing files still count toward `checker_when.files`.

## G8: gets better with use

**Built**

- Records nobody kept: the kind of each refusal (`caught[].kinds`), the rules in scope at finish
  (`gate.rules_seen`), prompts and the ask id at close, an `abandoned` mark on the episode.
- `eaos retro [--all] [--json]`: a zero-token summary over `.eaos`. Closed verdicts, prompts a person
  typed (by ask, not by task), refusals by who and kind, checker share of tokens against how often it
  refused, per rule: in scope, refused, waived (all three over the tasks closed since the rule was
  learned that recorded the rules in scope, not the retro's window, and the line says so; closed tasks
  outside that are counted apart: by an older build, or without the gate); writing left; looks not taken; queue waits by kind;
  cost against the tasks before.
- The window is marked by position in `runs.jsonl`, not by time. A bad `closed` value goes on
  `could not read`. An amended close is not a new close.
- `eaos learn '<json>'`: the task-less way to answer the retro. It refuses anything but add, widen and
  keep while a gated task is open.
- One line at `init` and one after a close when ten tasks of this build closed since the last retro.

**Not built:** price, per-model lines, automatic rule changes, a hook call, a retro across repositories.

**Limits accepted**

- Tasks closed before this build read "not recorded" or "not counted". They never read as zero.
- "Never in scope" counts from this build on and is per repository.

## What each party sees

| Who | New |
|---|---|
| Lead | `GOAL-SIZE` when due; one plan call; `GOAL n/m` and one `next:` line after each item; one line to start acceptance; at most one Stop block a step; context (up to 375 tokens once a chat); one line on writing; one line on a browser when UI files changed |
| Unit | context; the requirement and decision lines of its item; the writing line |
| Checker | context; decisions; whether a browser is here; closing lines that are never cut; its own acceptance brief by one command |
| Person | the plan to approve; `eaos goal lock`; `eaos ship`; `eaos queue add`, `eaos run`; `eaos retro` |

## Acceptance (each line is checked by a run; value first)

Runs are one a cell and are compared lean against lean. A cheaper run that does worse work failed.

**Value**

- V-1 A goal-size ask (F3) under `eaos run`: every requirement is served by an item, every item closes
  with a pass, every `A-n` and `D-n` is graded by execution, and the goal closes.
- V-2 F1 and F2 still score 5/5 and 8/8 with a checker approval.
- V-3 A task with a UI criterion on a machine with Chrome closes `verified` citing a look, where
  `eaos11` and `eaos13-lean` closed conditional. On a machine with no browser the same task closes
  conditional and the record says unavailable.
- V-4 After `finish`, `eaos ship` leaves one branch holding only the task's files, the PR text, and
  nothing pushed when no grant is on the remote.
- V-5 A page changed without its README: the start call names the README, and `retro` counts it left.

**Lead responses**

- L-1 Planning a goal up to the lock request: 2 responses or fewer (it was 3 plus one an item).
- L-2 Between two items in one chat: no response that only reports and stops.
- L-3 A queued goal: each item's session starts under 25k tokens of context.
- L-4 `see`, `ship`, `queue`, `run`, `retro` add no lead response when the person or the runner runs them.

**Touches**

- T-1 A goal of N items in one chat: the prompts typed are the ask and the yes. No "continue".
- T-2 A queued task: zero prompts. A queued goal: one terminal command (`eaos goal lock`).
- T-3 A run that stops names one thing wanted and the command that answers it.

**Tokens**

- K-1 F1 and F2 under the lean runner are at or under `eaos13-lean` (1.21M and 1.06M).
- K-2 F3 as a queued goal costs less than the same goal continued in one chat.
- K-3 `eaos retro` after ten real tasks prints the checker's share and the cost against the ten before.

## Decisions left to Siva

1. Whether `./setup.sh` may run while synergina's T-042 is open. Nothing here is live before it runs.
2. Whether to put `eaos.ship.json` on any repository's default branch. Without it `ship` only prints.
3. Whether this repository gets its own `eaos.rules.json` with `note` rules for the new-module and
   new-checklist lists. Not in the plan.
4. Which permission mode headless sessions use. EAOS chooses none.

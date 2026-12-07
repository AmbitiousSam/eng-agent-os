# Hook accelerators (M-007, mechanisms.yaml)

**What they do:** four Claude Code hook entries — `PreToolUse` (matcher `Task|Agent`), the `PreToolUse` guard (Read, Grep, Glob, Bash, Edit, Write, MultiEdit, NotebookEdit),
`PostToolUse` (matcher `Bash`) and `Stop` — all invoke `eaos/runtime/eaos-hook.sh`, which
shells out to the real `eaos` CLI so `eaos spawn` and `eaos audit` happen without the
model choosing to run them, so the session is bound to its task the moment
`eaos task new` runs, and (v4, advisory) so the lead's context size is recorded from the
transcript at every stop: `eaos ctx` stores it, `eaos status --packet` shows OVER CEILING,
and nothing blocks — a hook cannot force a fresh context (v4 spec C-4, section 11). Evidence: three real runs measured bookkeeping bypass (spawns/appends
skipped mid-flow) even with prompt-level instructions to run them.

**Accelerator, not authority (spec §11).** The eaos runtime/adapter wrapper stays the
one authoritative mutation path. Hooks are a host-level shortcut that fires it
automatically when the host reliably delivers the event; `eaos audit` remains the final
reconciliation backstop whether or not a hook ran. A hook that claimed to be
fail-closed without proof would be a bigger risk than no hook — see the adapter tests
below.

## Which task a hook acts on (session-scoped)

Every hook payload carries the host's `session_id`. The hook resolves its task through
`eaos session resolve --session <id>`, which reads `.eaos/sessions/<session-id>` — never
the global `.eaos/CURRENT` alone. Two Claude sessions in one checkout therefore cannot
attribute each other's spawns or audit each other's tasks (review round 4, HIGH-4). The
rules live in the CLI in one place and are unit-tested:

1. The session's mapping names an **active** task → that task. (A mapping to a closed
   task is stale: dropped, then continue.)
2. No mapping → **fail open.** An unmapped session never adopts a task — not even "the
   only active one", which may belong to a session that simply has no binder installed;
   adopting it would attribute this session's spawns to it and block this session on
   that task's budget (review round 5, item 1). Binding is always explicit (below).
3. No `session_id` at all (a host without one) → `.eaos/CURRENT`, only if it names an
   active task, it is the only active task, **and** no session is tracked in this checkout
   (once any session has claimed a task, an id-less hook fails open).
4. Anything else → fail open. Ambiguity never becomes a guess.

How the mapping is created: the `PostToolUse` hook on `Bash` sees `eaos task new` in
**command position** (start of the command or after `;`, `&`, `|`, `(`, or a newline —
not inside a quoted string, an `echo` argument or a comment; the `eaos` word may be a
literal with an optional path/`python3` prefix **or a shell variable holding it**, since
`E=~/.claude/eaos/bin/eaos; $E task new` is what the orchestrator actually writes — the
2026-09-09 real run had every hook fire fail open because the binder demanded a literal),
requires the tool's
`exit_code` to be 0, takes the one stdout line that is a bare task id (`T-nnn`; exactly one must be there), and then runs
`eaos session bind --fresh`, which the CLI accepts only for a task created within the last
5 minutes that no other session already claims (review round 5, item 2 — command text and
stdout are untrusted, so a crafted `echo "eaos task new"; echo T-001` cannot hijack an
established task). A fresh context resuming a task runs no `task new`, so the binder also
fires on a command-position `eaos status --packet T-nnn` and runs `eaos session bind --resume`,
accepted only for an active task no other session claims and only when this session is not
already working another active task (run 8: a resumed session's checker spawn went uncounted).
When the session sits in one checkout and the task lives in another (a git worktree; every
command is `cd <worktree>; eaos ...`), the binder binds in the command's own `cd` target that
holds the task and records `~/.claude/eaos/session-ws/<session-id>`; PreToolUse and Stop then act
on that workspace while it still resolves a task for the session (run 12: the payload cwd named
the wrong `.eaos` and the checker spawn went uncounted).
Bindings are removed at `episode close`; an empty `.eaos/sessions/` after a run is normal.
`eaos task new --session <id>` and `$EAOS_SESSION_ID` bind directly for
wrappers that know their session; the session is part of `task new`'s idempotency
fingerprint (same key from another session is a conflict; a replay re-establishes the
mapping). `eaos episode close` re-points every session bound to the closing task at its
parent if that parent is still active, else removes the mapping. `.eaos/CURRENT` remains
the single-session legacy pointer (`eaos status` with no id still reads it).

## Fail-open vs. the two fail-closed cases

Every infrastructure problem — no `.eaos/` directory, no installed `eaos` binary,
unparseable hook JSON, no resolvable task, an `eaos` usage/exit-2 error, and **exit 4 =
lock contention** (another eaos process held a lock for the 2-second timeout; nothing was
mutated, and an audit that could not take its snapshot is not evidence of drift) — exits
`0` silently. The accelerator must never become a wall on its own bugs (review round 4,
HIGH-2: before this, a busy lock returned exit 1 and the hook treated it as a policy
verdict). Exactly three cases are intentionally fail-closed, each driven by a real `eaos`
**policy** verdict:

| Event | Trigger | Result |
|---|---|---|
| `PreToolUse` | `eaos spawn` exits 1 **and** names the reason (`BUDGET EXCEEDED` or task `BLOCKED`) | exit 2 — **blocks the tool call**; the ceiling is binding |
| `Stop` | `eaos audit` **completed** and exits 1 (bookkeeping drift found) | exit 2 — tells the **model** to reconcile and continues the turn (never a human wall) |
| `Stop` | `eaos goal hold` exits 1 **and** prints `GOAL NOT DONE` (a locked goal has a step the lead can start now) | exit 2 — tells the **model** the next step; once a session and twice a step at most, also on a retry stop |

The `Stop` hook also honors `stop_hook_active`: if the current stop is already a retry
of a previous hook block, it exits 0 immediately rather than blocking again.
The goal rule is the exception: it is asked before that exit, because the runtime itself bounds
it. Any other answer from `goal hold` (exit 0, exit 2 from an older runtime, a crash) lets the chat stop.

`PostToolUse` can never block by contract; a failed bind only means the fallback rules
above apply later.

- **The model of a spawn.** When the spawn's prompt begins with a unit's brief (`EAOS UNIT BRIEF
  T-nnn/U-nnn`), the hook passes the unit and the per-spawn model to `eaos spawn`, which refuses
  a model other than the one `routing.yaml` names for that kind of unit. A spawn whose prompt
  carries no brief is not checked.

**Audit under concurrency.** `eaos audit` reads every input it compares (state, war
room, revision journal, runs.jsonl, the parent-tree snapshot) under project lock → task
lock — one coherent snapshot — and computes the checks after releasing both. A legitimate
concurrent mutation can therefore never land between two reads and masquerade as drift
(review round 4, HIGH-1: the reviewer measured 3/100 false stop-blocks; this repo's
harness measured 100/100 before the fix, 0/40 after, `TestAuditCoherentSnapshot`).

**What audit can and cannot see about history.** Every `save_state` appends
`(revision, sha256)` to the task's `revisions.jsonl` **and** to the project-level
`.eaos/heads.jsonl`, and fixes `journal_start_revision` in state on the first journaled
save. Audit therefore flags: a deleted or emptied journal, a journal whose first line is
not the recorded start (head truncation), a state revision below the journal or the
project head, and a coordinated rollback of `state.json` + `revisions.jsonl` inside the
task directory (the project head no longer agrees) — review round 5, item 3. A rollback
that also rewrites `heads.jsonl` is **not** detected: that needs an anchor outside the
checkout (git, a remote), and the claim here is "out-of-band edits and corruption are
detected", not tamper-proofing. A stolen stale lock (a prior eaos process died
mid-mutation) is recorded in `.eaos/lock-events.jsonl` and the war room, and stays an
audit discrepancy until a human reviews the state and acknowledges it with
`eaos append <id> --from human --to orchestrator --type STATUS --body "lock-steal-ack: <what you checked>"`
(round 5, item 6).

## Adapter tests

`tests/test_eaos_hooks.sh` feeds crafted hook JSON to `eaos-hook.sh` in a real tempdir
project and asserts, scenario by scenario: (a) a spawn is recorded; (b) idempotent under a
repeated `tool_use_id`; (c) an over-budget spawn blocks with `BUDGET EXCEEDED` in stderr;
(d) no task, (e) a non-Task/Agent tool, and a JSON parse failure all fail open silently;
(f) a `Stop` against hand-edited (drifted) state blocks with the audit detail in stderr;
(g) `stop_hook_active` short-circuits even with drift present; (h) the installer merges
idempotently and uninstalls only its own entries; (i) a hostile `subagent_type` carrying
`$(…)`, backticks and quote-breaks never executes (canary file absent) and is stored
literally; (j) a held lock makes both `pretool` and `stop` exit 0 with nothing recorded;
(k) two sessions in one checkout each land on their own task, an unmapped third session
records nothing, and each session's `Stop` audits only its own task; (l) `posttool` binds
the session from `eaos task new` stdout and ignores unrelated Bash calls; (m) the
installer keeps a `0600` settings file `0600`, creates `0600` backups, refuses a malformed
`hooks` shape untouched, and produces a command that executes from a path with spaces.
These are the "adapter-specific tests" spec §11 requires before any fail-closed claim.

## Install / uninstall

`setup.sh` installs the hook *script* to `~/.claude/eaos/bin/eaos-hook.sh` but never
wires it into `settings.json` — that's a real fail-closed gate on your own future tool
calls, so it's opt-in:

```
./runtime/install-eaos-hooks.sh              # merge our three hook entries in
./runtime/install-eaos-hooks.sh --uninstall  # remove only our entries
```

The installer backs up `settings.json` to `settings.json.bak-<ns>-<pid>` (exclusive
create, mode `0600`, so two runs in one second cannot overwrite one backup) before any
real change, **preserves the original file mode** of `settings.json` (a private `0600`
file stays `0600` — review round 4, HIGH-3), shell-quotes the hook path, is idempotent
(detects its own entries by exact command string — re-running after an upgrade adds only
the entries that are missing, e.g. the newer `PostToolUse` one), refuses with the file
untouched if an existing `hooks`/`PreToolUse`/`PostToolUse`/`Stop` value has an
unexpected shape, and never touches an unrelated hook already on the same event.
`eaos-doctor.sh` reports whether the script and the `settings.json` wiring are present —
as a note, never a failure, since EAOS runs fine without either.

## Honest limitation

A host that doesn't deliver `PreToolUse`/`PostToolUse`/`Stop` hook events at all — or a
tool invocation this hook's matcher doesn't cover — gets prompt-level instruction plus
`eaos audit` only, exactly like before M-007 existed. Hooks narrow the bypass window; they
do not close every path to it. And by rule 4 above, a session the hook cannot
unambiguously place gets no acceleration rather than a wrong attribution.

## Guard (PreToolUse on Read, Grep, Glob, Bash, Edit, Write, MultiEdit, NotebookEdit)

Two boundaries that were advisory until a hook could hold them. Both fail open on anything unexpected.

**Scenario store.** Nobody needs direct file access to it: the lead writes scenarios and the checker
reads them through `eaos scenario ...`, whose command text never names the path. A tool call aimed
inside the store, or a Bash command that names it, is refused (exit 2, reason shown to the model).
Limit: a shell command that hides the path behind a variable or a glob is not caught.

**The pen.** An Edit or Write is refused when the workspace lease (`.eaos/writer.json`) is held by a
different, still-active task than the one this session is bound to. No lease, no binding, a closed
holder, a path under `.eaos/`, or a file outside any EAOS workspace: allowed. Limit: `sed`, redirects
and generators are not gated.

- **The lead's own edits.** On a task started with `--brief`, with no unit holding the pen, the
  guard asks `eaos lead-edit`. The edit to a file past `lead_edits` distinct files in
  `routing.yaml` is refused with "start a unit"; more edits to a file already counted are free.
  An attempt that did not change the file is not counted; on a goal the count is on the open
  item whose gate is on. When `delegate: tier` says the lead builds (its model, read from the
  transcript by `eaos ask record`, is not dearer than `roles.build`), nothing is counted or
  refused and `unit start --kind build|edit` needs `--anyway "<why>"`. Not covered: `sed`, redirects, and an edit made while a unit
  that asked a question still holds the pen.

## Token ledger (measure only)

On every Stop, after the context size is recorded, the hook runs
`eaos ledger record <task> --session <id> --transcript <path>`. The runtime sums the lead's
transcript and every unit transcript below `<session-id>/` and appends to `.eaos/ledger.jsonl`:
one line per agent whose numbers changed. Nothing blocks on it and no task state changes.

- When a task is closed, the runtime drops the session's binding and leaves a marker,
  `.eaos/sessions-closed/<session>`, naming the task. The next Stop with no bound task, or the
  PostToolUse that starts the session's next task, runs `eaos ledger record --to-last`. That
  attributes the chat's use so far to the marked task, once, and removes the marker.
- Attribution never comes from command text. With no marker, `--to-last` records nothing, so later
  chat that belongs to no task is not billed to a closed one.
- The marker is best effort and short-lived: failing to write it never fails a close, and one
  older than an hour is dropped unread.
- Inside a goal, use is recorded on the goal. An item that closes while its goal is still open
  leaves no marker, the session carries on under the goal, and `ledger show <item>` reports no
  measurements. The goal's number is the whole.
- The ledger is written before the `stop_hook_active` exit, so the reconcile turn after an audit
  block is recorded too.
- A transcript the host did not hand over is recorded as `measured: false`. It is never a zero.
- A chat that moves to a second task has its use split between the tasks.
- A chat is identified by its first response id, so a resumed chat is counted once. Use that could
  not be read or split is flagged, and `ledger show` then says the total is not exact.
- Nobody is expected to read the file. `eaos ledger show <task> [--json]` is for a lead that is
  asked what something cost, and for the lab.
- Cursor and Codex have no hooks, so they write no ledger.

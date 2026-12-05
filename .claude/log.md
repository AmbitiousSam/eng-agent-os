# Session log (append-only)

## 2026-07-13 — Harsh review → fixes → runtime CLI → single front door
- **Harsh critique** (8 review angles + 3 deep readers): core naive assumption identified —
  "same process, same artifacts" ≠ same quality; EAOS value comes from 4 Claude-Code
  mechanics (context isolation, multi-sampling, model tiers, tool scoping) that sequential
  role-play loses while keeping full ceremony cost. Everything enforced was honor-system;
  examples/runs/ empty; validator measured spelling, not function.
- **Fix run** (4 Sonnet workers + verification): doctor false-failure, /triage never
  installed, memory index never seeded, `.eaos/` path schism in 15 personas, un-rostered
  gate owners, 4 acceptance-criteria gates → 2, honest adapter matrix + solo-mode.md,
  golden routing fixture + eval_check + A/B protocol, plain-language final-report template.
  Found during verify: BSD cp trailing-slash bug had merged all 11 skills into ONE SKILL.md
  (live installs never had EAOS skills). Commit 2d1346b.
- **Second harsh review of the fixes** (8 angles): 10 confirmed defects in the fixes
  themselves (validator crashed w/o pyyaml — 58 false errors; skill .bak dirs = phantom
  skills; solo-mode never installed; criteria gap on trivial/small; dangling token-budget
  refs; doctor vacuous pass; stale /incident phases; README still taught role-play; fixture
  punished correct trivial routing; make test missed eval_check). All fixed. Commit 2d1346b
  superseded by the cumulative push.
- **eaos runtime CLI** (ROADMAP #1): scripts/eaos, 10 subcommands, binding exit codes,
  17 unit tests; caught+fixed worker's spawn increment-before-check bug (permanent budget
  lockout). Wired into command/setup/doctor/docs. Commit d06b2f4. Live transcript verified
  every ceiling trips mechanically.
- **Publishing:** pushed all; GitHub wiki created (9 pages, user initialized first page);
  README 219→70 lines (0adc114).
- **Single front door:** /agentic-os only; legacy commands removed on upgrade; triage-shaped
  route added; all docs + wiki swept. Commit 0bbc97f (BREAKING).
- **Open:** zero captured real runs (rung 2), routing dry-run + A/B eval (rung 3).

## 2026-09-01 → 09-05 — Evidence runs, v3 spec, runtime completion, review loop, hooks
- Paired evals: run 1 (audit) complementary at 1.2x; run 2 (Throne build) EAOS 7/7 vs 3/7 at
  14.4x — first public captured run (examples/runs/2026-09-01-T-001).
- v3 architecture spec written through a 3-round adversarial design exchange; frozen rev 2
  (grounding contract, consistency layer, honest enforcement chain, mechanism lifecycle).
- Runtime §11 built (locks, idempotency w/ content-bound keys, parent-tree budgets,
  fingerprints, audit w/ revision journal + tree reconciliation, honest conditional exits).
  Three external review rounds; every finding reproduced fixed before commit.
- M-009 coverage manifest, M-010 stakes lifecycle, models.mode inherit, M-007 hooks shipped.
- T-029 real run on new runtime: audit caught real drift; --stakes gap found + fixed (with
  one honest recommit after a silently-failed patch).
- Decision: run 3 BEFORE shape work, to attribute cost reduction cleanly.

## 2026-09-05 (later) — Review round 4: hooks concurrency/attribution, installer hardening
- Reviewer (read-only, all suites green) found 4 HIGH + 5 medium + a run-3 pre-registration
  contradiction. All reproduced before fixing: audit false-drift under legit concurrent spawns
  (100/100 in our harness), lock-busy exit 1 -> hook blocked, installer 0600->0644, global
  CURRENT misattributed a second session's spawn; empty journal accepted; 1s backup names
  collided; malformed hooks silently replaced; unquoted hook path (126/127).
- Fixes: exit 4 = infrastructure (lock); audit snapshot under project->task lock; session map
  .eaos/sessions/<sid> + `eaos session bind|unbind|resolve` + PostToolUse(Bash) binder hook,
  fail-open on ambiguity, retarget-to-parent on child close; journal_enabled genesis marker;
  installer preserves mode, 0600 O_EXCL ns+pid backups, SchemaError refusal, shlex.quote.
  Discovered on the way: macOS case-insensitive FS — `.eaos/current/` collided with CURRENT.
- Tests: 77->89 CLI, 35->67 hook assertions (injection, lock, two-session, posttool, perms).
- Run 3 pre-registration superseded (rev 2): prompt made honestly non-deploy-bound so
  stakes=toy is the correct classification M-010 measures.

## 2026-09-05 (later still) — Review round 5: session adoption, binder trust, history anchors
- Reviewer's 6 open items all reproduced: unmapped session adopted the sole active task and got
  blocked on its budget; `echo "eaos task new"; echo T-001` bound a session; journal head
  removal read "started at revision 2" = clean; coordinated state+journal rollback clean; same
  task-new key from another session replayed silently; stale-lock steal warned, audit clean.
- Fixes: resolve never binds implicitly (no-sid CURRENT fallback only while zero sessions
  tracked); posttool: command-position regex + exit_code 0 + last stdout line + `session bind
  --fresh` (<=300s old, unclaimed); journal_start_revision + .eaos/heads.jsonl project anchor
  + audit (n) project_head_anchor; session in task-new fingerprint, replay re-binds;
  .eaos/lock-events.jsonl + warroom LOCK STOLEN line + audit (m) lock_steals until ack.
- Run 3 pre-registration rev 3: bar is the protocol's < 2x, not "~3x"; outcomes enumerated.
- Honest scope line: a rollback that also rewrites heads.jsonl is not detectable in-checkout.

## 2026-09-09 — First real run on the round-5 runtime (glideparcs-pdc, private)
- 3 tasks (recover lost CDK deploy branch, CI/CD pipeline, local rehearsal); 19+35 ACs verified
  by independent verifier; 2 real loop-backs (env-pinning defect, IAM escalation); T-003 ran at
  internal stakes with ONE agent — proportional ceremony worked unprompted.
- App export failed (session 1 process died mid-T-002 at 15:55Z; session 2 is a resume that
  replays history). Rendered exports from disk: <project>/.eaos/exports/ (gitignored).
- EAOS findings -> fixes: binder regex blind to `$E task new` (every hook fire failed open;
  spawns were recorded cooperatively, 25/25 matched the transcript's Agent launches);
  episode close skipped 3/3 (audit (o)); orchestrator self-fix + self-regrade at 12/12
  (reserved verifier slot). Tests 99->103 CLI, 72->73 hook.
- Cost profile: main 227k out / 50.5M cache-read; subagents 35k out / 48.9M cache-read.

## 2026-09-11 — Seven fixes from the 09-09 run review ("the blunders")
- Headline: first real deploy of the reviewed role stack failed (em-dash in IAM description) after
  35 ACs, review, security, verifier APPROVE, launch GO, rehearsal — static checks never saw it.
- Blunders: deliverable word "workflows" assumed away (12 agents on wrong scope); five never-run
  criteria stored `verified` ("HUMAN-RUN pending", "SUPERSEDED") so --require exited 0; high RISK
  filed as follow-up until the human asked for a rehearsal; checker roles folded into the
  orchestrator to stay at 12/12; GROUND grepped for an expected role name instead of listing;
  Co-Authored-By added against instruction -> filter-branch + force push; `inherit` a lie
  (persona model: frontmatter overrode the session model).
- Fixes: DEFERRAL_EVIDENCE_RE in verify; open_risks -> R-<msg> verdicts; cap 15 with two
  reserves; audit (p) checker_role_folded; setup.sh strips model: under inherit + doctor;
  intake/verifier/playbook/command/routing/loop text for rehearsal, always-ask words,
  attribution ACs, no-fold; protocol body cap 400. Tests 103->111 CLI, 73 hook.
- Token observation (09-09 run, deduped): main 227k out / 50.5M cache-read; 25 subagents 35k
  out / 48.9M cache-read. Orchestrator prose = 87% of output.

## 2026-09-17/18 — Software-factory study, v4 spec (two review rounds), E0 pre-registration, v4 build
- Study (docs/research/2026-09-17-software-factories-study.md): minimalist factories are ~5-30
  files, zero role prose (attractor = 3 specs, 0 code); persona studies + Cognition + Anthropic:
  boundaries matter, costumes don't. Harness papers: harness swaps move scores 10-20pp and cost
  up to 40x at fixed model. Our 09-09 lead ran at ~318k median context, 0 compactions, 627k max.
- v4 spec (DRAFT rev 2): EAOS constrains actions and evidence, not reasoning. Board, checker,
  runtime; disposition of every v3 component; capability-qualified adapters; freeze rule.
  Reviewer rounds fixed: episode-close verdict, model pin (68/68 command turns on opus), risk
  registration (+ severity contract, fingerprint, invalid flag), ordering by sequence, E1
  two-stage classification (scripts/experiment_outcome.py), measurement artifact.
- E0 pre-registered: 2x2 x2 repeats on pinned flask tutorial; hidden checks frozen by sha256
  outside every workspace. v3 tagged e0-baseline.
- v4 built: runtime verbs + 148->? tests, front door 81 lines, 3 boundary agents, checklists,
  installer cleanup, doctor, validator, README, mechanisms M-011..M-014.
- 2026-09-18 (end): v4 review rounds 1-2 answered (6 + 4 findings, all reproduced with the
  reviewer's scripts). Scenarios (K-3) built: `eaos scenario add|list|grade`, outside the
  workspace, binding on completion. v3 backed up: branch `v3`, release v3.0.0. v4.0.0 released.
  Runtime surface frozen; next is real runs, not reviews.
- 2026-09-18 (runs): 7 real runs on v4.0.0 in synergina-app. 5/6 tasked runs closed honestly incl.
  one CONDITIONAL; scenarios graded 14/14; checker caught real bugs twice; 12 spawns total vs 12
  per task in v3. Failures: run 1 skipped the runtime (toy read as "no EAOS"); run 7 production
  merge with no checker + shared-branch rebase; phase check wasted turns; criterion id drift;
  hooks bound 1/6 sessions. Record: evals/results/2026-09-18-v4-first-runs.md.

## 2026-09-18 (late) — runs 8-9
Run 8 (resume T-035) proved cb1ed35 fixes hold: fixed ids, checker on merge shape, no history rewrite, closed verified. Found: resumed session never binds -> checker spawn uncounted; legacy dirs print noise. Fixed: `session bind --resume` via binder on `status --packet T-nnn`; silent scans. 'Hooks bound 1/6' was a measurement artifact (close removes bindings). Gates 166/82/22/127.

## 2026-09-18 (night) — run 10
Toy run created a task (fix 4 holds) but a guessed flag + chained finish closed it unverified with zero criteria. Fixed: verify syntax in front door, --status alias, zero-criteria close refused without --abandon --reason. Gates 168/82/22/127.

## 2026-09-18 (night) — runs 11-12
Run 11 premise-false, abandoned correctly. Run 12 = first full production feature on v4 (T17-10, +1000 lines, checker mutation-tested, verified, 9 min). Fixed: hook follows cd into worktrees (session-ws pointer), shared scenario evidence refused, spec ids win. Gates 169/86/22/127.

## 2026-09-18 (night) — v4.1.0 + E0 harness
Released v4.1.0 (run-driven fixes). Built E0 grader outside repo: discovery-based black-box, 39/39 on reference, 4/9 on base, six sabotage controls each lose only the targeted check. User corrected drift: goal is completing EAOS, not synergina backlog.

## 2026-09-18 (late night) — v4.2.0 restructure
User: repo looks a mess; no separate CLI wanted. Clarified the script is the agent's tool and the host-agnostic part; user agreed to cleanup + AGENTS.md. Done: 122->72 files, runtime/ tests/ lab/ layout, AGENTS.md pointer entry, before-state + scope-check lines from michaelshimeles/skills. Did NOT cut v3 verbs (measured coupling: 63 tests). Gates 169/86/22/127.

## 2026-09-18 (late night) — product finish
User: not yet a product; wants one-step install, AI-followable instructions, global use without copying AGENTS.md. Built install.sh (curl|bash -> ~/.eaos-src, setup, hooks if claude present, doctor); setup.sh generates ~/.agents/skills/agentic-os/SKILL.md from the one front door (Cursor+Codex load that dir; verified in Cursor docs + Codex docs); --uninstall; README rewritten. Verified real curl one-liner in isolated homes -> Healthy. Open: no LICENSE file (user decision); Cursor/Codex path never exercised on a real task.

## 2026-09-19 — three folders
User: still too many files/folders. Collapsed product into eaos/ (front door, agents, checklists, runtime, adapters, templates); tests/run.sh replaces Makefile; .github CI deleted (user: outdated); local junk removed (vendor/ 6.9MB, prompts/, caches). Top level: README, install.sh, setup.sh, eaos/, tests/, lab/. Mistake caught: a blanket path rewrite touched installed-relative paths (legacy manifest, checklist cross-refs); reverted, patched variable-anchored repo paths only.

## 2026-09-19 — v4.3.0: one product, two levels
User tested a split (EAOS vs separate factory); I agreed too fast, then corrected: factory level owns no verification logic -> one product. Built goal level in the runtime (kind=goal, locked intent R-n/A-n, items linked by goal field not parent, plan check, next, status, acceptance as criteria on the goal, completion via require_status), finish verb, unit --criterion drift checks, guard hook (scenario store + pen), goal checklist, intent template. Entry stays /agentic-os. Gates 182/96/31/133. Open: LICENSE (user), first real multi-chat goal, first Cursor task, E0.

## 2026-09-19 — v4.4.0: autonomy
User: pasting into a new chat loses autonomy. Agreed. Built: eaos checker run (headless separate process, verdict computed by runtime, counted as spawn), eaos drain (one process per goal item, hard budgets, stops at first non-pass), goal rule relaxed to one item per CONTEXT (builder subagent in Claude Code). Fake-host tests (8). First REAL claude -p run found a variadic --allowedTools bug (fixed: prompt first); then stopped at auth: neither claude nor cursor-agent CLI is signed in for terminal use on this machine — user must /login. Gates 190/96/31/133.

## 2026-09-19 — v4.5.0: hosts own their subagents
User showed Cursor spawning parallel subagents; docs confirm isolated context + loads ~/.claude/agents/. My 'no subagents on Cursor' premise was unverified and wrong. Deleted checker run, drain, host detection, paste packet, solo-mode.md, AGENTS.md fallback (~200 lines + 8 tests). One instruction for all hosts: spawn eaos-checker. Lesson: verify host capability from docs before building around its absence.

## 2026-09-19 — run 13 + v4.5.1
Bare-prompt run in Claude Code: lead chose toy (correct; my 'internal' prediction was wrong), work verified independently, honest final message. Fixes: executed check required whenever code changed since task start (start_snapshot), dirty-tree notice before first edit, no report file at toy. Gates 185/96/31/133.

## 2026-09-19 — run 14 + v4.5.3
Bare prompt, 16 set-state-in-effect errors, 12 files: lead chose internal, checker spawned, work sound (verified independently, vitest 302/302). Weakness: checker graded scenario verified by reading diffs; scenario written after build; nobody ran tests. Fixes: scenario verified needs --check <id> (executed, current snapshot), LATE flag on scenarios added after code changed, run every check kind. Gates 188/96/31/134.

## 2026-09-19 — run 15
Real dashboard feature in synergina: one internal task (not a goal), scenarios before first edit, checker failed AC-3 against the lead's own spec and graded mobile manual; finish refused; lead left task ACTIVE for the human. Best run so far; no EAOS change needed. My size predictions (stakes, goal) wrong three runs in a row: the model sizes work better than I do.

## 2026-09-19 — run 16 + v4.5.4
Goal-level test sized as one task again (4 min, lint 64->0, CI blocking; verified independently). Goal level has never fired: model only needs it beyond one context. Checker approved metric gaming: loose() helper laundering ~40 any. Fix: metric-criteria rule in checker def, verdict and intake checklists (text only).

## 2026-09-19 — run 17: first real goal + v4.5.5
Goal level fired and worked through 4 of 5 items (parallel readers at intake, intent locked by human, builder+checker per item, one conditional). Blocked by my bug: spawns pooled on the goal (session bound to goal). Fix: charge to item in progress, goal cap scales with items. Replayed on real state: passes.

## 2026-09-19 — dynamic spawn budget (Siva's steer)
Fixed cap replaced: budget = base + 2/live unit + 3/goal item + 2 at production, hard ceiling 60; configured number is the base. Replayed on real T-042: T-047 1/14, goal 12/27.

## 2026-09-19 — v4.5.6
v4.5.5's goal-side note was a SPAWN line; audit counted it; careful lead stopped and blocked T-047. Fixed note wording, audit tolerance for old line, budget explanation on refusal, unblock without phase name. Lesson: replay the AUDIT, not only the verb, against real state before release.

## 2026-09-20 — v4.5.7
Two fresh chats both stalled on T-047: read raw config 12 + stale block note; user should not have to paste explanations. goal next + packet now print the LIVE budget, flag a block and how to clear it; front door: read budget from eaos status, never config.json.

## 2026-09-20 — first real goal CLOSED (conditional-manual)
Acceptance checker found 2 integration bugs all item checkers passed (PREP never in digest; archived apps still counted). Lead added fix item T-048, finished. 11/13 acceptance verified, 2 manual. Independently: lint 0, tsc 0, vitest 463. Strongest evidence yet for the goal level.

## 2026-09-20 — v4.5.8: the lesson became a gate
Siva: will this happen again? Turned the memory rule into tests: TestWhatTheLeadSeesAgrees (spawn output == status == packet == goal next, audit clean, through a whole goal; blocked item shown with way out). It immediately found a 4th defect: audit flagged every properly unblocked task. Fixed.

## 2026-09-20 — SESSION RECAP (2026-09-18 to 09-20): v4.0 -> v4.5.8, 17 real runs
**Shipped:** repo collapsed to `eaos/` + `tests/` + `lab/` (122 -> ~75 files); one-step `install.sh`; global skill for
Cursor/Codex generated from the one front door; `--uninstall` for every version; MIT; README with Mermaid flows.
Runtime: goal level (locked intent R-n/A-n, items serve requirements, acceptance of the whole), `finish`, unit
`--criterion` drift checks, guard hook (scenario store + pen), executed check required when code changed
(`start_snapshot`), scenario `verified` needs `--check <id>`, LATE scenarios, metric-gaming rule for the checker,
dynamic spawn budget, goal-time spawns charged to the item, live budget in `goal next`/packet, unblock without a phase.
**Built and deleted:** headless `checker run` + `drain` + paste packet (v4.4.0) — premise "Cursor has no subagents" was
never checked and was wrong; removed in v4.5.0.
**Decisions:** one product with two levels (a separate "factory" project rejected after Siva tested me on it); hosts own
their subagents; local gates are the bar, CI deleted; distribution is last, EAOS is a personal tool.
**My mistakes, recorded as memory rules:** steering synergina's backlog; chasing CI; building around an unverified host
limitation; shipping a runtime change after replaying only the changed verb (three stalls in the first real goal);
releasing before reading the doctor's output (front door 5 tokens over budget; now gate-enforced); claiming the goal
"unstuck itself" when Siva had to nudge it.
**Evidence highlights:** run 15 checker failed a criterion against the lead's own spec and the lead routed the re-grade
through a second checker; run 17 goal acceptance caught two integration defects every item check had passed.
**Next:** fresh-session brainstorm on EAOS's core foundations (see now.md).

## 2026-11-23 to 11-25 — SESSION RECAP: token economy baseline, then the gate and learned rules
**Measured first.** Phase 0 of the token spec (ledger, floor harness `lab/floor/`) on `feat/token-economy-phase0`.
First controlled comparison (`lab/evals/results/2026-11-floor-baseline.md`): v4.5.8 scored the same as a bare
host on F1 and F2 and cost 2.16x and 1.30x the tokens. Siva: "all I see is EAOS taking more tokens".
**Designed with Siva.** Ideas ranked in `lab/research/2026-11-24-harness-and-factory-ideas.md`; spec
`lab/specs/2026-11-24-gate-and-learned-rules-design.md`. His goals: his attention, token mileage, a strict
independent check, the "pipe" problem (one place fixed where a human knows three), learning from corrections,
and never having to run `eaos status` himself.
**Built** on `feat/gate-and-learned-rules`: `eaos_rules.py`, `eaos_reach.py`, the gate inside `finish`, the start
call on `task new --brief`, `eaos rules`, front door rewrite. Subagent-driven, two independent reviews.
**Mistakes.** (1) My "verified" plan code failed open in 4 critical and 15 important ways; the first review
found them. (2) A review agent's experiments very likely exhausted system memory and Siva killed the session;
since then one process at a time under a memory guard. (3) Three defects only real runs showed: the gate
blocked on lint failures older than the task; a copied tree read as 1,035 modified files; documents took the
checker's list from code.
**Acceptance** (`lab/evals/results/2026-11-gate-acceptance.md`): 4 of 5. F2 1,216,476 against 1,556,426; a forbid
rule prevented the workaround; a correction became a rule. F1 tokens not met (1,425,613 and 1,912,794 against
1,406,289): the checker now runs there.
**Decided without Siva:** finish blocks only on failures new since the start call.
**Next:** his answer on keeping the build installed; then queue and PR flow, report shape, seeing the screen,
the meta loop, semantic search.

## 2026-11-29 to 2026-12-01: one prompt to done; then stop the loop

**Built and installed** (branch `feat/gate-and-learned-rules`, not pushed): the ask kept in the asker's words
(`eaos_ask.py`, read from the host's transcript at bind time); the checker started in the foreground and
closing the task itself (closing is 3 lead responses, was 5); the report opening with the ask and ending with
prompts, what was caught, cost; criteria written as what the person sees; a second-round brief (what failed,
what changed since, a `git diff` between two work-tree trees); files tied by convention (`loading.*` beside
`page.*`, `X.stories.*` beside `X`), general and with no synergina path in it.
**Runs** (`lab/evals/results/2026-11-cost-to-done.md`, `2026-11-one-prompt-runs.md`): bare with one correction
F1 1.12M, F2 1.50M. F2 on the final build: one prompt, 8/8, skeleton updated, 1.10M (bare 1.19M). F1 on the
final build: 5/5, 1.44M, the same three workaround places as bare. A Sonnet checker approved every defect; an
Opus checker judged (skeleton, empty section, overflow) at 3 to 4 times the checker's cost. Second round with
the new brief: 199k against 923k.
**Mistakes.** (1) The checker-closes change shipped with a trap: `finish` called by the checker asked again and
wiped its verdicts. It was installed for ten hours and found only by a full run; fixed. (2) I called F1's "4
deferrals" the worst of any run; it was 4 lines in the same 3 places as bare. (3) Estimates for Opus runs were
off by up to 2 times. (4) Every report ended with another proposed run; Siva: "we are just looping".
**What held up:** telling the lead specific things early changes the work; checking late on the same weak model
does not.
**Next:** real use. Read `.eaos/` after about ten real tasks. No floor runs unless one would change a decision.

## 2026-12-03 to 2026-12-04: delegation and role models, designed and planned

**Designed with Siva, no code, no runs.** Spec `lab/specs/2026-12-04-delegation-and-role-models-design.md`:
the runtime writes the builder's brief; a builder may ask once before its first edit and once more for a hard
conflict; a unit's final message is the deliverable; a `map` reader explores first and `eaos index` names an
index that already exists; a model per unit kind in `routing.yaml` (lead and checker inherit, build sonnet,
mechanical edits and lookups haiku); `lead_edits: 2`, then the guard says "start a unit".
**Planned.** `lab/plans/2026-12-04-delegation-and-role-models.md`, 13 tasks. Only `eaos_roles.py` with its six
tests and the front door's size (about 1,992 tokens) were run; every runtime, hook and installer change is
unrun. Reading the code changed eight points of the spec (the mode is `tiered`; the installer writes the model
line; `--decided` only on a gated task; READY also refused for a broken learned rule).
**Mistakes.** (1) I told Siva a small edit is cheaper done by the lead; they asked "why must lead edit?", and
the records said the opposite (a unit turn 22.7k, a lead turn 52k). The design became delegate by default.
(2) The handoff said checker = inherit reverses the never-pin rule; the records show inherit was already
Siva's answer, and the builder and reader pins are what reverse it. (3) The spec named a mode `roles` before
I had read that the validator and installer already know `tiered`.
**Also.** Siva's Claude plugin directory submission blocked on a missing `plugin.json`; it validated `main`
(v4.5.8). Decided: delegation first, merged, then real plugin packaging on its own branch; no stub manifest.
**Next:** a fresh session executes the plan from `.claude/handoff.md`, one subagent at a time, then asks
before installing.

## 2026-12-04 to 2026-12-05: delegation and role models, built

**Built** on `feat/delegation-and-role-models` (15 commits above `898b59e`, tip `b0c1eb8`, local, not
installed): plan Tasks 1 to 11, one `general-purpose` subagent at a time on Sonnet, the lead reading each diff;
two code reviews; four fix passes. The runtime writes the builder's brief, a builder can ask, a READY handoff
runs checks and learned rules and prints five lines, the guard counts the lead's edits, the spawn hook checks
the model, `eaos index`, models on the report's cost line. Gate by the lead's own run: ALL GATES PASSED.
**Replay** on copies of synergina's `.eaos`: old and new builds agree on all 48 task directories but for one
new audit line. The real data has no gated task, so the new path was only walked on a throwaway task.
**Decided with Siva:** a rule is waived through the lead's answer (`unit answer --waive`); `unit start`
refuses a brief over 1,000 tokens.
**Mistakes.** (1) The plan's own code, which I had written, could not hand off READY in a repository with no
`test` check; no test in the plan used such a repository; the first review found it. (2) My fix "the brief
header only at the start of a prompt" made a pasted `unit start` output (its `U-001` line first) skip the model
check; the second review found it. (3) I told Siva the brief limit refuses only when the lead's lines can bring
it under; the code did not do that until the second review said so. (4) An implementer's "no python3.9 on this
machine" was wrong; I checked and ran the suites on 3.9.6. (5) A gate run was killed at 900 s with the lid
closed; I stopped and waited for Siva.
**What held up:** plan code pasted verbatim with exact-once anchors; one agent at a time under the memory
guard (peak 228 MB); a review after each half found real defects both times, and I stopped at two.
**Next:** Siva's answer on installing. Then real use (Task 13's four observations), then plugin packaging.


## 2026-12-05: delegation installed, fixed twice, measured six times

**Done.** Installed the delegation build on Siva's word; F1 `eaos9` cost 4.03M. Read the transcripts, fixed
six things (`2b85536`), then one more (`3c2ec90`); F1 and F2 `eaos10`: 1.96M and 2.72M. Research on
harnesses, loops, graphs and factories (15 sources, `25108c8`). Built delegation by tier with a Sonnet
implementer and my own review (`ae02e3f`, gate green, installed). F1 and F2 `eaos11` and F2 with a Fable
lead: 2.47M, 2.93M, 4.00M ($6.03). All recorded in `lab/evals/results/2026-12-delegation-runs.md`.
**What the runs say.** Good work every time; the checker's three refusals were all real defects. No saving:
every delegation-build run cost more tokens than `eaos8`.
**Mistakes.** (1) I predicted the tier build would bring Sonnet runs back near 1.44M and 1.10M; they came in
at 2.47M and 2.93M. The premise I took from the research ("a same-model builder only adds cost") ignores that
a lead response replays 53k to 135k and a unit starts at 8k. (2) I compared single runs as if the lead's
response count were stable; it swings 11 to 25. (3) Estimates for `eaos9` were off by three times.
**What held up:** reading every transcript response by response before changing anything; one process at a
time under the memory guard; a fresh grader for F2.
**Next:** Siva's call on which waste to cut (lead reading before the start call, double proof on handed-over
work, refusals that cost a response) and whether `delegate` stays `tier`.

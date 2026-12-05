# Now — EAOS

_Last updated: 2026-12-05_

## Delegation and role models: built and installed (2026-12-05)
Plan `lab/plans/2026-12-04-delegation-and-role-models.md`, Tasks 1 to 11 and Task 12 Step 1 done on
branch `feat/delegation-and-role-models` (cut from `898b59e`): 15 commits, tip `b0c1eb8`, local only.
**Installed 2026-12-05** (see State).
- **First floor run, F1 `eaos9` (Siva: "F1 then F2"): better work, far dearer.** 5/5, 0 deferrals left (first
  EAOS run to do that with no `forbid` rule), the Sonnet checker rejected a real defect (menu reopens on Back)
  and approved the fix, one prompt. **4,030,363 tokens, $1.68, 22 lead responses** (`eaos8` 1.44M, bare
  0.65M). Lead 1.72M, map reader 0.68M, builder 0.67M, checker 0.97M over two rounds. The lead did not get
  lighter; the units are added to it. No Haiku unit ran. Record: `lab/evals/results/2026-12-delegation-runs.md`.
- Defects the run found, not fixed: repeated `--criterion` keeps only the last; a long `--decided` line is cut
  with "…" in the brief; `unit cancel` needs `--reason` and the front door does not say so.
- F2 not run: F1 cost three times my estimate, so Siva is asked again first. Task 13 (four things to watch in a
real session) is not done and needs real use.
- What a gated task now does: `unit start --decided/--unknown` prints a brief the runtime wrote (the ask,
  criteria, decided, unknown, learned rules, tied files, how to ask) and claims the pen; the pretool hook
  refuses a spawn that carries a brief on another model (`MODEL MISMATCH`); a builder stops with
  `unit handoff --question`, the lead answers with `unit answer --text [--from person] [--waive R-nnn="why"]`;
  a READY handoff runs the checks and learned rules itself and prints five lines (`U-nnn READY`, `Changed`,
  `Checks`, `Assumed`, `Not done`); the guard counts the lead's own edits and refuses the one past
  `lead_edits: 2`; `eaos index` names an index that already exists and the map reader's model; the report's
  cost line names the model that built and the model that checked.
- `routing.yaml`: `mode: tiered`, lead and check inherit, build sonnet, edit and read haiku, map sonnet.
  `setup.sh` writes each agent's `model:` line; the doctor checks it. `mode: inherit` is the way back.
- Added after review, with Siva's yes ("yes to both"): a rule is waived through the lead's answer;
  `unit start` refuses a brief over 1,000 tokens when the lead's own lines can bring it under.
- Two code reviews (after Part E, after Part G) and four fix passes (`20d9771`, `c4b98a6`, `3c189b9`,
  `b0c1eb8`). The first review found a critical defect in the plan's own code: a writing unit could not hand
  off READY in a repository with no `test` check. What differs from the draft is listed at the top of the spec.
- **Replay (Task 12 Step 1), on copies of synergina's `.eaos`:** installed build against this build, `audit`,
  `status --packet`, `status` for all 48 task directories and `goal next T-042`: identical except one new audit
  line, `[ok] units_waiting: none`, on the 32 tasks that have a `state.json`. **The real data holds 0 gated
  tasks**, so this shows no regression for old tasks and nothing about the new path; that was walked once on a
  throwaway task in the copy (brief with `model=haiku`, question, answer, READY).
- Synergina goal T-042: all items closed, acceptance not graded, not finished. `./setup.sh` must not run while
  it is open.
- Known limits, left in: a file edited and edited back is not counted by `lead_edits`; edits issued in
  parallel can be undercounted; an index at the repository top is not seen from a project in a subdirectory;
  `unit cancel` needs `--reason` and the front door does not say so (7,990 of 8,000 characters used); the
  installer under `mode: inherit` is not in the suite (passed by hand once); a waiver written just before a
  failed call stays in the rules file; `routing.yaml`'s "enforced" lines hold for Claude Code only. Accepted in
  the design: a spawn without the brief header is not model-checked; on a Sonnet session the checker is Sonnet
  judging Sonnet. **No Haiku unit has run on real work.**
- After it is merged: Claude plugin packaging, own branch and spec, host plugin documentation read first.
  "Auto-publish passing versions" is still ticked on the submission.

## State
- **Installed on this machine since 2026-12-05: the delegation build**, branch
  `feat/delegation-and-role-models`, content of `bad4e71`, on Siva's "install now", doctor Healthy (front door
  ~1994 tokens; builder `model: sonnet`, reader `model: haiku`). Installed while synergina's goal T-042 was
  still open (Siva's call). The first install failed the doctor: 8,011 bytes of front door; the validator
  counted characters. Fixed in `bad4e71`.
  Roll back: `git worktree add ../eaos-prev a5fb390 && ../eaos-prev/setup.sh`.
- `main` is still v4.5.8. Unpushed and unmerged: `feat/token-economy-phase0`, `feat/gate-and-learned-rules`,
  `feat/delegation-and-role-models` (on top of the second).
- Gate on `b0c1eb8`, run by the lead: `bash tests/run.sh` -> `ALL GATES PASSED` (validator 153, hooks 145,
  installer 47, units 68, roles 7, `test_eaos.py` 217, gate suite 167, rules 108, ledger 54). 422 s, peak
  228 MB, lid open. Units and roles also pass on Python 3.9.6.

## What was built (2026-11-24 and 25)
Gate and learned rules. Spec `lab/specs/2026-11-24-gate-and-learned-rules-design.md`, plan
`lab/plans/2026-11-24-gate-and-learned-rules.md`, record `lab/evals/results/2026-11-gate-acceptance.md`.
- A task is two runtime calls: `eaos task new --brief --paths ...` (start call) and `eaos finish`.
- `eaos.rules.json` per repository plus `~/.eaos/rules.json` per user: five rule forms (together, forbid,
  require, check, note), checks, critical paths, checker limits. Drafted on first use.
- `finish` runs the checks, applies the rules, works out what the change reaches (users of changed files,
  history, critical paths) and decides by rule whether the checker runs. "Could not look" never reads as
  "nothing found".
- Only failure lines that are NEW since the start call block (decided without Siva, reversible).
- `--learn` turns a correction into a rule; `--waive R-nnn="why"`.

## Acceptance: 4 of 5 lines met
| | bare | v4.5.8 | this build |
|---|---|---|---|
| F1 tokens | 652,277 | 1,406,289 | 1,425,613 (closed, checker ran); 1,912,794 with a forbid rule |
| F2 tokens | 1,194,798 | 1,556,426 | 1,216,476 (closed, checker ran) |
| Score | 5/5, 8/8 | 5/5, 8/8 | 5/5, 8/8 |
- Met: score; F2 tokens; a user-level forbid rule left 0 deferral workarounds; a correction became a `together` rule.
- NOT met: F1 tokens. The checker now runs on a 12-file change (limit 3 files) and costs about 470k.

## Decided 2026-12-01: real use first, no more floor runs for now
Siva: "we are just looping and looping i think", then "yeah lets do that first" to this plan:
- **Stop floor testing.** The build installed is `a5fb390` (one-prompt build with the closing fix, the second
  round and convention ties), gate ALL GATES PASSED, doctor Healthy. Siva uses it on real work.
- Real tasks are the further runs: every report ends with prompts typed, what was caught, tokens; corrections
  become rules through `--learn`. After about ten real tasks, read what `.eaos/` holds and report. No model
  spend for that.
- Dropped: the 60-run grid (5 tasks, 4 arms, 3 repeats), the Opus checker replay on F1, further checker
  changes.
- Parked, a product feature and not a test: an Opus lead that hands the edits to Sonnet builder units
  (builder first with two models). Build it only if Siva asks.
- Do not end a report by proposing another floor run (memory: stop-the-test-loop).

## Waiting on Siva
0. After F1 `eaos9` (4.03M, better work): run F2 as agreed, or fix the three defects first, or rethink the
   map reader and the lead's response count? Asked 2026-12-05. Also: push or merge the two branches; untick
   auto-publish on the plugin submission.
1. **Keep this build installed, or go back to v4.5.8?** Asked, not answered.
2. Is "only new failures block" the right call?
3. ANSWERED 2026-11-27: global default stays 3 files, 150 lines. Synergina got its own
   `eaos.rules.json` at the repo top (untracked there): limits 15 files, 250 lines; critical paths are
   named money, credits and access files (57 tracked files) instead of the folder-name guess. Not yet
   exercised by a live task.
4. Merge or push decisions for both feature branches.
5. Then discuss, as he asked: queue and PR flow, report shape, seeing the screen, the automatic meta loop,
   semantic search.

## Builder first (2026-11-27 and 28)
Siva's target: EAOS must beat the bare host on ordinary single tasks, in fewer turns and at lower cost.
Spec `lab/specs/2026-11-27-builder-first-design.md`: the lead hands the whole task to one builder unit.
- **Step 0 proof run failed its stop rule.** `lab/floor/run.sh F1 delegate` (bare host plus one builder
  unit, no EAOS): 580,950 tokens against bare's 652,277 (89%); the line was 520,000. Score 5/5, lead 2
  turns (104,760), unit 21 turns (476,190). A unit turn costs a third of a lead turn, but the unit took
  twice the turns the bare lead did. One run. The design is not built. Result is in the spec.
- **Second run, 2026-11-29, also failed the stop rule, on the score.** `F1 delegate2` (unit told to make
  few, large calls): 284,915 tokens (44% of bare), lead 2 turns, unit 10 turns, but 4/5: the unit switched
  the rule off in 4 of the 16 places (`eslint-disable`) instead of fixing them. The lead's report said so.
  The design stays unbuilt. Cost half works; quality fell. Result is in the spec.
- Not tried: the same cheap unit held by a gate (a `forbid` rule shown at the start, `finish` counting new
  `eslint-disable` lines); a cheaper model for the unit. Each needs a design, a run and Siva's yes.

## Value before cost (2026-11-29)
Siva: "going cheap, should not effect the value right. we need to be valuable." A cheaper run that does
worse work has failed. Value lines come before the token line in every design and acceptance table.
- `lab/floor/value.sh <task> <arm>` counts what the score hides. All ten runs on disk re-graded, no tokens
  spent. Record: `lab/evals/results/2026-11-value-regrade.md`.
- Installed build against bare: better on deferrals left in (1 vs 3, 0 with a `forbid` rule), new
  warning left by own edit (0 vs 1), tests run (yes vs never), independent check. Worse on F1 tokens (2.2 times). One run a cell.
- **F2: no arm updated the loading skeleton (`user/loading.tsx`), bare included.** Bare only ran `wc -l`
  on it; "files missed 0/3" was a false comfort. This is the first task found where bare fails outright.
- **Built 2026-11-29, committed and installed** (`feat(gate): the checker answers for files beside a
  change...`): (a) `finish` lists files beside a changed file as places for the checker (lightest, cap 8
  per directory, only when the checker runs anyway); (b) "You do not waive" in `eaos-checker.md` and
  `verdict.md`, and `verify` refuses `verified` with waiver-shaped evidence. Gate: ALL GATES PASSED.
- Proof so far is three checker-only replays (`lab/evals/results/2026-11-beside-checker-test.md`): list
  alone = looked, saw, approved; list + strict = REJECT with the defect named; strict on F1 = still missed
  the deferral workaround. The checker rules on what it is made to account for and does not go hunting.
- **Installed 2026-11-29 (`e05f5b5`) and run in full on F1 and F2: no better, and dearer.** Record:
  `lab/evals/results/2026-11-eaos5-runs.md`. F2 1,253,617, **7/8** (scenario 4 failed, two graders agree;
  not read which), skeleton on the checker's list, read, passed as "generic". F1 2,304,605, 5/5, two
  deferrals left in; the checker wrote "deferred via setTimeout", was refused the word, reworded and
  approved; it cost 824k (120k to 165k before).
- Lesson so far: a list gets a file read, not judged. General strictness changes effort, not conclusions.
  A refusal on wording is answered by rewording. What has worked is specific and early (a `forbid` rule
  shown at the start).
- **Reverted 2026-11-29 (Siva's yes): the strict paragraph and the waiver refusal are gone; "beside"
  stays.** Installed build is `bb962f7`, doctor Healthy.
- **F2 scenario 4, read with Siva's yes:** the section headed "Recent activity" showed only counts and no
  events. The lead's criterion was about arrangement, the checker verified three headings. The checker
  never sees the human's own words: `task new` keeps only the lead's title and criteria.
- **Tried 2026-11-29 evening, missed.** The ask put verbatim on top of the checker's prompt, with "write
  what the asker would expect first". One checker-only replay (`~/.eaos-floor/meta/F2-ask`, 164,666
  tokens): it wrote no list, verified AC-1 by the three headings again, passed the skeleton as
  "harmless", and rejected on a doubtful point (a session over a day away missing from next actions,
  though the same section lists all sessions). Nothing was built or installed for it.
- Four checker ideas now, same shape each time: it reads what it is pointed at and rules as before.
- **But all of that was Sonnet judging Sonnet** (`FLOOR_MODEL` defaults to sonnet; the checker agent sets
  no model and inherits the caller's). **Tried 2026-11-29 night: the morning's exact prompt on Opus**
  (`~/.eaos-floor/meta/F2-opus`, 282,696 tokens against 127,304; $0.63 against $0.16 for a Sonnet replay). REJECT with two sound reasons:
  the stale skeleton, and a mobile overflow it measured in headless Chrome (590 to 616 px at 320 px with
  a long title) that no one had seen. It still verified AC-1 by the headings; "Recent activity" with no
  events got through a third time. One run. Nothing changed in EAOS yet.
- ANSWERED 2026-11-30: the checker's model stays inherited. Which model real work runs on: not said.
- **One prompt to done, 2026-11-30: designed, approved, built, installed, run.** Spec
  `lab/specs/2026-11-30-one-prompt-to-done-design.md`; records `lab/evals/results/2026-11-cost-to-done.md`
  and `2026-11-one-prompt-runs.md`. Siva's frame: EAOS may cost more than bare if it finishes in one prompt
  where bare needs two or three guided ones; show that, and keep cutting cost.
  - Built: `eaos_ask.py` (the ask read from the host's transcript at bind time, kept in the task's state,
    with the prompts before a short ask); the checker's brief carries it; the lead starts the checker in
    the foreground and the checker runs `finish` itself on approval (closing: 3 lead responses, was 5);
    the report opens with `Asked` and what the person gets, and ends with prompts, what gate and checker
    caught (`caught` in state), and cost from the ledger; front door asks for criteria as what the person
    sees. `lab/floor/run.sh` lets any arm carry `agents/<arm>.json`.
  - Measured, no tokens: 90%+ of a run is context read again per lead response; every response on this
    machine starts at 45k of host context; the checker on Sonnet is 8 to 10% of a run.
  - Bare with one correction: F1 2 prompts, 1.12M, $0.74 (EAOS with the forbid rule: 1 prompt, 1.91M,
    $0.70). F2 2 prompts, 1.50M, $0.92.
  - Opus checker with the ask (replay): failed "Recent activity" in its own words. Passed.
  - Full F2 run `eaos6oc` (lead Sonnet, checker Opus): one prompt, 8/8, 13 lead responses, criteria per
    thing asked, checker closed the task. NOT good: skeleton stale again (this Opus checker called it
    "not relevant"), mobile not looked at, 2.44M tokens and $1.67. The checker was 57% of the run and
    its second round (923k) cost twice the first.
  - The checker's model stays inherited (Siva). Which model real work runs on: not said.
  - **Evening, same day: second round and files tied by convention, built as general mechanisms** (Siva:
    "this tool is for global not just me or synergina work"). `finish` tells a checker asked again what
    failed and what changed since (two git trees, a `git diff` command), and to judge only that.
    `eaos_reach.py` knows `loading.*` beside `page.*` and `X.stories.*` beside `X`: named at the start
    call, said at finish when unchanged, a place with its reason for the checker.
  - Test 1 (second round alone, Opus): 198,593 tokens against 923,113, and it failed the stale skeleton.
  - Test 2 (full F2, Sonnet, `eaos7`): the lead updated `loading.tsx` right after the start call. But the
    task did NOT close and cost 2.23M: a defect of the morning's build (the checker runs `finish`, and
    `finish` asked again and wiped its verdicts; the lead had continued the old checker). FIXED the same
    evening, gate ALL GATES PASSED, installed.
  - **Full run on the fixed build (`eaos8`, Sonnet): one prompt, 8/8, skeleton updated, closed by the
    checker, 11 lead responses, 1,099,026 tokens, $0.60.** First run of any arm with 8/8 and the skeleton
    updated in one prompt, and the first EAOS run below bare on tokens (bare 1.19M first try, 1.50M
    corrected). Weaker points: no tests written; the Sonnet checker verified mobile from the code; it
    refused nothing. One run.
  - **F1 on the fixed build (`eaos8`, Sonnet, no learned rules): 5/5, one prompt, 1,441,267 tokens, $0.62,
    17 lead responses. Nothing gained, and 4 deferrals left in** (bare 3, earlier EAOS 1, with the forbid
    rule 0); the Sonnet checker approved them. Today's work has nothing aimed at deferrals; only a `forbid`
    rule at the start has removed them.
  - Still open: switch off unused plugins for synergina (the 45k start).
- Not done: the floor spec's rerun of F2 for both arms (about 2.4M).
- Open: the F1 deferral workaround is still caught only by a `forbid` rule. Idea not tried: put added
  lines that defer or switch off a check on the checker's list, as files are.
- Still wanted from Siva: real corrections from synergina work, for floor tasks the bare host gets wrong.

## Lookup fix (2026-11-28 and 29), committed `7b64663` and `4550b99`, installed
- `project_root` in `eaos/runtime/eaos` and `eaos_home` in `eaos-hook.sh`. The project's directory is where
  EAOS is called if that holds `eaos.rules.json` or a `.eaos/` with something in it, else the nearest
  directory above that does, else the top of the git repository. Outside git nothing changes.
- An empty `.eaos/` marks nothing: synergina has an empty `platform/.eaos/` from September, and the first
  version of the fix took it for a project. Found by looking at the real directory before installing.
- Paths given from below are read from where the caller stands; `check --cmd` still runs where the caller
  stands. A subdirectory with its own `eaos.rules.json` is its own project.
- Replayed on a copy carrying synergina's real `.eaos`: called from `platform/`, the task landed at the top
  and the top rules file was used. Not yet exercised by a live task in synergina.
- Seen there, not touched: no `CURRENT`, but `CURRENT 2`, `CURRENT 3`, `writer 2..7.json` (sync conflict
  copies; the repository is under `Documents`).
- `lab/floor/run.sh`: arms `delegate` and `delegate2` (unit told to make few, large calls); both run.

## Open defects and limits (from the acceptance record)
- Files tied by convention are missed: `loading.tsx` beside a page (F2, both EAOS versions). Not found by
  imports or by history. A `together` rule fixes it only after a human says so once.
- The checker approved a deferral workaround; the rule shown at the start prevented it.
- No verb for a lesson that arrives after a task closed (`finish --learn` on a closed task saves, then exits 1).
- The draft writes the same check twice from the repository top (`lint` and `platform:lint`).
- A goal item after the first always gets the checker (late gate start reads as reach unknown).
- Accepted limits are listed in the spec.

## Rules for working here
- A run that hangs at 0% CPU: check the lid first (closed on battery = 20 s awake per 15 min).
- Do not eat the machine's memory: one agent or heavy process at a time, under
  `scratchpad/memguard.py <max_mb> <max_s> <cmd>` (the scratchpad is per session; rewrite the guard if gone).
- A subagent that runs the gate: the harness moves it to the background after about 3 minutes. Tell the agent
  to wait for the completion notice and to write no polling loop (`pgrep -f` matches its own command line).
- Headless floor runs cost 1.2M to 1.9M tokens each on Siva's Pro plan. Ask before another round.
- Never read `~/.eaos-holdouts/**` into a lead's context. Synergina is read-only.
- Do not run `./setup.sh` while a goal is open in a project.

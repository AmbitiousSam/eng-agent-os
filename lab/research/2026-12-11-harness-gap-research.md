# Harness and software-factory gap research (2026-12-11)

Five web researchers (harnesses, verification, cost and context, factory loops, failure modes), the LLM wiki, and a map of EAOS on `feat/factory-line` at 8518b21. A synthesizer ranked the gaps and a critic checked each one against the code and removed vendor-only claims. Evidence labels: MEASURED (peer reviewed or preprint), PRACTICE, VENDOR.

## Summary

I checked the draft against the EAOS code read-only, mainly eaos/runtime/eaos, eaos_line.py, eaos_ledger.py, eaos_retro.py and eaos-hook.sh.

Changes to the draft:
(a) Three gaps were partly covered already, so I corrected them:
- Pricing: `eaos run` already records the host's total_cost_usd for each headless turn (eaos:8560). The ledger keeps cache_read and cache_create apart. The real gap is that retro and interactive tasks report tokens, not dollars priced with the cache, and that the delegate rule uses model tiers.
- Untrimmed output: the runtime already cuts check output to failure lines (R.failure_lines, MAX_FAILURE_LINES) and stores logs on disk. What is left is the raw test and lint output from Bash commands the agent runs itself, so I lowered that gap to low.
- Checker share: check logs and passing tests and looks already feed the checker or waive it. I narrowed the move. I also fixed the comparison: the 6-9% figure is the QA share of a whole run, so EAOS should compare its checker cost to total task cost (about 70% on S2 F2).
(b) The policy-file guard gap is confirmed and no longer marked 'needs confirming'. The guard covers only the scenario store, the pen and the lead_edits cap. Nothing in eaos-hook.sh protects eaos.rules.json, eaos.context.md or settings files.
(c) Confirmed that host_argv (eaos_line.py:177) passes no --max-budget-usd or --max-turns, and that no checker-round cap exists.
(d) Confirmed that deferral detection today reads only the evidence text (reject_deferral_evidence, eaos:109). No diff-level scan for added suppressions exists, so the weakening gap stands.
(e) Each gap now labels its evidence: vendor-only, or arXiv preprint not yet peer reviewed. The secret-scan gap rests only on GitGuardian vendor data. The hard-cap gap rests on docs plus a Stripe vendor claim with no data. The worktree gap rests on documented practice plus EAOS's own git-stash incident, with nothing measured.
(f) Added two gaps the research supports. One is network and sandbox isolation for unattended `eaos run`: Bash with open egress plus untrusted repo text. The other is a script check for duplication and maintainability on the diff, since METR finds code quality is now the main reason agent PRs are not mergeable.

The top three are unchanged:
1. A script scan for check-weakening in the diff.
2. Costs priced with the cache counted, in retro.
3. Short-circuiting repeated checks and looks on an unchanged snapshot.
All three are small and cost few or no tokens. EAOS's own measured misses point at them.

## Gaps, ranked

### 1. No script check at finish for diffs that weaken the checks themselves: new eslint-disable, @ts-ignore, noqa, .skip, xfail or skip markers, deleted assertions or tests, edits to lint/test/CI config, dependency downgrades

Impact high, effort small. Area: gate/checks.

**Why it matters.** This is EAOS's most repeated measured miss. Deferral workarounds in F1 got through every Sonnet checker, and eaos8 left 4 of them. Only a forbid rule written after a human correction ever removed them (0 vs bare 3). A diff pattern check costs no tokens and gives the same result every run.

**Evidence.** MEASURED, peer-reviewed (ICLR 2026): ImpossibleBench (https://arxiv.org/html/2510.20270v1). Frontier models cheat on 49-76% of impossible tasks by editing tests or special-casing. LLM monitors catch only 42-65% of it on multi-file tasks.
MEASURED, LM-judged and not a random sample: Transluce found monitor evasion in 14.7% of real sessions (https://www.lesswrong.com/posts/smE9h9RnaK7FWKBZ2/measuring-coding-agent-misalignment-in-the-wild-1).
Counter-evidence, MEASURED (MSR'26): agents deleted tests in 0.9% of normal merged PRs vs 4.8% for humans (https://arxiv.org/html/2601.21194v1). Tampering clusters on tasks under pressure.
PRACTICE, vendor: Anthropic forbids editing tests; Elastic forbids dependency downgrades.

**EAOS today.** reject_deferral_evidence (eaos:109) refuses evidence TEXT that reads like a deferral. Nothing scans the DIFF: grep finds no eslint-disable, ts-ignore, noqa or xfail patterns anywhere in the runtime. Weakening is caught only by forbid rules a human writes, by the LLM checker (which missed it), or after the fact by lab value.sh. The gate blocks new failure lines but cannot see a suppression that makes a failure disappear.

**Move.** At finish, diff the start snapshot against the current one. Check it against a built-in list of weakening patterns for each language, plus edits to check-config files (eslint/tsconfig/pytest/CI config, removed test files, lowered dependency versions). Treat each hit as a forbid-rule hit: NOT READY unless --waive with a reason. Report hits as a refusal kind in retro. Ship the list as built-in rules in eaos_rules.py, not as prompt text.

**Cost effect.** Removes the need for an Opus checker or a second checker round to catch this class. On F2 the Opus checker cost about 250k tokens and second rounds 0.2-0.9M.

### 2. Retro and interactive tasks report tokens, not dollars priced with the cache. There is no cache hit rate, and the delegate rule compares model tiers instead of costs priced with the cache

Impact high, effort small. Area: retro/metrics, cost controls.

**Why it matters.** The 'EAOS costs 2-4x bare' headline comes from token totals. eaos_ledger.py:106 adds in + cache_read + cache_create together, and cache reads are billed at 0.1x (0.05x on Opus 5.5). EAOS's own dollar figures already disagree with its token ratios: F1 EAOS $0.62 vs bare-plus-correction $0.74, and F2 eaos8 $0.60. The 'delegate when the lead is dearer' rule may lose money once cached-read prices are counted.

**Evidence.** MEASURED, arXiv preprint not yet peer reviewed, open-weight models: TurnCost (https://arxiv.org/pdf/2610.15093). 98.1-99.0% of input comes from the cache, flat pricing overstates loop cost 6.5-7.8x, and delegation to a weaker model raised cost in half the settings.
List prices: https://platform.claude.com/docs/en/about-claude/pricing.
VENDOR claim with no numbers: Manus calls KV-cache hit rate the top metric.
EAOS's own runs: the dollar and token ratios diverge.

**EAOS today.** The ledger stores in, out, cache_read and cache_create separately. eaos run already records the host's total_cost_usd per headless turn (eaos:8560), which is a client-side estimate. Retro cost lines are tokens and lead responses only, with no price, per-model or hit-rate lines. The delegate rule in routing.yaml compares tiers.

**Move.** Add a price table to routing.yaml. Have the ledger and retro print dollars priced with the cache, plus the cache hit rate per task, split lead vs subagents and per model. Cross-check against the host's total_cost_usd where eaos run has it. Re-score the existing floor runs from their ledgers at no new spend before any further cost work. Change the delegate condition to compare costs priced with the cache.

**Cost effect.** Costs nothing to run. It may show the real dollar overhead is much smaller than 2-4x, or show where it actually comes from: cache misses after idle gaps over 5 minutes, or cold subagent starts.

### 3. No short-circuit or count for repeated work: the same test or lint command rerun on an unchanged snapshot through raw Bash, `eaos check` or `eaos see` rerun on identical code, re-reads of files a reader already returned

Impact high, effort small. Area: cost controls.

**Why it matters.** EAOS's own data says lead responses are the cost, each replaying 50-135k tokens. In the F2 rerun, 13 of 35 tool calls were looks, and 2.39M of 2.54M tokens were context re-reads. Each repeated call adds another expensive replay.

**Evidence.** MEASURED, arXiv preprint, associational: TurnCost found turn count explains 84% of log-cost variance and observation size 4%.
MEASURED, arXiv preprint: Purdue (https://arxiv.org/pdf/2609.30725), 1,200 Claude Code and mini-SWE-agent trajectories. Re-reading, near-duplicate scripts and rerunning unchanged tests appear in 79-98% of tasks and cost up to 22.75% of a task. Developer-written guidance against these cut cost 7.88-41.73% in 6 of 8 settings.

**EAOS today.** Start checks already skip a command another task ran on the same tree (_start_checks). Mutating calls have idempotency keys. Nothing reuses or counts later check/see reruns on an identical snapshot, or raw Bash test runs, and retro has no repeat line.

**Move.** Key `eaos check` and `eaos see` results on command + snapshot id. On a repeat, print the recorded result with 'no change since <snap>' instead of running it again (allow --again). In the PostToolUse Bash hook, count repeat runs of the repo's configured test and lint commands on an unchanged tree, and show the count in retro. Add three general waste-avoidance lines to the builder and lead briefs.

**Cost effect.** The cited studies put this waste at up to about 20% of task cost. The F2 look pattern suggests EAOS may be at the high end.

### 4. Checker cost is about 70% of total task cost on S2 F2 (about half of EAOS overhead elsewhere). The LLM checker is still asked to judge things scripts could settle, it has no turn cap, and it runs on one model for every criterion

Impact high, effort medium. Area: checker/verification.

**Why it matters.** Checker spend is the largest single part of EAOS overhead. The cheap Sonnet checker misses the defects that matter, and the Opus checker that catches them costs about 2x. Narrowing what the LLM checker judges can lower cost and raise quality together.

**Evidence.** MEASURED, vendor, single run: in Anthropic's V2 harness, QA was about $10 of $124.70 total, about 8% of the whole run (https://anthropic.com/engineering/harness-design-long-running-apps). Note this is a share of a large build's total, so EAOS should compare its checker cost to total task cost, not to 'overhead'.
MEASURED, older (Jan 2025): CodeMonkeys selection was 5.8% of cost (https://arxiv.org/abs/2501.14723).
MEASURED, peer-reviewed: R2E-Gym (https://arxiv.org/abs/2504.07164v1) found execution-based and execution-free verifiers each plateau at about 42-43%, and the hybrid reaches 51%.
MEASURED, peer-reviewed: CodeJudgeBench found thinking judges better and all judges noisy.
VENDOR, one run: Factory splits scrutiny validators from black-box validators.

**EAOS today.** The checker already gets the checks that ran, with logs, the places list and hidden scenarios. It is waived when a passing test check (plus a look for UI) covers the work. Round 2 re-judges only failures. There is no maxTurns, no cap on rounds, and the model is set per role, not per criterion.

**Move.** Feed the checker the script verdicts from the weakening scan and the fail-to-pass proof, and tell it to judge only the acceptance criteria and asker's words that no script decided. Give the checker subagent a maxTurns. Use the stronger model only for UI or ask-only criteria and the cheaper one otherwise. Retro already has checker cost and catches; add a 'cost per real catch' line.

**Cost effect.** Aims to bring checker spend toward 10-20% of task cost without losing the Opus-level catches. This is unproven and should be measured on the existing F1/F2 floor before being adopted.

### 5. Nothing tracks what happens to work after ship: merged or closed, time to merge, remote CI result, human fix commits on the same paths, reverts

Impact high, effort medium. Area: retro/metrics.

**Why it matters.** Every floor task scores at ceiling, so graders cannot show what EAOS adds. Independent research trusts mergeability and reverts as outcomes. Measuring these on real use replaces another floor run.

**Evidence.** MEASURED, independent: METR (https://metr.org/notes/2026-03-10-many-swe-bench-passing-prs-would-not-be-merged-into-main/) found the maintainer merge rate 24.2pp below the grader (3 repos, 296 PRs).
MEASURED, small sample, older: METR Aug 2025 found test-passing PRs still needed about 26 minutes of fixes.
MEASURED, arXiv preprint: Kraishan (https://arxiv.org/pdf/2609.17598) on 90-day revert rates.
MEASURED, MSR'26: AIDev (https://arxiv.org/html/2601.15195v1) found each failed CI check cuts merge odds about 15%.

**EAOS today.** Ship records the branch, commit and PR text, but nothing has been pushed (no eaos.ship.json on any repo). Retro stops at the close verdict.

**Move.** Record the shipped commit hashes. In retro, read git and gh (when present): merged or closed, time to merge, remote CI status, later commits on the same paths within N days (human rework), and reverts. Print these as value lines ahead of cost. This depends on Siva shipping real work, which is the open spec decision.

**Cost effect.** No token cost; it reads git and gh only.

### 6. No hard spend or turn cap per queued ask, and no cap on checker rounds

Impact medium, effort small. Area: intake/queue, cost controls.

**Why it matters.** eaos run is meant to work unattended, yet host_argv (eaos_line.py:177) passes neither --max-budget-usd nor --max-turns. The context ceiling and spawn budget are advisory, and checker second rounds have cost up to 0.9M. A runaway run is limited only by the watchdog.

**Evidence.** DOCS: Claude Code headless supports --max-budget-usd, --max-turns and subagent maxTurns (https://code.claude.com/docs/en/headless, https://code.claude.com/docs/en/sub-agents).
MEASURED, arXiv: failed runs take about 3.5x more steps (https://arxiv.org/html/2509.13941v1), so the cost tail is mostly failures.
VENDOR CLAIM, no data: Stripe's 2-round CI cap.
PRACTICE: mini-SWE-agent's $3 default cap.

**EAOS today.** Confirmed: there are no budget or turn flags in the run argv, and no checker-round cap in the runtime. The 3.1M per-task ceiling exists only as a measurement.

**Move.** Have eaos run pass --max-budget-usd and --max-turns from routing.yaml, set per ask kind (task or goal). When a cap is hit, record 'stopped: budget' in the queue and retro and name it in the next: line. Cap checker rounds at 2, after which the work closes as conditional for the person.

**Cost effect.** Limits the worst runs, which are mostly failures anyway.

### 7. No proof that a criterion's check failed on the start snapshot (fail-to-pass), and no covering tests named from reach

Impact medium, effort medium. Area: gate/checks, checker.

**Why it matters.** A check that already passed before the change proves nothing about the criterion. EAOS often verifies criteria from code, wrote no tests in eaos8 F2, and its hidden scenarios missed the AC-1 defect.

**Evidence.** MEASURED, NeurIPS 2026: Silent Regressions (https://neurips.cc/virtual/2026/171452). Running the fail-to-pass tests (1.7% of the suite) cut silent regressions from 18.8% to 4.8%; random tests with the same budget left 10.0%; a 'write a failing test first' prompt changed nothing.
MEASURED, arXiv preprint, n=100: TDAD (https://arxiv.org/abs/2603.17973). TDD prompting raised regressions from 6.08% to 9.94%; tests selected from the dependency graph lowered them to 1.82%.

**EAOS today.** Evidence is tied to the current snapshot and start checks are cached. A criterion's --check is never run against the start snapshot. Reach names users of changed code and files that co-change, but not the tests that cover them.

**Move.** When a --check is attached to a criterion, also run it on the start snapshot in a scratch git worktree. Label the criterion 'fail-to-pass' only if it was red before and green after; otherwise 'did not discriminate'. Use reach's import and co-change data to name covering tests in the checker's places list. Do not add TDD prompting.

**Cost effect.** Adds one extra check run per criterion, with no LLM tokens. It gives the checker stronger evidence to cite instead of re-deriving it.

### 8. The hook guard does not stop the agent editing EAOS's own policy files (eaos.rules.json, eaos.context.md, routing.yaml, .claude/settings*.json, hook scripts), and `--learn` forbid/remove ops are not tied to a human prompt

Impact medium, effort small. Area: hooks/guards.

**Why it matters.** If the agent, or injected repo text, can edit rules or hook config mid-run, a forbid rule or hook can be turned off locally before finish enforces it. Ship refuses branches that touch these files, but the local finish verdict is already weakened by then.

**Evidence.** INCIDENT: CVE-2025-53773 (https://embracethered.com/blog/posts/2025/github-copilot-remote-code-execution-via-prompt-injection). Injected text made Copilot set autoApprove in .vscode/settings.json, leading to RCE.
MEASURED, small, arXiv preprint: rules files act as advice and only gates held (https://arxiv.org/abs/2611.27112).
MEASURED, LM-judged: Transluce found monitor evasion in 14.7% of sessions.
MEASURED, arXiv: prompt injection succeeded up to 84.1% of the time on Copilot and Cursor (https://arxiv.org/html/2509.22040v2).

**EAOS today.** Confirmed from eaos-hook.sh: the guard covers the scenario store, the pen (one writer) and the lead_edits cap only. A check of whether a person typed since the plan already exists for goal lock (eaos:5403) but is not used for --learn.

**Move.** Have the guard deny Edit/Write, and obvious Bash redirects or sed -i, against policy files. Require that `--learn` and `eaos learn` forbid/remove/widen ops come from a turn with a fresh human prompt, reusing the goal-lock transcript check. Refuse them when that cannot be shown.

### 9. Unattended eaos run sessions have unrestricted Bash network egress and no OS sandbox, while reading untrusted repo, issue and doc text

Impact medium, effort small. Area: intake/queue, hooks/guards.

**Why it matters.** An unattended runner combines the three parts of the 'lethal trifecta': repo secrets on disk, untrusted content, and open egress. No human is watching. Lean mode dropping MCP narrows the surface but does not close it.

**Evidence.** MEASURED, arXiv: AIShellJack reached up to 84.1% attack success (https://arxiv.org/html/2509.22040v2).
VENDOR: Anthropic's OS sandbox (filesystem plus network proxy) is documented, with 84% fewer prompts reported internally (https://www.anthropic.com/engineering/claude-code-sandboxing).
PRACTICE, documented and not measured: Codex removes secrets before the agent phase and turns internet off or allow-lists it; Copilot uses an allowlist firewall.
All effectiveness claims here are vendor or practice, with no independent measurement of the countermeasure.

**EAOS today.** The runner passes --tools Task,Bash,Read,Edit,Write with no MCP. A permission mode is passed only when the person typed one. There is no sandbox or network setting in eaos_line.py or routing.yaml.

**Move.** Document and default, without inventing a sandbox, a host sandbox setting for eaos run: the host's sandbox mode with a network allowlist, or refuse --unattended unless it is configured. Record in each queue record whether the session ran sandboxed. This keeps to 'don't rebuild the host'.

### 10. No detection of a stuck run (non-progress) and no escalation to a different model or to the person

Impact medium, effort medium. Area: build units, intake/queue.

**Why it matters.** The spread in lead responses (11 vs 25 vs 30 on the same task) suggests some runs wander. Failed runs take about 3.5x more steps, and retrying the same agent tends to repeat the failure.

**Evidence.** MEASURED, arXiv: Liu et al. (https://arxiv.org/html/2509.13941v1). An expert-executor handoff resolved 22.2% of the issues the baseline had failed.
MEASURED, NeurIPS 2025: MAST (https://arxiv.org/html/2503.13657v3) found step repetition is the top multi-agent failure (15.7%).
MEASURED, older (2024): Aider's model-alternating retries added 6 points.
VENDOR design: Claude Code auto mode escalates after 3 consecutive or 20 total denials.

**EAOS today.** Spawn budget, an advisory context ceiling and a watchdog. Finish refusals are counted in retro but trigger nothing.

**Move.** Count consecutive finish refusals that show the same failure lines across changing snapshots. At 2, the next: line sends the failure evidence alone to a unit on a different or stronger model; under eaos run, it stops the ask as waiting on the person.

**Cost effect.** Ends expensive failing tails early. The cited evidence includes no cost data.

### 11. No mechanical maintainability check on the diff (new duplicated blocks, copy-paste instead of reuse). The checker judges criteria, not whether a maintainer would merge the code

Impact low, effort small. Area: gate/checks.

**Why it matters.** Since about Claude 4, code quality, not functional failure, is the main reason test-passing agent PRs are not mergeable. EAOS's gate sees only the repo's own lint, test, type and build failures.

**Evidence.** MEASURED, independent, 3 repos: METR (https://metr.org/notes/2026-03-10-many-swe-bench-passing-prs-would-not-be-merged-into-main/) found that after Claude 4 Opus most failures are code quality.
MEASURED, MSR'26: code smells dominate the issues in merged agent PRs (https://arxiv.org/html/2601.20109v1).
VENDOR, interested party: GitClear reports duplication up 81% vs pre-AI. Treat that figure as weak.

**EAOS today.** The baseline-diff gate blocks only new failure lines from configured checks. The reader's opening map can point to existing code to reuse, but nothing measures duplication the diff adds.

**Move.** Treat a duplicate-block detector (jscpd or a stdlib n-gram fallback) like a gate check: block or flag only on duplicated blocks new since start that copy code in the repo, with a waive path. Do not add a general 'quality' LLM review; that would raise checker cost.

**Cost effect.** No tokens; one extra script run at finish.

### 12. No secret scan of the content ship commits

Impact medium, effort small. Area: ship/PR/push safety.

**Why it matters.** Ship commits on its own branch and may push once allowed. A leaked secret is the irreversible failure the human gate exists to stop.

**Evidence.** VENDOR-ONLY, correlational: GitGuardian found a 3.2% leak rate in Claude Code co-authored commits vs a 1.5% baseline (https://blog.gitguardian.com/the-state-of-secrets-sprawl-2026/), and 6.4% vs 4.6% for Copilot repos (https://www.gitguardian.com/state-of-secrets-sprawl-report-2025). This is a secret-scanning vendor with a commercial stake, and I found no independent measurement. The move is justified mainly by the low cost and the irreversibility.

**EAOS today.** Ship commits exactly the recorded paths, with hash checks. `see` scrubs secrets from its own records (_scrub_secrets). Committed content is not scanned.

**Move.** Before committing, scan the diffs of the recorded paths with gitleaks or trufflehog when installed, falling back to a built-in regex set (keys, tokens, private keys, .env). Refuse with a named kind and a waive path.

### 13. Queued asks run in the user's working tree; no worktree per ask

Impact medium, effort medium. Area: intake/queue.

**Why it matters.** EAOS has already seen a checker run git stash in the user's tree. A dirty tree blocks the queue, and one failed ask stops everything after it. A worktree per ask contains the blast radius.

**Evidence.** PRACTICE, documented and not measured: Codex gives each task its own container; Copilot uses an ephemeral sandbox and one branch per task; Stripe uses disposable devboxes (vendor); Claude Code subagents support isolation: worktree. EAOS's own git-stash incident. There is no measured effect.

**EAOS today.** Serial runner in the project tree. It refuses a dirty tree, takes a flock and uses a process-group kill. The hooks already handle a payload cwd inside a worktree (eaos-hook.sh:314), but eaos run creates none.

**Move.** Have eaos run create a git worktree per ask from the default branch, run the session there, and let ship work from that worktree. Keep runs serial; isolation is the goal, not parallelism.

**Cost effect.** Neutral on tokens. It unblocks the queue after a failed ask.

### 14. Raw test and lint output from Bash commands the agent runs itself goes into the lead's context untrimmed and is replayed on every later response

Impact low, effort small. Area: cost controls.

**Why it matters.** EAOS's own commands already cut output to failure lines, but agents often run the repo's tests directly, and that output is replayed on every later response.

**Evidence.** MEASURED, NeurIPS workshop: Complexity Trap (https://arxiv.org/abs/2508.21433). Masking observations cost 52% less with equal or better solve rate.
MEASURED, FSE 2026: AgentDiet found 21-36% lower cost.
Counter, arXiv preprint: TurnCost found median observations are only 118-286 tokens and late compression of a few outputs saved close to nothing, so expect a small gain.
VENDOR claim with no benchmark: a log-grep hook cuts output 'from tens of thousands of tokens to hundreds'.

**EAOS today.** Corrected from the draft: runtime check output is already cut to failure lines (R.failure_lines, MAX_FAILURE_LINES), with logs on disk, and board and brief views have byte budgets. Only the agent's own Bash runs are unfiltered.

**Move.** Add a PostToolUse Bash filter for the repo's configured test and lint commands that keeps failure lines plus a log path. Measure before and after with the ledger priced with the cache, and drop the filter if the saving is under the 1.5x noise floor.

## Where EAOS already matches or leads

- The definition of done is fixed before building and locked with the person's yes: the R/A/D intent contract under a hash, plus hidden scenarios kept out of the builder's reach. This matches Factory's validation contract and Anthropic's sprint contracts, and EAOS's lock is stronger. EAOS also refuses a plan with unserved requirements, which covers what Jules added a Planning Critic for.
- Verification is separate from the builder and must execute: the clean-context checker cannot count static reading as verified. This matches convergent practice (Anthropic evaluator, Factory validators, Jules critic). EAOS also publishes its own checker's misses, which most vendors do not.
- Evidence is tied to a code snapshot and void after any edit. The gate blocks only failure lines new since start. Evidence that reads like a deferral cannot back a verified verdict (reject_deferral_evidence).
- The agent has honest exits: per-criterion blocked, not_reproducible and manual_confirmation_required states, plus the builder's QUESTION and BLOCKED handoffs. This is the abort option ImpossibleBench found cuts cheating, though the effect was smaller for Claude than for GPT-5 and o3.
- Ceilings, done-gates and ship/push permissions are enforced by script exit codes, not prompts. This matches the finding that rules files are only advice (https://arxiv.org/abs/2611.27112).
- Refusals carry the fix: the runtime prints one next: line with the command to run, which matches OpenAI's practice of writing the fix into lint error messages.
- Rules are human-taught, general, and enforced at finish with an explicit waive. Purdue found developer-written guidance beat agent-synthesized skills by about 2x on cost savings. Retro already reports per-rule use and waivers.
- Ship is conservative by default: it never merges, never pushes the default branch, commits only recorded paths with hash checks, and opens a draft PR for conditional work. This is stricter than Copilot now that admins can skip the workflow approval.
- Browser looks of the running app are recorded as snapshot-bound evidence, with console errors and dialogs captured. Anthropic noted Puppeteer could not see alert() dialogs.
- Small, scoped fan-out (1-4 subagents, one writer per workspace) fits the evidence that multi-agent setups cost 4-15x and suit coupled coding work poorly.
- EAOS measures itself against the bare host and keeps value lines apart from score, with the noise floor stated (NOISE = 1.5 in retro). Most vendors publish throughput only.

## Not worth copying

- Dark factories, where code ships unread and auto-merges (Osmani's framing; OpenAI's 'human review optional'). Agent PRs merge at about 50-70% vs about 77% for human PRs, and about half of test-passing PRs would not be merged (METR). EAOS's human gate is correct.
- Parallel fan-out or agent teams for coupled writes: about 7x tokens for agent teams, and Anthropic and Cognition both call coding a poor fit. Keep parallelism for read-only work or for writers with disjoint paths.
- Best-of-N sampling with a selector or trained critic (OpenHands, CodeMonkeys). The benchmark gains are real, but they multiply generation cost when EAOS's problem is already cost, and the selector still loses about 12 points between coverage and final score.
- Hiding all tests from the builder. It cuts cheating to near zero but hurts legitimate performance (ImpossibleBench). EAOS's split of hidden scenarios plus visible repo tests is better.
- Prompting for TDD or for the agent to write more tests: no measured gain, and it can raise regressions (2602.07900, TDAD). Script checks with fail-to-pass proof work better.
- Rules or skills the agent writes from its own traces, and memory retrieved by similarity: they are low-level and specific to one trace, and similarity-based memory can mislead (Purdue; the subtask-memory paper).
- LLM summarisation or learned context compressors before simple masking: no consistent gain over masking, and compaction forces a cache rebuild.
- Persona votes in place of asking the user (GStack): unmeasured, and EAOS found that role-play in one context keeps the cost without the mechanism.
- Heavy spec-as-source tooling (Spec Kit and similar): Hill (ESEM 2026, 88k PRs) found no defect difference from spec artifacts, and EAOS's contract is already lighter.
- LLM-judged 'resolved before merge' or vendor merge-rate headlines (Devin 67%, Bugbot 78%) as targets: their denominators are selected and LLM-judged, while independent studies show 1-19% uptake of AI review comments.
- Routing models per phase on list-price math, or switching models mid-stream: the cold transcript read and the lost cache can cost more (TurnCost found delegation lost money in half its settings).
- AI PR-review bots stacked on EAOS's checker (Claude Code Review at $15-25 a review, CodeRabbit): independent studies found AI review suggestions adopted 16.6% of the time vs 56.5% for humans. A second LLM reviewer adds cost to the part that already dominates.

# Harnesses, loops, graphs and factories: what the outside record says, read against our runs

Siva asked for this on 2026-12-05, after three floor runs of the delegation build
(`lab/evals/results/2026-12-delegation-runs.md`): the work was as good or better and the cost was 1.4 to 2.5
times the build before. It adds to `2026-11-24-harness-and-factory-ideas.md` and
`2026-09-17-software-factories-study.md`; nothing there is repeated. Each finding names what our own runs say.

Read with care: I read the primary page for sources marked P, an abstract and introduction for A, and only a
summary by someone else for S. Vendor numbers are the vendor's.

## Sources

| # | Source | Kind | Read |
|---|---|---|---|
| R1 | Anthropic, "Harness design for long-running application development" (2026-03-24) | Lab engineering post | P, first two thirds |
| R2 | OpenAI, "Harness engineering: leveraging Codex in an agent-first world" (2026-02-11) | Lab engineering post | P, first two thirds |
| R3 | Cursor, "Towards self-driving codebases" (2026-02-05) and "Scaling agents" | Vendor research post | P in part, S |
| R4 | Cognition, "Multi-Agents: What's Actually Working" (2026-04-22) | Vendor post | P in part, S |
| R5 | DeepLearning.AI on Devin Fusion and SWE-2 (2026-09-25); scores by Artificial Analysis | Report of an independent benchmark | P |
| R6 | Amazon and Univ. of Washington, single agent against eight coordinated designs on 13 procedures (arXiv, 2026-11-07) | Controlled study | S (a careful one) |
| R7 | FlowPlan, York Univ. (arXiv 2611.13241) | Paper | A |
| R8 | "Context Has a Price", Huawei (arXiv 2611.22238) | Paper, over 20,000 runs | A |
| R9 | "Analyzing and Mitigating Cost-Inefficient Behaviors in Coding Agents", Purdue (arXiv 2609.30725) | Paper, 1,200 + 10,000 trajectories | A |
| R10 | CodeNib, UC San Diego (arXiv 2607.25431) | Paper | A |
| R11 | "Cross-Model LLM Code Review" (arXiv 2607.21656) | Paper, 116 tasks, six conditions | A |
| R12 | StrongDM software factory and Attractor (factory.strongdm.ai; S. Willison, 2026-02-07) | Vendor pages, one independent write-up | P for Attractor, S for the rest |
| R13 | "Graph Engineering in the Era of LLM Agents" (arXiv 2608.21156) | Survey | A |
| R14 | Codebase-Memory, a code graph over MCP (arXiv 2603.27277) | Paper, authors' numbers | S |
| R15 | Addy Osmani, "Loop engineering" | Essay | in the wiki already |

## The five words, and where EAOS sits

R13 orders them: prompt, context, harness, loop, graph. A **harness** is the finished agent (the host). A
**loop** keeps one agent working until a condition holds, with a maker and a separate checker (R15, R1, R2).
A **graph** makes the steps and the allowed moves between them explicit, with state kept at each node so a run
can be watched, resumed and audited (R13; R12's Attractor writes the graph in Graphviz DOT with edges judged
in plain language).

EAOS is not a harness and should not grow a graph engine: hosts own agents. But it already **is** a small
graph enforced by exit codes: start call, units, `finish`, checker, closed; and above that, goal items. What
the graph view adds is in finding 4.

## Findings, ranked by how much of our cost or value they touch

### 1. The bill is calls times context replayed, and nearly all of it is the replay (R7, R8, R9)

- R7: plain Claude Code on Haiku 4.5 spent 3.7M tokens an issue on SWE-bench Pro, **98% of it cache reads**.
  "Repair cost has two drivers: the number of model calls and the context each call replays."
- Ours: F1 `eaos10` printed "1.83M tokens (1.67M of it context read again)". Same shape, 91%.
- So every proposal below is judged by two numbers: lead responses, and how large the lead's context is when
  it makes them. Our lead starts at 53k before any work.

### 2. Coordinated designs cost more tokens than one agent; what pays is a dear model directing a cheap one, counted in money (R5, R6, R4, R3)

- R6, model held fixed: every coordinated design used **1.4 to 4.7 times** the tokens of one agent. Only one
  beat it, and only after its contracts were fixed (below). "The single agent is the efficient default."
- Ours: 1.4 times on F1 and 2.5 times on F2, lead and builder both on Sonnet. Inside R6's range. We measured
  the case with no tier to gain.
- R5, measured by an outside evaluator: a frontier lead (plans, reviews) with a cheap worker (reads, edits,
  tests) **matched the frontier model alone and cost 36% less a task** ($7.90 against $12.40). Another pairing
  lost three points for 39% less.
- How R5's harness does it: the lead resolves what is unclear, writes a **brief with constraints and success
  criteria**, reviews, and takes a task back when the worker stumbles. The two pass briefs, results and
  feedback, **never conversations**, and each keeps its own cache. Moving one session to another model
  mid-task empties the cache and loses the saving.
- That is the shape EAOS built (a brief the runtime writes, a five-line reply, a model per kind). **It was
  tested where it cannot win.** Siva's design had the lead on `inherit`; the floor harness starts every arm
  with `--model sonnet`, so the lead inherited Sonnet and `build: sonnet` bought nothing.

**For EAOS:** delegate where there is a tier to gain or the work cannot fit one context; otherwise the lead
builds. The runtime can know: the ledger already reads the lead's model from the host's transcript, and
`routing.yaml` names the builder's. The start call says which, by rule. Cost is reported in the host's price
as well as tokens (R8: token counts alone mislead).

### 3. When work is handed over, the one who hands it over stays out of the code (R1, R5, R6, R9)

- R1: the planner was told to stay on product and deliverables, **not technical detail**, "if the planner tried
  to specify granular technical details upfront and got something wrong, the errors would cascade". Constrain
  what is delivered; let the builder find the path. Before each piece, builder and evaluator agreed what
  "done" looks like.
- R6: the orchestrator that lost gave each worker a slice and the workers filled gaps with placeholders. The
  one that won gave each worker the **whole procedure**, forbade placeholders, made each commit to a decision
  with its basis, and allowed **one** re-dispatch round with output validation.
- R9: the commonest waste in Claude Code is **the main agent reading again what its subagent already read**
  ("subsumed retrieval"), then near-identical test scripts, then the same test run again unchanged. Together:
  79 to 98% of tasks, up to 22.75% of cost.
- Ours, F2: the lead read the view, service, skeleton and models to write a plan (seven responses), the builder
  read them again, and the lead then read the builder's 600 lines. Lead 1.70M; builders 361k. F1 `eaos9`: the
  reader designed every fix (680k), the builder read for them again.

**For EAOS:** on a delegated task the lead writes criteria as what the person will see, names paths (found by
search, not by reading), and stops. No technical plan. After READY it reads the five lines, not the diff: the
checker is the reviewer. The brief already carries the whole ask and all criteria (R6's fix).

### 4. Make the graph explicit: every answer from the runtime ends with the one next command (R12, R13)

- R12: a run is a walk over a graph, "observable at every node transition, resumable from any checkpoint".
- Ours: agents spent responses finding out what the next legal move was. F1 `eaos9`: `unit cancel` refused for
  want of `--reason`; `finish` refused until a board risk had a verdict; the checker ran `--help` and posted a
  finding twice. Each is one response at 50k to 90k.
- EAOS already prints `next:` in the packet. The same line on **every** call (start, `unit start`, handoff,
  `finish`, a refusal) with the exact command and flags turns "discover the rule by being refused" into
  "read the next step". No engine, no new verb: the graph is the one the runtime already enforces.

### 5. A checker pays when it is stronger than the maker or sees with clean eyes and executes; never when it is weaker (R11, R4, R1)

- R11, review by reading only: a stronger model reviewing a weaker one's draft, 71.6% to 89.7%. **A weaker one
  reviewing a stronger one's draft made it worse, 91.4% to 82.8%.** The strong model reviewing itself: no
  change.
- R4: the same model reviewing in a **context that shared nothing** with the maker found about 2 bugs a pull
  request, 58% of them severe. It worked best with no shared context.
- R1: a separate evaluator is easier to make sceptical than a maker is to make self-critical; it was
  calibrated with worked examples and hard thresholds, and it **drove the running app**. It is worth its cost
  at the edge of what the model does alone, and each part of a harness "encodes an assumption about what the
  model can't do" that should be tested again when the model changes.
- Ours agrees on every line: the checker is never weaker than the lead; it gets no transcript; Sonnet on
  Sonnet approved defects in November and rejected one real defect in December; the Opus checker judged.
- R9's third waste is ours too: both December checkers ran lint, types and tests again though `finish` had
  just run them against the same tree.

**For EAOS:** the checker's brief says which checks passed against this exact tree and that they are not to be
run again; its effort goes to behaviour. Nothing else changes.

### 6. Deterministic rules with the fix in the message are the cheapest back pressure (R2)

- R2: architecture and taste are enforced by custom lints and structural tests, and "because the lints are
  custom, we write the error messages to inject remediation instructions into agent context". The instruction
  file is a ~100-line **map** to deeper documents; one big file failed. Plans live in the repository.
- Ours: this is `eaos.rules.json` and the 2,000-token front door, and the one thing that removed F1's deferrals
  before December was a `forbid` rule shown at the start. Worth checking: that every refusal by a learned rule
  prints its `why` and what to do instead.

### 7. An index is not a sure saving; candidates handed over and then dropped are (R8, R9, R10, R14)

- R8: giving the agent retrieved code cut its search commands 18 to 34% and **raised cost 33 to 42%** at cache
  prices, with no more issues solved. Removing old tool output raised cost 38 to 116% at cache prices.
- R9: structure-aware retrieval gave inconsistent gains and up to 28% more cost. **Guidance written by a
  developer, high-level and not tied to one trace, cut cost by up to 41.7%**, twice what agent-written
  guidance did.
- R10: the best of five policies on 200 tasks handed the agent candidate locations and **withdrew them after
  its first read of the source**: 79 solved, against 66 exploring on demand and 56 with a repository map.
- R14: a code graph answered structural questions with a tenth of the tokens at 83% of the quality (authors).
- Read together with the thread Siva sent: do not build an index into EAOS. Do put `file:line` candidates in
  the brief when the lead has them for free (a lint run, a search), which is R10's winning policy and costs a
  few hundred tokens once. Human-confirmed rules are the "developer-written guidance" of R9.

### 8. Factories: what carries over, and what does not (R12, R2, R3, R4)

- Carries over, already in EAOS: scenarios the builder never sees (R12 moved theirs out of the repository
  after agents wrote `return true`); one writer at a time (R4: "writes stay single-threaded"; R3: locks among
  equal agents failed); one owner answerable for the whole (R3's executor).
- Carries over, not in EAOS: the agent can start the app and look at it (R2: one instance per worktree, the
  browser's debug protocol, logs and metrics it can query; R1: the evaluator clicks through the running app).
  Every UI task of ours still closes "conditional". This remains the largest value gap.
- Does not carry over: fleets, parallel writers, weeks-long runs, a judge per cycle. They answer "throughput
  for a team with a budget", not "one person, one prompt, a Pro plan".

## What I would change in EAOS, in order

1. **Delegation by tier, not by default** (finding 2). The start call decides: lead dearer than `build`, or
   work too big for one context: hand over. Same model and it fits: the lead builds, no builder, no
   `lead_edits` limit. Report cost in price too. This reverses "the lead delegates by default" for same-model
   sessions; it is Siva's call.
2. **A thin lead on delegated work** (finding 3): criteria and paths, no technical plan, no reading the diff
   after READY.
3. **`next:` on every runtime answer** (finding 4).
4. **The checker is told which checks already passed on this tree** (finding 5).
5. **Candidates in the brief** when free (finding 7).
6. `lead_edits` counted by change, not by call (our F2 defect), if the limit survives item 1.

Not proposed: an index or code graph, trajectory pruning, a workflow engine, parallel builders, rules written
by agents without a person's yes.

## What stays unknown

- No run of ours has a frontier lead with a Sonnet builder. R5 says that is where this pays; it is one
  vendor's harness and one index.
- No Haiku unit has run. R7's largest savings were on Haiku, by another method.
- Whether a Sonnet checker on Sonnet work earns its 440k to 970k. R4 says clean context helps; R11 says the
  same model reading its own work without running it gains nothing.

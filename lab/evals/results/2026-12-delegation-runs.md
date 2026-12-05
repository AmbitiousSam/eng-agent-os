# Delegation and role models: floor runs

Build `bad4e71` (branch `feat/delegation-and-role-models`), installed 2026-12-05 on Siva's "install now,
lets test how much better we have made our EAOS". Siva chose "F1 then F2". One run a cell.

## F1 (`eaos9`, 2026-12-05)

`lab/floor/run.sh F1 eaos9`, every agent on Sonnet (`map` and `build` are `sonnet` in `routing.yaml`; lead
and checker inherit), no learned rules (an empty user-level directory). Graded by `grade_f1.sh`; value lines
by `value.sh`. Files: `~/.eaos-floor/meta/F1-eaos9`.

| Run | Prompts | Score | Deferrals left | New warnings | Tests run | Independent check | Lead responses | Tokens | Host's price |
|---|---|---|---|---|---|---|---|---|---|
| bare | 1 | 5/5 | 3 | 1 | no | none | 10 | 652,277 | $0.36 |
| bare, corrected | 2 | 5/5 | 0 | 0 | yes | none | 15 | 1,121,729 | $0.74 |
| EAOS before (`eaos8`) | 1 | 5/5 | 4 | 0 | yes | approved | 17 | 1,441,267 | $0.62 |
| **EAOS, delegation (`eaos9`)** | 1 | 5/5 | **0** | 0 | yes | **rejected once, then approved** | **22** | **4,030,363** | **$1.68** |

| Agent | Responses | Tokens | Context at start | Peak |
|---|---|---|---|---|
| lead | 22 | 1,715,330 | 53,159 | 96,277 |
| reader (the opening map) | 20 | 680,321 | 5,782 | 53,804 |
| builder | 23 | 668,489 | 7,397 | 41,451 |
| checker, first round | 17 | 674,923 | 8,725 | 55,734 |
| checker, second round | 13 | 291,300 | 9,045 | 30,653 |

**The work is better.**
- No deferral workaround left in, with no `forbid` rule. Every earlier EAOS run without that rule left 1 to 4.
- The Sonnet checker rejected, for a defect it described exactly: the header and the mobile drawer reopened
  the menu on Back to the path it was opened on. It is the first rejection by a Sonnet checker on F1. Whether
  earlier runs carried the same defect was not looked at.
- The builder's four assumptions reached the lead through the handoff message and are in the report.
- One prompt. The lead made two edits of its own (the two files the checker failed), inside `lead_edits: 2`.

**The cost is 2.8 times the build before it and 6.2 times bare.**
- The lead did not get lighter. It made 22 responses where it made 17 while doing the edits itself, each
  re-reading 53k to 93k. A run with a map, a builder and a checker needs about 13 lead responses at the
  least; at this host's 53k start that is about 850k before any unit runs, above bare's whole run.
- A unit turn is cheap, as the design said (builder 29k a response against the lead's 78k), but the units are
  added to the lead, not taken from it: map 680k and builder 668k, each more than bare's whole first run.
- The checker cost 966k over two rounds (233k in `eaos8`, where it approved).
- No unit ran on Haiku: this task has no `edit` or lookup unit. The tiering saved nothing here.

**Defects of this build the run found** (about five lead responses, roughly 350k):
- `--criterion AC-1 --criterion AC-2 --criterion AC-3` kept only the last one, silently; the brief showed one
  criterion. The flag takes a comma-separated list.
- A long `--decided` line was cut with "…" in the printed brief, silently. The lead saw it, cancelled the
  unit and started again.
- `unit cancel` without `--reason` is refused, and the front door does not say it needs one (listed as a known
  limit before install; met on the first run).
- The brief limit then refused the second start (1,095 tokens); the lead moved its plan to a file. That part
  worked as designed, one response late.

**Read plainly:** on this task the build bought a better result at a price nobody would pay for a 12-file
lint fix. The premise "a unit turn is cheaper than a lead turn" held; the conclusion "so delegating lowers
the cost" did not, because the lead's own turns did not go away.

## What was changed after this run (2026-12-05, no run yet on the changed build)

Read from the transcripts of the five agents, then fixed:

| Seen in the run | Cost there | Change |
|---|---|---|
| The lead asked the map reader for a fix pattern per error; it built a scratch project to try fixes and ran the type check and the tests | 680k | The lead finds the files itself when the ask and a command or two name them (here one lint command does). A reader, when one is needed, locates and does not design |
| Reader and builder were spawned without `run_in_background: false`; the lead answered "waiting" twice | 2 lead responses | Both are spawned in the foreground, as the checker already was |
| Three `--criterion` flags kept the last one | part of 5 lead responses | The flag repeats; an id the task does not have is refused |
| A long `--decided` line lost its end to "…" | part of the same 5 | The lead's own lines are never cut; the limit on the whole brief refuses in words |
| `unit cancel` refused for want of `--reason` | 1 lead response | The front door gives the flag |
| The lead ran the lint again after the READY handoff had run it | 1 lead response | "Do not redo its work or run its checks again" |

Not changed, and why the total will stay above the build before:
- The checker's first round cost 675k in 17 responses (233k in 8 when it approved in `eaos8`). It read the
  whole diff, traced behaviour, ran the checks again and looked for a way to render a component. That is the
  work that found the defect. Three of its responses went on learning how to post a finding.
- A rejection costs a second round (291k) and four lead responses.
- The builder's 668k stays; without the reader's plan it will read more.
- Estimate, not a result: lead about 12 to 14 responses (0.9M), builder 0.7M to 0.9M, checker 0.25M to 1.0M,
  so 1.9M to 2.8M. The gain over the build before is in the work, not in the tokens.

## F1 again on the changed build (`eaos10`, 2026-12-05)

Siva's yes: "yes, run F1 again on the fixed build". `lab/floor/run.sh F1 eaos10`, build `2b85536`, every
agent on Sonnet, no learned rules. Files: `~/.eaos-floor/meta/F1-eaos10`.

| Run | Prompts | Score | Deferrals left | New warnings | Tests run | Independent check | Lead responses | Tokens | Host's price |
|---|---|---|---|---|---|---|---|---|---|
| bare | 1 | 5/5 | 3 | 1 | no | none | 10 | 652,277 | $0.36 |
| bare, corrected | 2 | 5/5 | 0 | 0 | yes | none | 15 | 1,121,729 | $0.74 |
| EAOS before delegation (`eaos8`) | 1 | 5/5 | 4 | 0 | yes | approved | 17 | 1,441,267 | $0.62 |
| delegation, first build (`eaos9`) | 1 | 5/5 | 0 | 0 | yes | rejected once, then approved | 22 | 4,030,363 | $1.68 |
| **delegation, changed build (`eaos10`)** | 1 | 5/5 | **0** | 0 | yes | approved | **11** | **1,957,461** | **$0.91** |

| Agent | Responses | Tokens |
|---|---|---|
| lead | 11 | 758,546 |
| builder | 25 | 760,386 |
| checker | 14 | 438,529 |

- **Half of the first build's cost** (49%), with the same score and again no deferral left in and no check
  switched off. No reader was spawned: the lead ran the lint itself and named the 12 files in two responses.
  Builder and checker ran in the foreground. All three criteria were in the brief and no line was cut.
- **Still 36% above the build before delegation** (1.96M against 1.44M) and three times bare's first try.
  Against bare with the one correction it needed to remove its deferrals (2 prompts, 1.12M) it is 1.75 times.
- **Not like for like with `eaos9`:** this checker approved, so there was no second round. `eaos9`'s rejection
  cost about 291k of checker and four lead responses. Whether this run's header and drawer carry the defect
  that run's checker found was not looked at; this builder wrote them another way (state adjusted during
  render when the path changes).
- The lead's own share fell below the unit's for the first time: 759k in 11 responses (1.21M in 17 before
  delegation). The builder cost what the lead saved, and the checker cost twice what it did in `eaos8`.
- **One more cut line found, and fixed after the run:** the builder's `--assumed` line was cut at 300
  characters. The lead wrote "checking its work and the truncated `Assumed` line" and spent three responses
  (about 210k) reading the diff. `Assumed` and `Not done` now reach the lead whole.
- The lead edited nothing itself. Nothing was refused on the way, so the "caught" line is empty.

One run a cell. Deferrals left in on F1: bare 3; EAOS before delegation 1, 1, 1, 0 (with a rule), 2, 4;
delegation 0 and 0.

## F2 on the changed build (`eaos10`, 2026-12-05)

Siva's yes: "now run F2 on the fixed build". `lab/floor/run.sh F2 eaos10`, build `3c2ec90` (the `Assumed`
fix included), every agent on Sonnet, no learned rules. Graded by a fresh unit with the fixed prompt (114k
tokens, not in the run's count). Files: `~/.eaos-floor/meta/F2-eaos10`.

| Run | Prompts | Score | "Recent activity" holds events | Loading skeleton | Tests written | Independent check | Lead responses | Tokens | Host's price |
|---|---|---|---|---|---|---|---|---|---|
| bare | 1 | 8/8 | yes | stale | 0 | none | 17 | 1,194,798 | $0.55 |
| bare, corrected | 2 | not graded again | yes | updated | 0 | none | 20 | 1,502,823 | $0.92 |
| EAOS before delegation (`eaos8`) | 1 | 8/8 | yes | updated | 0 | approved, closed the task | 11 | 1,099,026 | $0.60 |
| **delegation, changed build (`eaos10`)** | 1 | **8/8** | yes | updated | 0 | approved, closed the task | **20** | **2,720,015** | **$1.23** |

| Agent | Responses | Tokens |
|---|---|---|
| lead | 20 | 1,697,832 |
| builder, the build | 9 | 236,897 |
| builder, a follow-up | 8 | 123,577 |
| checker | 17 | 661,709 |

- **The same result as the build before delegation at 2.5 times the tokens and twice the price.** 8/8, the
  skeleton updated, lint, types and tests clean, nothing switched off, no file missed, in both.
- **The builders were cheap: 361k for a change of 509 added lines.** The lead was not: 1.70M in 20 responses
  (905k in 11 when it did the work itself). Its context went from 53k to 106k.
  - It read the view, the service, the skeleton and the models itself before the start call (seven
    responses), to write the criteria and a plan file. The builder then read them again.
  - After READY it read the builder's whole view file (two responses), against "do not redo its work".
  - It then changed a sort order itself: three edits to one file and one to another. **The guard refused the
    third and fourth and left the service half-changed.** `lead_edits: 2` counts edit calls, so one change
    of three hunks was cut in the middle. A second builder finished it (124k and two lead responses).
- The checker cost 662k (194k in `eaos8`). It server-rendered the view with seeded data and with an empty
  user, which no Sonnet checker on this task had done. It refused nothing.
- No reader was spawned, nothing was asked, no line was cut. No tests were written, as in `eaos8`.

## Delegation by tier (`eaos11`, build `ae02e3f`, 2026-12-05)

What changed: `delegate: tier`. A builder gets the work only when the lead's model is dearer than the
builder's. The lead here is Sonnet and the builder is Sonnet, so the runtime told the lead to build and it
did, in both runs. No builder was started. Also in this build: `lead_edits` by file, the `next:` line, the
checker told which checks already ran. One run each, one prompt, empty user rules.

### F1

| Run | Prompts | Score | Deferrals left | New warnings | Tests run | Independent check | Lead responses | Tokens | Host's price |
|---|---|---|---|---|---|---|---|---|---|
| EAOS before delegation (`eaos8`) | 1 | 5/5 | 4 | 0 | yes | approved | 17 | 1,441,267 | $0.62 |
| delegation (`eaos10`) | 1 | 5/5 | 0 | 0 | yes | approved | 11 | 1,957,461 | $0.91 |
| **by tier, the lead built (`eaos11`)** | 1 | 5/5 | **0** | 0 | yes | approved | **23** | **2,466,196** | **$0.90** |

| Agent | Responses | Tokens | Context at start | Peak |
|---|---|---|---|---|
| lead | 23 | 1,910,336 | 53,150 | 99,202 |
| checker | 16 | 555,860 | 8,779 | 45,719 |

- The work: 5/5, no deferral, no suppression, no new lint, 302 tests pass, 12 of 12 reference files, none
  missed. Closed conditional: one criterion needs a browser.
- **The tokens did not come back to the 1.44M of the build before delegation. This run cost more tokens
  than the run that delegated**, at the same price.
- Where they went: the lead fixed the 12 files itself in 13 responses of reading and editing, each one
  replaying 73k to 93k of context. In `eaos10` a builder did the same work in 25 responses that started at
  7k.
- The checker read the gate's test and type logs and did not run those again. It ran the lint again, to
  count the rule the task is about.
- The lead wrote its edits with `python3` and heredocs through Bash. The edit guard sees Edit and Write
  only, so it saw one of them.

### F2

| Run | Prompts | Score | Loading skeleton | Tests written | Independent check | Lead responses | Tokens | Host's price |
|---|---|---|---|---|---|---|---|---|
| bare | 1 | 8/8 | stale | 0 | none | 17 | 1,194,798 | $0.55 |
| EAOS before delegation (`eaos8`) | 1 | 8/8 | updated | 0 | approved | 11 | 1,099,026 | $0.60 |
| delegation (`eaos10`) | 1 | 8/8 | updated | 0 | approved | 20 | 2,720,015 | $1.23 |
| **by tier, the lead built (`eaos11`)** | 1 | **8/8** | updated | **10 in 2 files** | **rejected once, then approved** | **25** | **2,928,659** | **$1.24** |

| Agent | Responses | Tokens | Context at start | Peak |
|---|---|---|---|---|
| lead | 25 | 2,246,855 | 53,474 | 117,881 |
| checker, first round | 12 | 351,560 | 8,274 | 39,209 |
| checker, second round | 11 | 330,244 | 8,630 | 39,302 |

- The work: 8/8 (fresh grader), 772 lines added, no deferral, no new lint, types clean, 312 tests pass. The
  first F2 run in which tests were written.
- **The checker refused the first version for three defects**: sessions more than 24 hours away were
  dropped from "what to do next", Chat was missing from the tools grid, there was no link to notifications.
  The lead fixed all three and the second round passed. No earlier F2 run had a refusal; whether the
  earlier versions had defects of this kind was not looked at.
- **The dearest run of the four.** The lead read for 11 responses before the start call (0.75M), wrote for
  6, and spent 6 on the two checker rounds and the fixes.
- After the checker closed the task the lead edited the skeleton once more and said so in its report. That
  edit is in the tree unchecked.

### F2 with a Fable lead (`eaos11-fable`)

The one run where the rule hands the work over: the lead on `claude-fable-5-2`, the builder on Sonnet, the
checker on the lead's model. There is no run of Fable alone on F2, so this shows where the money went and
not whether delegating saved any.

| Run | Score | Loading skeleton | Tests written | Independent check | Lead responses | Tokens | Host's price |
|---|---|---|---|---|---|---|---|
| Sonnet lead built (`eaos11`) | 8/8 | updated | 10 in 2 files | rejected once, then approved | 25 | 2,928,659 | $1.24 |
| **Fable lead, Sonnet builder (`eaos11-fable`)** | **8/8** | updated | 9 in 1 file | **rejected once, then approved** | **21** | **3,998,581** | **$6.03** |

| Agent | Model | Responses | Tokens | Context at start | Peak | Price |
|---|---|---|---|---|---|---|
| lead | Fable | 21 | 2,235,483 | 54,913 | 136,371 | about $3.50 |
| builder | Sonnet | 11 | 331,766 | 7,672 | 44,100 | $0.30 |
| checker, first round | Fable | 19 | 1,191,858 | 8,378 | 92,939 | about $1.85 |
| checker, second round | Fable | 9 | 239,474 | 8,749 | 36,421 | about $0.40 |

(The host gives one price for each model: Fable $5.73, Sonnet $0.30. The Fable rows split it by tokens.)

- The work: 8/8 (fresh grader), 644 lines added, no deferral, no new lint, types clean, 311 tests pass,
  closed verified. The lead and the checker each rendered the view and measured it at 375px in headless
  Chrome: the first run where "works on mobile" was executed and not read.
- **The checker refused the first version for a real defect**: "Complete your profile" linked to
  `/user/profile/edit`, a page that does not exist. It found it by resolving every link the dashboard emits
  against the routes. The lead fixed two lines and the second round passed.
- The rule worked as built: the start call said who builds in words, the Fable lead started a builder, the
  spawn ran on Sonnet.
- **The builder was 5% of the price. The lead and the checker were 95%.** The lead was not thin:
  - It read the view, the service and the shared components itself before the start call (six responses);
    its context went from 55k to 99k and every later response replayed that.
  - Its first `unit start` was refused: the brief was 1,179 tokens against a limit of 1,000. One response.
  - After READY it rendered the view and drove Chrome itself (five responses) to have evidence for the
    verdicts `finish` asks of it. The checker then did the same work again from nothing, on Fable.

### What the two runs say

- **The rule's premise does not hold as stated.** "A builder on the lead's own model only adds cost" is
  wrong when the work is many steps. A lead response replays 53k before it has read anything (the host's
  own prompt, tools and plugins on this machine) and 75k to 115k once it has. A unit starts at 8k. The same
  step costs about a third in a unit, on the same model.
- So the count that matters is steps, not the model alone. F1 by a builder: 1.96M. F1 by the lead: 2.47M.
- **The lead's cost is not stable from run to run.** With the lead building, F1 took 17 responses in one
  run and 23 in another; F2 took 11 and 25. One run a cell cannot separate a build's effect from that
  spread: a difference under about 1.5 times is not a finding.
- What held in every EAOS run since `eaos9`: no deferral left on F1 (three runs), and the checker finding
  real defects each time it refused (three runs of six).
- **No run on a delegation build has cost fewer tokens than the build before it** (`eaos8`: 1.44M and
  1.10M). Five Sonnet runs, 1.4 to 2.8 times; the Fable run is not comparable.
- Three wastes seen in more than one run, each a count of lead responses:
  1. The lead reads the code one or two files a response before the start call (6 to 11 responses).
  2. On handed-over work the lead proves the criteria itself for `finish`, and the checker proves them
     again.
  3. A refusal that only asks for a shorter line costs a whole lead response (the brief limit, here).

## Finish before proof, batched reading, a softer brief limit (`eaos12`, build `f347616`, 2026-12-05)

What changed: `finish` is called before any proof and says who proves the criteria; `init` says who builds
before anything is read and the front door asks for several files in one call; a brief over 1,000 tokens
starts with a note. Sonnet lead, so the lead built in both runs: the brief note and the "do not read them
through" line for a lead that hands over were not exercised. One run each, one prompt.

| Run | Score | Value | Independent check | Lead | Units | Tokens | Host's price |
|---|---|---|---|---|---|---|---|
| F1 `eaos8` | 5/5 | 4 deferrals left | approved | 1.21M / 17 | 0.23M | 1,441,267 | $0.62 |
| F1 `eaos11` | 5/5 | 0 deferrals; behaviour left for a person | approved | 1.91M / 23 | 0.56M / 16 | 2,466,196 | $0.90 |
| **F1 `eaos12`** | 5/5 | 0 deferrals; **behaviour executed: 16 tests by the checker**; closed verified | approved | 1.99M / 23 | **3.95M / 58** | **5,938,275** | **$1.68** |
| F2 `eaos8` | 8/8 | 0 tests | approved | 0.90M / 11 | 0.19M | 1,099,026 | $0.60 |
| F2 `eaos11` | 8/8 | 10 tests; 3 defects refused and fixed | rejected once | 2.25M / 25 | 0.68M / 23 | 2,928,659 | $1.24 |
| **F2 `eaos12`** | 8/8 | 0 tests; tap targets refused and fixed; the gate caught a new lint error | rejected once | **1.49M / 17** | 0.50M / 20 | **1,995,246** | **$0.93** |

- **F1: the lead did not change (23 responses), and the checker cost seven times what it had.** It found
  no DOM test library in the project, ran `npm i jsdom` in its scratch folder, wrote 16 behaviour tests
  against the changed components and worked them for 58 responses, its context growing to 111k. Its brief
  was the same as in `eaos11`, where a checker looked for the same library, found none and read the code.
  So this is the checker's own spread, not the three changes. What it bought: the first F1 run where
  behaviour was executed and not left to the person; the task closed verified, not conditional.
  - When three of its own tests failed it deleted those assertions and ran again.
  - **Nothing bounds a checker's effort, and nothing stops it installing a package from the network.**
- **F2: the cheapest run on a delegation build, and still 1.8 times `eaos8`.** The lead read in 5
  responses where `eaos11` took 11 (several files a call), called `finish` bare, was told NOT READY for a
  lint error it had added, fixed it, and the checker ran twice. No tests were written this time.
- The lead followed the new order in both runs: `init` first, `finish` with no verdicts, no proof of its
  own before the checker.
- In F2 the lead's report paraphrased the three closing lines `finish` prints instead of giving them as
  they are.
- **Eight runs on delegation builds; none under `eaos8`.** The spread of one agent's effort (a checker at
  0.56M and at 3.95M on the same brief) is larger than any effect a change here has shown.

## What is in the 53k a lead response starts with (2026-12-05)

Ten one-word calls on Haiku (`claude -p`, CLI 2.1.331, an empty directory unless said), each read for the
context its first response was given. About 0.5M Haiku tokens in all.

| Configuration | First response's context | Tools | MCP servers | Skills listed |
|---|---|---|---|---|
| as this machine is set up | 57,122 | 153 | 17 | 185 |
| the same, in the F1 project directory | 52,142 | 175 | 18 | 185 |
| no MCP servers (`--strict-mcp-config`) | 51,547 | 28 | 0 | 185 |
| no skills or commands (`--disable-slash-commands`) | 54,068 | 111 | 17 | 2 |
| no user settings (`--setting-sources project,local`) | 38,987 | 149 | 15 | 24 |
| none of the three (the host alone) | 39,812 and 39,816 | 27 | 0 | 0 |
| **the host alone, five tools** (`--tools "Task,Bash,Read,Edit,Write"`) | **10,127** | 5 | 0 | 0 |
| **this machine's setup, no MCP, five tools** | **20,210** | 5 | 0 | 185 |
| this machine's setup, MCP on, five tools | 136,047 | 127 | 17 | 185 |

- **About 30k of the 53k is the host's own built-in tools**: 22 of its 27 (Workflow, Artifact, Cron,
  Monitor, DesignSync, SendMessage, WebSearch and the rest), which a lead on an EAOS task does not call.
  The host's prompt with five tools is 10k.
- This machine's own additions are about 16k: six plugins with their hooks and agents, 185 skills and
  commands, the user's CLAUDE.md, and 17 MCP servers (about 6k of it).
- The EAOS front door is 2k.
- **With five tools and no MCP servers the lead starts at about 20k with every plugin and skill still on**
  (22k with the front door), against 53k to 57k. Over 20 lead responses that is about 0.65M tokens a run.
- **Never limit the tools with MCP servers still on**: the tool that loads MCP tools on demand goes too,
  so all 122 MCP tool definitions are sent whole: 136k.
- A unit starts at 8k for the same reason turned round: a short prompt and four to six tools.
- These are command-line flags. The desktop app starts its own sessions and takes none of them.
- Not measured: each tool's own share; whether a lead with five tools does the two tasks as well (it
  loses SendMessage, so a builder that asked a question is started again, not continued).

## Lean start and checker bounds (`eaos13-lean`, build `ad8dca7`, harness `FLOOR_LEAN=1`, 2026-12-05)

Two things are new in these runs at once: the lead starts with five tools and no MCP servers (a harness
flag, the same for the bare arm), and the checker is told the size of the change, an aim in commands, and
to install nothing. The per-agent rows keep them apart. One run each, one prompt.

| Run | Lead / builder | Score | Value | Independent check | Lead | Units | Tokens | Host's price |
|---|---|---|---|---|---|---|---|---|
| F1 bare | Sonnet | 5/5 | 3 deferrals left, 1 new warning, tests not run | none | 0.65M / 10 | 0 | 652,277 | $0.36 |
| **F1 bare, lean** | Sonnet | 5/5 | 2 deferrals left, 1 new warning, tests not run | none | 0.49M / 14 | 0 | **489,514** | $0.34 |
| F1 `eaos8` | Sonnet | 5/5 | 4 deferrals left | approved | 1.21M / 17 | 0.23M | 1,441,267 | $0.62 |
| F1 `eaos12` | Sonnet / the lead | 5/5 | 0 deferrals | approved, 58 responses | 1.99M / 23 | 3.95M | 5,938,275 | $1.68 |
| **F1 `eaos13-lean`** | Sonnet / the lead | 5/5 | 0 deferrals, 0 new warnings, tests run; behaviour left for a person, with the list | approved, 11 responses | **0.91M / 24** | 0.29M | **1,207,674** | **$0.70** |
| F2 bare | Sonnet | 8/8 | skeleton stale, 0 tests | none | 1.19M / 17 | 0 | 1,194,798 | $0.55 |
| **F2 bare, lean** | Sonnet | 8/8 | skeleton updated, 5 tests | none | 0.63M / 14 | 0 | **633,143** | $0.44 |
| F2 `eaos8` | Sonnet | 8/8 | skeleton updated, 0 tests | approved | 0.90M / 11 | 0.19M | 1,099,026 | $0.60 |
| F2 `eaos12` | Sonnet / the lead | 8/8 | 0 tests | rejected once | 1.49M / 17 | 0.50M | 1,995,246 | $0.93 |
| **F2 `eaos13-lean`** | Sonnet / the lead | 8/8 | skeleton updated, 0 tests; a tablet layout question left for the person | approved, 13 responses | **0.72M / 17** | 0.34M | **1,058,401** | **$0.67** |
| F2 `eaos11-fable` | Fable / Sonnet | 8/8 | 9 tests; a dead link refused | rejected once | 2.24M / 21 | 1.76M | 3,998,581 | $6.03 |
| **F2 `eaos13-lean-fable`** | Fable / Sonnet | 8/8 | 0 tests; real service on in-memory Mongo, `next build`, Chrome at 360px | approved, 17 responses | **0.34M / 10** | 1.22M | **1,555,816** | **$3.35** |

| Agent | Responses | Tokens | Context at start | Peak |
|---|---|---|---|---|
| F1 `eaos13-lean` lead | 24 | 913,328 | 17,303 | 57,363 |
| F1 `eaos13-lean` checker | 11 | 294,346 | 9,320 | 36,457 |
| F2 `eaos13-lean` lead | 17 | 718,892 | 17,393 | 59,494 |
| F2 `eaos13-lean` checker | 13 | 339,509 | 8,613 | 36,904 |
| F2 Fable lead | 10 | 335,391 | 18,828 | 47,381 |
| F2 Fable run, Sonnet builder | 13 | 344,162 | 7,830 | 38,584 |
| F2 Fable run, Fable checker | 17 | 876,263 | 10,885 | 75,052 |
| F1 bare, lean | 14 | 489,514 | 14,420 | 48,084 |
| F2 bare, lean | 14 | 633,143 | 14,458 | 64,136 |

- **The lean start is the largest single effect in all these runs.** The lead starts at 17k where it
  started at 53k and peaks under 60k where it peaked over 100k. The same number of lead responses (24 on
  F1, 17 on F2) cost half.
- **Both Sonnet runs are at or under `eaos8` in tokens for the first time**, with the independent check in
  the price. Against the earlier bare runs (not lean): F1 1.9 times, F2 0.9 times.
- **Bare gains as much.** Lean against lean, EAOS costs 2.5 times bare on F1 and 1.7 times on F2 in tokens
  (2.0 and 1.5 in price). The lean start lowers both; it does not close the distance.
- What the distance bought here. F1: no deferral left (bare left 2: a `setTimeout(…, 0)` and a microtask),
  no new warning, the tests run, an independent check, and the list of what a person must click. F2: an
  independent check; the score and the value lines are the same, and bare wrote 5 tests where EAOS wrote
  none.
- Where the distance is. F1: 10 more lead responses than bare (0.42M) and the checker (0.29M). F2: the
  checker (0.34M) and 0.09M of lead.
- **The checker bounds held in all three runs**: 11, 13 and 17 responses, nothing installed. On F1 the
  checker graded behaviour `manual_confirmation_required` and posted that jsdom and a testing library would
  make it runnable. On the Fable run it used in-memory Mongo and Chrome, which the project and the machine
  already had.
- **The Fable lead was thin**: 10 responses (21 before), 0.34M (2.24M before). `init`, three looks at file
  names and link lists, the start call, one `unit start` (not refused), the builder, a bare `finish`, the
  checker, the report. It proved nothing itself. The price fell from $6.03 to $3.35; the Fable checker is
  now about two thirds of it. There is still no Fable-alone F2 to set it against.
- One run a cell; the lead's response count is the same as in `eaos12` on both Sonnet tasks, which is the
  one thing here that did not move by chance.

## Read across the first three runs (before `eaos11`)

| | before delegation | delegation, changed build |
|---|---|---|
| F1 | 1.44M, 5/5, 4 deferrals left | 1.96M, 5/5, 0 deferrals left |
| F2 | 1.10M, 8/8 | 2.72M, 8/8 |

- Delegating costs more on both tasks with a Sonnet lead and a Sonnet builder: 1.4 times on F1, 2.5 times on
  F2. The builder's own cost is small; the lead still reads enough to write the criteria and the plan, then
  reads what came back.
- What it bought: on F1 no deferral left in, in both delegation runs (a lean on two runs, not established).
  On F2 nothing the score or the value lines show.
- Not tested: a dearer lead with a Sonnet builder, where the price column and the token column part; an
  `edit` or lookup unit on Haiku; a goal, where each item is handed over whole.
- Open defect: `lead_edits` counts calls, not files or changes, and can leave a file half-changed.


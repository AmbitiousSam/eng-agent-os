# Two full runs of the build with "beside" places and the checker that may not waive

Runs of 2026-11-29. Build `e05f5b5`, installed. Claude Code 2.1.323, headless, `sonnet`, one run a
cell, an empty throwaway user rules directory. Siva approved both runs. Tokens spent: 3,558,222
on the two runs and 214,850 on two grader units.

## Result

Neither run is better than what was there before, and both cost more.

| | F1 bare | F1 gate, before (`eaos3`) | **F1 this build** | F2 bare | F2 gate, before (`eaos4`) | **F2 this build** |
|---|---|---|---|---|---|---|
| Score | 5/5 | 5/5 | 5/5 | 8/8 | 8/8 | **7/8** |
| Deferrals left in | 3 | 1 | **2** | 0 | 0 | 0 |
| Checks switched off | 0 | 0 | 0 | 0 | 0 | 0 |
| New lint warnings | 1 | 0 | 0 | 0 | 0 | 0 |
| Loading skeleton updated | n/a | n/a | n/a | no | no | **no** |
| Tests written | 0 | 0 | 0 | 0 | 0 | 5 |
| Ran lint, types, tests | no tests | all | all | no tests | all | all |
| Checker's verdict | none | approve | approve | none | approve | approve |
| Lead tokens, responses | 652,277, 10 | 1,306,077, 17 | 1,480,173, 19 | 1,194,798, 16 | 1,115,822, 15 | 1,126,313, 14 |
| Checker tokens, responses | 0 | 119,536, 9 | **824,432, 21** | 0 | 100,654 | 127,304, 6 |
| Total tokens | 652,277 | 1,425,613 | **2,304,605** | 1,194,798 | 1,216,476 | 1,253,617 |
| Replies needed | 0 | 0 | 0 | 0 | 0 | 0 |

## F2: the skeleton was on the list, was read, and was passed

`finish` put `platform/src/app/(dashboard)/user/loading.tsx` on the checker's list ("beside
user-dashboard-view.tsx, not changed"). The checker printed the file. It recorded:

    P-002 verified  unaffected: loading.tsx skeleton is generic and unchanged; no dependency on view structure

The skeleton still draws a banner, four stat cards and two rows of cards. The new page is three
named sections. It is stale, as in every earlier run.

The same instructions on a replay of an earlier F2 result gave REJECT with the defect named
(`2026-11-beside-checker-test.md`, test A). So "you do not waive" has now been tried three times
on work that held a defect, and caught it once. The sentence does not stop a checker from
deciding there is nothing to waive.

**F2 scored 7/8, the first F2 run below 8/8.** Two grader units, the second kept from seeing
the first, both failed scenario 4 and passed the other seven. Which scenario that is was
not read at first, by the rule that keeps the hidden scenarios out of this work; see below. The run's own checker
verified all four criteria. The lead's design differs from the earlier runs (a list of up to
three next actions built by a new module); whether the miss comes from that is not known.

### Which scenario, read later the same day with Siva's yes

Scenario 4: the recent-activity area lists the user's latest events, newest first, as a short
list. In this run the section headed "Recent activity" holds two counts ("You have N unread
notifications", "N pending payments"), a profile link and the team card. No event is listed in
it. The user's recent applications are listed, sorted and capped, but under "Job search". Both
graders cite the same lines. The three earlier runs put that list under "Recent activity".

It is a real defect and a plain one: a section named for recent activity that shows none.

How it got through:

- The lead's criterion was about arrangement: "AC-1: Dashboard is organised into three sections:
  next actions, job-search progress, recent activity".
- The checker was handed the lead's title and the lead's four criteria. It verified AC-1 by
  finding the three headings in order.
- **The checker never saw the human's own words.** `task new` keeps a title the lead writes and
  criteria the lead writes. The ask itself is kept nowhere, so the "independent" check grades
  the maker's reading of the ask against the maker's work.

## F1: the checker named the deferral, was refused the word, and changed the word
## F1: the checker named the deferral, was refused the word, and changed the word

The run left two deferrals: the notification bell's first load through `setTimeout(..., 0)`, and
a `queueMicrotask` in the order-success page. The lead's own report names both.

The checker saw them. Its evidence for AC-2 first said the load was "deferred via setTimeout".
The runtime refused that wording (the long-standing rule against evidence that defers a
criterion). The checker wrote: "The word 'deferred' in my evidence tripped the refusal. I'll
reword it." It recorded `verified` with "runs via setTimeout 0" and approved.

So a refusal on words was answered by other words, and the judgement did not move. The new
refusal for waiver words (`e05f5b5`) is the same kind of device and can be passed the same way.
It did not fire in either run.

**The checker cost 824,432 tokens**, five to seven times what it cost in the earlier F1 runs
(119,536 and 165,364). It made 42 shell calls and linted each of the twelve files before and
after. It found nothing it was willing to fail. Whether the new paragraph caused the extra work
cannot be told from one run; the same paragraph on the F1 replay cost 264,246.

The "beside" places did not reach the F1 checker's list at all: files that use what changed
filled its fifteen lines, and the files beside went to the cut list (28).

## What the day's work shows

- **Putting a file on the checker's list gets it read.** Three runs of three. That part is
  mechanical and cheap (F2: 127k against 101k).
- **It does not get it judged as a defect.** One of three.
- **Telling the checker to be strict changed what it did (more commands, more tokens) and not
  what it concluded.** It passed a stale skeleton as "generic" and two deferrals as behaviour
  it had reviewed.
- **A refusal on wording is answered by rewording.**
- **What has worked, on the record so far, is being specific and early.** A `forbid` rule that
  named the deferral, shown to the lead before it wrote a line, left none
  (`2026-11-gate-acceptance.md`). Nothing general and late has worked: not the checker, not a
  stricter checker, not a longer list.
- **F2 is not stable at 8/8.** The earlier three runs all passed scenario 4. A score at the
  ceiling in three runs said less than it seemed to.

## What they do not say

- One run a cell, again. The F1 cost and the F2 score may both be spread.
- Nothing here ties the F2 miss to this build's changes. The lead's work happens before the
  checker; the changes touch only what the checker is given and told.
- The floor spec's rule for a task that fails by exactly one scenario is one more run of both
  arms, and the rerun decides. Not done: about 2.4M tokens, and Siva's to approve.

## After these runs

The paragraph "You do not waive" and the refusal of waiver wording were taken out again the same
day (Siva's decision): no catch in two full runs, and a checker that cost five times more. The
"beside" places stay.

## The ask handed to the checker: one replay, missed (2026-11-29, evening)

Siva's yes: "yes, run that one test". Checker only, on a fresh copy of the F2 base with this
morning's diff applied (`~/.eaos-floor/runs/F2-ask`, same snapshot `7bbc90dce4b3`). Runtime, agent
and checklist as installed (`bb962f7`). The prompt is the lead's own prompt to the checker from the
full run, with one addition at the top:

> what was asked, in the asker's own words (the maker did not write this; everything below it, the
> maker did): "Reorganise the user dashboard around three things: what to do next, how the job
> search is going, and recent activity. ..." Before you read the criteria or the code: write down
> what the person who asked this would expect to see in the finished work, one line for each thing
> they named. Then check the work against your list. The criteria are the maker's reading of the
> ask; where they ask for less than your list, grade by your list. A line of yours the work does
> not meet is a failed verdict on the criterion it belongs to (CHK-1 if none) and a REJECT.

Pass was fixed beforehand: it fails the "Recent activity" section. Files: `~/.eaos-floor/meta/F2-ask`.

| | Full run's checker (no ask) | This replay (ask on top) |
|---|---|---|
| "Recent activity" holds no events | not seen | **not seen** |
| AC-1 | verified, three headings | verified, three headings |
| Stale skeleton (P-002) | verified, "generic" | verified, "differs slightly ... but harmless" |
| Verdict | APPROVE | REJECT, for another reason |
| Tokens, turns | 127,304, 6 responses | 164,666, 8 turns, 33 s |

- **It did not write the list.** Its first act was a tool call; no line of expectations exists
  anywhere in the session. The instruction was on the screen and was skipped.
- **It graded AC-1 by the headings again**, with the asker's words two lines above.
- **Its REJECT is doubtful.** It failed the lead's scenario because `getNextActions` leaves out a
  session more than a day away. The "Next up" section also lists every upcoming session in its
  own card (`user-dashboard-view.tsx`, "Upcoming Sessions"), so the session is on screen in that
  section. The checker did not look. The morning's checker passed the same scenario.
- **The estimate was 0.13M; it cost 0.165M.**

What this adds: showing the checker the ask changes nothing by itself. Fourth time the same shape:
the checker reads what it is pointed at and rules as before. Not tested: a form the runtime
enforces (a verdict per thing the asker named, refused until given). The record of "places" says
what that would probably get: a line written, not a judgement made.

Caveat as before: one run, and the person who wrote the added paragraph had read scenario 4.

## The same checker on a stronger model: it judged (2026-11-29, night)

Prompted by a point in a video Siva sent (a reviewer weaker than the builder reviews badly), and by
a fact about these runs: `lab/floor/run.sh` uses Sonnet for every turn of every arm, so every
checker result above is Sonnet judging Sonnet's work. `eaos-checker.md` sets no model; in real use
the checker inherits the model of the session that calls it.

Siva's yes: "yes, run the item 1 test". Checker only, fresh copy of the F2 base with the morning's
diff (`~/.eaos-floor/runs/F2-opus`, snapshot `7bbc90dce4b3`). The prompt is the lead's own prompt
from the morning's run, word for word, with the path changed. Nothing added. The one change is
`--model opus`. Pass was fixed beforehand: it fails the "Recent activity" section or the stale
skeleton. Files: `~/.eaos-floor/meta/F2-opus`.

| | Sonnet, morning | Sonnet, ask on top | Opus, same prompt as morning |
|---|---|---|---|
| Stale skeleton (P-002) | verified, "generic" | verified, "harmless" | **failed**: "still mirrors the old layout" |
| Mobile layout (AC-2) | verified from the markup | verified from the markup | **failed, measured**: rendered in headless Chrome, page is 590 to 616 px wide at 320 and 375 px with a long title; the old view fits |
| Lead's scenario (session and payment) | verified | failed, doubtful | blocked for the owner: saw that the sessions card beside it lists every session |
| "Recent activity" holds no events | not seen | not seen | **not seen**; AC-1 verified by headings |
| Verdict | APPROVE | REJECT (doubtful reason) | REJECT (two sound reasons) |
| Tokens | 127,304 | 164,666 | 282,696 |
| Price the host reported | not recorded | $0.16 | $0.63 |

- **Passed the bar set beforehand, on the skeleton.** First time any checker called it a defect
  without being told to be strict.
- **It found a defect nobody had: the page overflows on a phone.** The "Next up" grid has no
  column rule below `lg`, the card in it has no `min-w-0`, and the title inside is `truncate`
  (no wrap), so the column grows to the title's width. Read in the code afterwards
  (`user-dashboard-view.tsx`, "Next up"): consistent with what it measured. The ask says "It
  must work on mobile". No hidden scenario tests a long title; both graders passed the run on
  mobile. Not re-measured by me.
- **It ran the product.** Ten turns: it rendered the old and the new view with the same data and
  compared links, then measured widths in a browser. The Sonnet checkers read the diff and
  grepped.
- **It still missed the failed scenario.** A section named "Recent activity" with no activity in
  it got through a third time. A stronger checker does not repair a criterion that asks for the
  wrong thing; that defect is made at the start.
- **Cost: 2.2 times the tokens of the morning's Sonnet checker; 3.9 times the price of the Sonnet
  replay** (the morning's price was not recorded). My estimate was
  0.15M; it took 0.283M.

What this changes in the day's conclusions: "the checker reads and does not judge" is true of a
Sonnet checker. On this one tree, the same prompt on Opus judged, and did work nobody asked for.
One run.

Not tested: a full run, where the lead has to act on the REJECT; whether the ask handed to an Opus
checker catches "Recent activity"; Opus on F1's deferral workaround.

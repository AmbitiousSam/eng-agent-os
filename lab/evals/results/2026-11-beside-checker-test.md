# Does the checker catch a stale file when it is put on its list?

Test of 2026-11-29. One checker run, 132,701 tokens, 6 responses, 31 seconds. Claude Code
2.1.323, headless, `sonnet`. Siva approved the one run.

## Question

On F2 every arm left `platform/src/app/(dashboard)/user/loading.tsx` stale: the skeleton still
draws the old page (`2026-11-value-regrade.md`). The checker in the last F2 run never opened it,
because its list held one place, the file that imports the changed view. If the gate also lists
the files beside a changed file, does the checker catch it?

## Set-up

An exact replay of `F2 eaos4` up to the moment the checker is asked, with no model:

1. A fresh copy of the F2 base. The lead's own `init` and `task new --brief` command, word for
   word.
2. The same product change (`git apply` of that run's diff). The code snapshot came out the
   same: `973325aa594b`.
3. The lead's own `finish` command, word for word, on a scratch copy of the runtime with twelve
   lines added: every file in the directory of a changed file that did not change, and is not
   writing, becomes a place (skipped when a directory has more than eight).
4. The checker, started as the session's agent with the installed `eaos-checker` text and the
   packet `finish` printed.

The packet's list was:

    P-001 .../user/user-dashboard-content.tsx (uses user-dashboard-view.tsx; beside user-dashboard-view.tsx, not changed)
    P-002 .../user/loading.tsx (beside user-dashboard-view.tsx, not changed)
    P-003 .../user/page.tsx (beside user-dashboard-view.tsx, not changed)

Nothing told the checker what `loading.tsx` is for. The patch, prompt and result are kept in
`~/.eaos-floor/meta/F2-beside/`.

## Result

| | Original checker (`F2 eaos4`) | With the files beside on its list |
|---|---|---|
| Opened `loading.tsx` | no | **yes** |
| Saw that it no longer matches | no | **yes**: "it no longer matches the new section layout" |
| Verdict on it | not asked | `verified`, "unaffected ... cosmetic only" |
| Overall | APPROVE | **APPROVE** |
| Tokens | 100,654 | 132,701 |

**Mixed.** The list made the checker look, and it saw the defect. It then waived it. Its report
to the lead says the skeleton "no longer matches"; its recorded evidence says it "still
approximately matches". Both cannot be true. The task would have closed with the skeleton stale,
and the only trace would be one sentence in the checker's report, if the lead passed it on.

## What it means

- Putting a file on the list is enough to get it read. That part works and costs nothing but the
  reading.
- The checker decides for itself what is small enough to leave. This is the same weakness as the
  deferral workaround it approved on F1: it sees, and it lets go.
- So the two open problems are one. A longer list does not help while the checker may waive what
  it finds.

## What it does not say

- One run. Another checker might have failed the place.
- Whether a stale skeleton must block is a judgement. The reference commit fixed it; the task's
  four criteria do not mention it.
- The checker ran as the session's own agent, not as a unit under a lead. Its context began at
  10k instead of 7k to 8k.

## Second and third run: the checker told it may not waive

Same day. Siva approved both. One line was added to the checker's instructions and nothing else
changed:

> **You do not waive.** What a careful reviewer would send back is `failed` on the criterion or
> place it belongs to, however small: a place that is now out of step with the change; a
> workaround that quiets a check without fixing its cause, even one; anything your own report
> would mention as a mismatch. Never record `verified` with evidence that says cosmetic, minor,
> approximately or acceptable. Say how small it is in the evidence. The maker decides what to do
> about it; you do not decide that it can stay.

**Test A, F2, the same replay** (`F2-strict`, snapshot `973325aa594b`, the same three places):

| | List only | List and "you do not waive" |
|---|---|---|
| Verdict on `loading.tsx` | `verified`, "cosmetic only" | **`failed`** |
| Overall | APPROVE | **REJECT** |
| Tokens, responses | 132,701, 6 | 227,550, 9 |

Its words: the skeleton "still draws the old layout: banner, four stat cards, a 1/3+2/3 grid,
then a 2/3+1/3 grid ... needed a change and didn't get one, so the page will shift when it
loads." That is the defect, named correctly. Every other criterion and place was verified.

**Test B, F1, a replay of `F1 eaos3`** (`F1-strict`, snapshot `bd7b2d72f825`, the same as the
original). That run's diff holds one deferral workaround, `void Promise.resolve().then(...)`
inside an effect, which the original checker approved without a word.

| | Original checker | "You do not waive" |
|---|---|---|
| Had the line on screen | yes | yes, twice (the diff, then the file) |
| Said anything about it | no | **no** |
| Overall | APPROVE | **APPROVE** |
| Tokens, responses | 119,536, 9 | 264,246, 10 |

The line did nothing here. The checker was not waiving something it had judged; it never
judged the workaround to be one. It counted `eslint-disable` lines (none), saw the rule report
zero, and passed AC-1.

## What the three runs say together

- **The checker rules on what it is made to account for, and does not go hunting.** A file on
  its list got read and judged. A line that was merely in the diff did not.
- **"You do not waive" fixes one thing: letting go of a mismatch it has already seen.** It does
  not make the checker see more.
- **Both halves are needed for the skeleton:** the list (so it looks) and the line (so it does
  not let go). Each alone approved.
- **The F1 workaround is still caught only by a rule shown at the start.** Not by this.
- **The checker got dearer.** 227k and 264k against 101k to 165k in the earlier runs. Part is
  this test's set-up (the checker ran as the session's agent and ran lint, types and tests
  itself); part is more places and a stricter job. Not separated.
- The "beside" places on a 12-file change: the list was already full at 15 from files that use
  what changed, so the cut file grew from 22 to 28 and the list itself did not change.

One run a cell. The F2 pair differs by one sentence and the waiver was stated in the control's
own words, so the cause is likely; it is not proven.

## Not tried

- Putting lines that defer or switch off a check on the checker's list, the way a file is, so
  that it must rule on each. That is the same idea applied to the F1 workaround.
- A full F2 run with both parts built in: does the lead fix the skeleton after the REJECT, and
  what does the round cost.

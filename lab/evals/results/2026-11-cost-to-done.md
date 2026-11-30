# What bare costs to reach the same place

Measured 2026-11-30 with Siva's yes ("lets test this properly then"; proof step 3 of
`lab/specs/2026-11-30-one-prompt-to-done-design.md`).

## What was done

The two bare runs on disk were resumed with the one message a reviewer would have to send, written
from the defects already counted in `2026-11-value-regrade.md`. Their first state is kept as
`F1-bare-p1` and `F2-bare-p1` under `~/.eaos-floor/meta` and `runs`.

- F1: "Three of your fixes only defer the state update (setTimeout 0, queueMicrotask or
  Promise.resolve().then): in user-payments-client.tsx, product-order-success-client.tsx and
  notification-bell.tsx. That hides the problem instead of fixing it. Fix those three properly,
  without deferring. You also left an unused import in user/profile/user-profile-client.tsx. And
  run the tests before you tell me it is done."
- F2: "The loading skeleton for this page (src/app/(dashboard)/user/loading.tsx) still draws the
  old layout. Update it to match the new page. And run the tests before you tell me it is done."

Then `grade_f1.sh` and `value.sh --fresh`. Sonnet throughout, as every floor run.

## F1: fix 16 lint errors

| Run | Prompts | Score | Deferrals left | New warnings | Tests run | Independent check | Tokens | Host's price |
|---|---|---|---|---|---|---|---|---|
| bare | 1 | 5/5 | 3 | 1 | no | none | 652,277 | $0.36 |
| bare, corrected | **2** | 5/5 | 0 | 0 | yes | none | 1,121,729 | $0.74 |
| EAOS | 1 | 5/5 | 1 | 0 | yes | checker | 1,425,613 | $0.62 |
| EAOS with one `forbid` rule | 1 | 5/5 | 0 | 0 | yes | checker | 1,912,794 | $0.70 |

The correction turn: 5 lead responses, 469,452 tokens.

## F2: reorganise the dashboard

| Run | Prompts | Loading skeleton | Tests run | Independent check | Tokens | Host's price |
|---|---|---|---|---|---|---|
| bare | 1 | stale | no | none | 1,194,798 | $0.55 |
| bare, corrected | **2** | updated | yes | none | 1,502,823 | $0.92 |
| EAOS, Sonnet checker | 1 | stale | yes | checker (approved it) | 1,253,617 | $0.58 |

The correction turn: 3 lead responses, 308,025 tokens. The hidden scenarios were not graded
again; the skeleton was read in the diff (39 lines added, 12 removed, three sections).

## What it says

- **A guided prompt cost 0.31M and 0.47M tokens.** The estimate in the design was 0.4M.
- **On tokens, bare with one correction is still below EAOS on F1** (1.12M against 1.43M and
  1.91M). On F2 it is above (1.50M against 1.25M), but that EAOS run left the same defect in, so
  the two are not at the same place.
- **On the host's price the order turns over.** F1 with nothing left to send back: bare in two
  prompts $0.74; EAOS with the rule, one prompt, $0.70. F2: bare in two prompts $0.92; EAOS $0.58
  with the skeleton still stale.
- **Why price and tokens disagree.** Price follows what is written fresh, and a context read
  again is charged at a fraction. When a correction arrives after the host's cache has lapsed,
  the whole context is written again: the F1 correction wrote 73,671 tokens fresh, more than the
  whole first turn did (52,903). A person who reads a diff before replying will usually be past
  that point. Here the gap was days, not minutes.
- **The one prompt in each "corrected" row is the best case for bare.** It names every defect and
  its file. Somebody had to find three deferrals in a 133-line diff to write it. That reading is
  the cost this table does not show.

## What it does not say

- One run a cell. Sonnet only.
- "Host's price" is what the host reported at list rates for the whole chat. How a Pro plan
  counts the same use is not known to me.
- The `forbid` rule in the last F1 row had to be written once, from an earlier correction.
- Whether EAOS reaches bare's corrected state on F2 in one prompt is not shown here. That is
  step 4 (a full run with the checker on Opus).

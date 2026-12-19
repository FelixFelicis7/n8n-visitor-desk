# Evaluation log

What was tested, what changed between runs, and why. Runs use the 30 labelled emails in [`evals/eval-dataset.csv`](../evals/eval-dataset.csv) on n8n Cloud 3.5.8, December 2026. The metrics are defined in the [README](../README.md#evaluation).

## Summary

| Run | Threshold | Chunk size / overlap | Category | Draft decision | End to end |
|---|---|---|---|---|---|
| 1 (baseline) | 0.35 | 800 / 120 | 29/30 | 27/30 | 26/30 |
| 2 | 0.30 | 800 / 120 | 29/30 | 27/30 | 26/30 |
| 3 | 0.30–0.35 | 400 / 0 | 27/30 | 27/30 | 27/30 |
| 4 (current) | **0.20** | **400 / 0** | 28/30 | **29/30** | **28/30** |

No run created a draft for any of the three questions the FAQ cannot answer.

## Run 1: baseline

Three answerable questions got no draft:

| Email | Status | Cause |
|---|---|---|
| `v05` Refund | `answered`, no draft | Classified as a complaint, so it goes to a person |
| `v07` Kids | `no_evidence` | Best similarity score below the threshold |
| `v15` Dog | `no_evidence` | Best similarity score below the threshold |

A fourth email got a draft that missed a required fact.

## Run 2: lower the threshold to 0.30

**Idea:** the threshold is slightly too strict.

**Result:** no change in the scores. `v07` and `v15` were still blocked. The hotel question (`n01`), which the FAQ cannot answer, now passed the threshold, and the model declined it.

## Run 3: smaller chunks

**Idea:** 800-character chunks merge several FAQ sections, which dilutes one-line rules such as "Children under 12 enter free". 400 characters is about one section per chunk.

**Result:** `v07` and `v15` were still blocked, so chunk size was not the main cause. End to end gained one email and category lost two. Differences this small can be run-to-run variation.

## Looking at the retrieved text

Instead of trying another setting, I opened the *Build context* output for the two failing emails:

| Email | Top score | Where the answer was |
|---|---|---|
| `v07` Kids | 0.229 | Second chunk. The first was about exhibitor insurance and invoices |
| `v15` Dog | 0.29 | First chunk |

Retrieval had found the right text both times. The threshold was stopping the model from reading it.

## Run 4: threshold 0.20

**Result:** `v07` and `v15` are both answered correctly, and the three unanswerable questions are still declined by the model.

## What I learned

- **A similarity score is not a measure of answerability.** An unanswerable question scored higher than two answerable ones. The threshold now removes only clearly unrelated questions, and the model's `answerable` flag makes the real decision.
- **Look at the retrieved text before tuning.** It showed the cause at once, after two changes based on guesses had not fixed it.

## Known limits

- `v05` is still classified as a complaint. This is left as it is: a person handling a refund is a safe outcome.
- One draft still misses a required fact.
- Classification varies between runs with the same classifier settings (27 to 29 of 30).
- The settings were tuned on the same 30 emails they are scored on, so the final scores are optimistic. New, unseen emails would give a fairer number.

## Manual checks

| Check | Result |
|---|---|
| Chat: "What time do the halls open?" | Answered from the FAQ |
| Chat: "Which hotel do you recommend?" | Declined, with a hand-off message |
| Email: opening hours | `draft_ready` |
| Email: complaint about waiting time | `needs_human` |
| Email: sales offer | `ignored` |

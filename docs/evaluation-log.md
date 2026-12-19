# Evaluation log

What was tested, what changed between runs, and why. Runs use the 30 labelled emails in [`evals/eval-dataset.csv`](../evals/eval-dataset.csv) on n8n Cloud 3.5.8, December 2026. The metrics are defined in the [README](../README.md#evaluation).

## Summary

| Run | Threshold | Chunk size / overlap | Category | Draft decision | End to end | Per-email results |
|---|---|---|---|---|---|---|
| 1 (baseline) | 0.35 | 800 / 120 | 29/30 | 27/30 | 26/30 | [CSV](../evals/results-run1.csv) |
| 2 | 0.30 | 800 / 120 | 29/30 | 27/30 | 26/30 | [CSV](../evals/results-run2.csv) |
| 3 | 0.35 | 400 / 0 | 27/30 | 27/30 | 27/30 | [CSV](../evals/results-run3.csv) |
| 4 (current) | **0.20** | **400 / 0** | 28/30 | **29/30** | **28/30** | [CSV](../evals/results-run4.csv) |

No run created a draft for any of the three questions the FAQ cannot answer.

## Run 1: baseline

Three answerable questions got no draft:

| Email | Status | Cause |
|---|---|---|
| `v05` Refund | `answered`, no draft | Classified as a complaint, so it goes to a person |
| `v07` Kids | `no_evidence` | Best similarity score below the threshold |
| `v15` Dog | `no_evidence` | Best similarity score below the threshold |

A fourth email, `v08` (wheelchair), got a draft that said to reserve a wheelchair by email but left out the address.

## Run 2: lower the threshold to 0.30

**Idea:** the threshold is slightly too strict.

**Result:** no change in the scores. `v07` and `v15` were still blocked. The hotel question (`n01`), which the FAQ cannot answer, now passed the threshold, and the model declined it.

## Run 3: smaller chunks

**Change:** threshold back to 0.35, chunks from 800 to 400 characters.

**Idea:** 800-character chunks merge several FAQ sections, which dilutes one-line rules such as "Children under 12 enter free". 400 characters is about one section per chunk.

**Result:** `v07` and `v15` were still blocked, so chunk size was not the main cause. End to end gained one email (`v08` included the address this time) and category lost two (`n02`, `n03`). Differences this small can be run-to-run variation.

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
- `v08` left out the email address in three of four runs. The address is in the FAQ, so this is a wording issue in the answer, not in retrieval.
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

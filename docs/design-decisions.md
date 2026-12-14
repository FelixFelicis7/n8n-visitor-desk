# Design decisions

Why the workflows are built the way they are, and what each choice costs.

## 1. One answer pipeline, shared by every entry point

**Decision.** Answering from the FAQ lives in one sub-workflow, `20 · Answer question`. Chat (30), email (40) and evaluation (90) call it with an Execute Workflow node; classification lives in `21 · Classify inquiry` the same way.

**Why.** The first version had two separate agents answering from the same index with different prompts. A fix in one did not reach the other, and neither could be tested without sending real email. With one sub-workflow, the evaluation exercises exactly the logic production runs.

**Cost.** Sub-workflows are referenced by workflow id, so they must be imported with their ids intact (the CLI import does this; the UI import does not, see [setup](setup.md#option-b-import-through-the-n8n-ui)).

## 2. Retrieval is a fixed step, not an agent tool

**Decision.** `20` always queries Pinecone first, then calls the model with the retrieved chunks. The original version gave an AI Agent a "search the FAQ" tool and let it decide whether to use it.

**Why.** An agent can skip the tool and answer from general knowledge, which for an events organiser means inventing ticket prices or opening times. A fixed retrieve-then-generate step makes grounding a property of the workflow rather than of the model's behaviour on a given day. It is also one model call instead of two or three, so it is cheaper and faster.

**Cost.** No multi-step reasoning, for example looking up two FAQ sections for a combined question. For a FAQ desk that trade is worth it.

## 3. Two guardrails before an answer

**Decision.**
- *Retrieval gate.* If the best chunk's cosine similarity is below `MIN_SCORE` (0.35, in the *Build context* Code node), the workflow returns `no_evidence` and does not call the model.
- *Model abstention.* The structured output schema requires `answerable: boolean`, and the prompt tells the model to return false rather than guess.

**Why.** The gate catches questions the FAQ is not about at all (hotel recommendations, exhibitor lists). The abstention catches questions that retrieve a related chunk that still does not contain the answer (drones in the hall retrieves the safety rules, which do not mention drones).

**Cost.** Both thresholds trade coverage for safety. 0.35 is a starting value for `text-embedding-3-small`, to be tuned with `90 · Evaluation`: raise it if the evaluation shows wrong drafts, lower it if it shows refusals of answerable questions.

## 4. A person sends every email

**Decision.** `40 · Email triage` creates a Gmail draft in the original thread and labels it `draft-ready`. It never sends.

**Why.** A wrong automated reply to a paying visitor or exhibitor costs more than the minutes saved. Drafting still removes most of the work: the reviewer reads, edits if needed and clicks send. Once the evaluation and the `inquiry_log` show that drafts for a category are reliably correct, auto-sending that category is a small change.

**Cost.** Replies are only as fast as the reviewer.

## 5. Classification with an LLM chain and a JSON schema

**Decision.** `21` uses a Basic LLM Chain with a structured output parser (category enum, confidence, language, summary) at temperature 0, instead of n8n's Text Classifier node.

**Why.** The Text Classifier routes items to outputs but does not return a confidence that the workflow can act on, and its result is harder to score in an evaluation. A single schema-bound call gives a value that the Switch node can threshold (`confidence ≥ 0.7`) and that `90` can compare with the label. `complaint_or_urgent` is defined to win over the question categories, so an angry question about a refund is escalated rather than answered.

**Cost.** The confidence is the model's self-report, not a calibrated probability. It is useful for routing ambiguous mail to a person, not as a statistic.

## 6. Rebuild the whole namespace on any change

**Decision.** `10 · KB ingest` watches the Drive folder for any change, lists every supported file, and inserts all of them into the `faq` namespace with `clearNamespace` on.

**Why.** The original version only ingested newly created files, so an edited FAQ kept its old chunks and a deleted file stayed searchable. Pinecone's n8n node cannot delete vectors by source file, and for a corpus of a few dozen pages a full rebuild takes seconds.

**Pitfall found while building this.** The Pinecone node clears the namespace **once per embedding batch**, not once per run (default batch size 200 chunks). With more than one batch, each batch would wipe the previous one. *Embedding batch size* is therefore set to 1,000, which caps the corpus at 1,000 chunks. Past that, the next step is a blue/green swap: write to a new namespace, then point `20` at it.

## 7. Sub-workflows are called once per item

**Decision.** Every Execute Workflow node that calls `20` or `21` uses *Run once for each item*.

**Why.** Found in testing: with the default *Run once with all items*, several emails arriving in one poll reach `20` together, and the *Build context* step merges all of their retrieved chunks into one context, returning one answer for all of them. Calling per item keeps each question's retrieval and answer separate, and keeps the sub-workflow simple to reason about.

## 8. Sub-workflows must be published (n8n 2.x)

In n8n 2.x an Execute Workflow node runs the **published** version of the called workflow. A freshly imported, unpublished sub-workflow fails with *Workflow is not active and cannot be executed*, and edits to a sub-workflow do not reach callers until it is published again. `make import` publishes `20` and `21` after every import.

## 9. Side effects live in the callers

`20` and `21` only compute and return. Gmail drafts, labels and the `inquiry_log` row are written by `40`; the chat reply by `30`. This keeps the sub-workflows safe to call from the evaluation, which must not send email or write production logs.

## 10. Configuration and secrets

- API keys are stored as n8n credentials (encrypted with `N8N_ENCRYPTION_KEY`), never in node parameters. The original LinkedIn workflow had a Tavily key in an HTTP header; it now uses a Header Auth credential.
- Account-specific ids (credential ids, sheet id, Drive folder, Gmail label ids) are `__VD_*__` placeholders, filled from `.env` by `scripts/render_workflows.py` into the git-ignored `build/` folder.
- CI fails on anything that looks like an API key, a personal email address or a real credential id.

## 11. Observability

- `inquiry_log` (one row per email): what was asked, how it was routed, how strong the evidence was, which sources were used.
- `kb_runs` (one row per ingest): files and chunk counts, to spot a failed or partial rebuild.
- `errors` plus an email (one row per failed production run), from `00 · Error handler`, which every other workflow names as its error workflow.
- n8n's own execution history for step-level debugging.

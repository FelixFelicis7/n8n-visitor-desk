# Design decisions

Why the workflows are built the way they are, and what each choice costs.

## 1. One canvas with three triggers

**Decision.** Email, chat and evaluation live in one workflow, `visitor-desk.json`. Each has its own trigger; n8n runs only the branch whose trigger fired. They share the classification and answer nodes directly.

**Why.** An earlier version split this into seven workflows with shared sub-workflows. That needed workflow ids kept in sync, sub-workflows republished after every change, and the confidence threshold written in two places. For a project this size, one canvas is easier to read, demo and change, and the threshold now lives in one node.

**Cost.** Publishing turns on email and chat together. The canvas has 40 nodes, so it is divided into numbered zones with sticky notes.

## 2. Ingest is its own workflow

`kb-ingest.json` clears and rebuilds the Pinecone namespace, on its own trigger (a change in the Drive folder). Keeping it separate means editing or testing the answer flow can never wipe the index, and a rebuild never runs in the middle of answering an email.

## 3. Retrieval is a fixed step, not an agent tool

**Decision.** Every question is searched in Pinecone first, then the model is called with the retrieved chunks. The first version gave an AI Agent a "search the FAQ" tool and let it decide whether to use it.

**Why.** An agent can skip the tool and answer from general knowledge, which for an events organiser means inventing ticket prices or opening times. A fixed search-then-answer step makes grounding a property of the workflow. It is also one model call instead of several.

**Cost.** No multi-step lookups for combined questions. For an FAQ desk that is an acceptable trade.

## 4. Two guardrails before an answer

- **Retrieval gate.** If the best chunk's cosine similarity is below `MIN_SCORE` (0.20, in *Build context*), the model is not called.
- **Model abstention.** The output schema requires `answerable: boolean`; the prompt tells the model to return false rather than guess.

The gate started at 0.35. The evaluation showed that similarity score alone does not separate answerable from unanswerable questions: "Do I need to pay for my 8 year old daughter?" scored 0.229 even though the right FAQ section was retrieved, while the hotel question, which the FAQ cannot answer, scored above 0.30. The gate is now 0.20 and only removes clearly unrelated questions. Abstention does most of the work: the model declined all three unanswerable questions in the evaluation (hotel, exhibitor list, drones).

## 5. A person sends every email

The workflow creates a Gmail draft in the original thread and labels the email. It never sends. A wrong reply to a visitor or exhibitor costs more than the minutes saved, and drafting already removes most of the work. Once the evaluation and `inquiry_log` show a category is reliably right, auto-sending it is a small change.

## 6. Label first, then log

Each email gets its Gmail labels before its row is written to `inquiry_log`. If the sheet write fails, the email still shows in Gmail as processed and routed, and the failed run is visible in Executions (and in the error handler, if used). The reverse order would leave a draft with no label and no log row.

## 7. Evaluation runs on the production canvas

The evaluation trigger feeds the same classification and answer nodes as real email. An **Evaluating?** node (n8n's *Check if evaluating*) sends evaluation rows straight to scoring, past every Gmail and Sheets node, so running the 30 cases creates no drafts and no log rows.

## 8. One question at a time, even in a batch

Found in testing: when several emails arrive in one Gmail poll, Pinecone returns all their chunks in one list. *Build context* traces every chunk back to its question with `itemMatching()` and builds one context per question, so each email is answered only from its own chunks. Without this, answers and drafts were mixed between emails.

## 9. Rebuild the whole namespace on any change

The first version only ingested new files, so edited FAQ files kept old chunks and deleted ones stayed searchable. The Pinecone node cannot delete by source file, and a small FAQ rebuilds in seconds, so every change rebuilds everything.

**Pitfall.** The Pinecone node clears the namespace once per embedding batch, not once per run. With the default batch of 200 chunks, a larger FAQ would wipe itself batch by batch. The batch size is set to 1,000, which caps the FAQ at 1,000 chunks; past that, write to a new namespace and switch over.

## 10. Classification with a JSON schema

One LLM call at temperature 0 returns category, confidence, language and summary, instead of n8n's Text Classifier node, which routes but returns no confidence to act on and is harder to score. `complaint_or_urgent` wins over the question categories, so an angry question about a refund goes to a person.

## 11. Secrets stay in n8n

API keys live in n8n credentials, never in node parameters. The exports in this repo carry no credentials or account ids; resources are picked from dropdowns after import. CI fails on anything that looks like an API key or a personal email address.

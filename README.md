# Visitor Desk: AI Workflow Automation on n8n

[![validate](https://github.com/FelixFelicis7/n8n-visitor-desk/actions/workflows/validate.yml/badge.svg)](https://github.com/FelixFelicis7/n8n-visitor-desk/actions/workflows/validate.yml)

An n8n workflow that answers visitor and exhibitor questions for an events organiser from its own FAQ, over email and chat. Every answer is grounded in retrieved FAQ text, questions the FAQ cannot answer go to a person, and email replies are saved as drafts for a human to send.

Quayline Fairs is a fictional trade-fair organiser used for the demo. The FAQ content in [`knowledge-base/`](knowledge-base/) is invented.

## Demo

https://github.com/user-attachments/assets/f97a6ace-b2b6-47c5-b801-6ee3dc4e594c

The whole workflow on one canvas (click to enlarge):

[![Visitor Desk workflow in n8n, from email, chat and evaluation triggers on the left to drafts, chat replies and scoring on the right](docs/canvas.png)](docs/canvas.png)

The shared answer step, used by email, chat and evaluation:

[![Answer step: search the FAQ, check the evidence, then write an answer or decline](docs/canvas-answer.png)](docs/canvas-answer.png)

## Overview

An events organiser's visitor desk answers the same questions again and again: opening hours, tickets, parking, accessibility, exhibitor badges, build-up times. The answers already exist in an FAQ, but the inbox also receives complaints, urgent safety issues, sales pitches and questions the FAQ does not cover.

This project automates the routine part and routes the rest:

- **Email**: classify each inbound email, draft a reply from the FAQ when it can be answered, and label everything else for a person
- **Chat**: answer the same questions in a chat, with a hand-off message when the FAQ has no answer
- **Evaluation**: score classification and answers on 30 labelled emails before any prompt, model or threshold change goes live
- **Knowledge base**: keep a Pinecone index in sync with the FAQ files in a Google Drive folder

## How it works

Two workflows. Everything that answers questions is on one canvas, with three triggers; n8n runs only the branch whose trigger fired.

```mermaid
flowchart LR
    subgraph VD["visitor-desk.json (one canvas)"]
        GT["Gmail trigger"] --> CL["Classify"]
        ET["Evaluation trigger"] --> CL
        CL --> EV{"Evaluating?"}
        EV -->|no| RT{"Route"}
        RT -->|question| ANS
        RT -->|complaint, unsure| LOG
        RT -->|other| LOG
        EV -->|yes| ANS
        CT["Chat trigger"] --> ANS
        ANS["Search FAQ → enough evidence? → write answer"] --> RV{"Reply via"}
        RV -->|email| DR["Gmail draft"] --> LOG["Label, then log to Sheet"]
        RV -->|chat| CR["Chat reply"]
        RV -->|eval| SC["Score"]
    end
    subgraph KB["kb-ingest.json"]
        DT["Drive folder changed"] --> PI["Chunk → rebuild Pinecone"]
    end
    PI -.-> ANS
```

| Workflow | Nodes | Triggers | What it does |
|---|---|---|---|
| [`visitor-desk.json`](workflows/visitor-desk.json) | 40 | Gmail, chat, evaluation | Classifies email, answers from the FAQ, drafts replies, labels and logs; answers chat; scores the evaluation set |
| [`kb-ingest.json`](workflows/kb-ingest.json) | 11 | Drive folder change, manual | Rebuilds the `faq` namespace in Pinecone from every file in the folder |
| [`error-handler.json`](workflows/error-handler.json) | 4 | Any workflow fails | Optional. Logs the failure and emails a link to the execution |

The canvas is divided into numbered zones with sticky notes (① Email in → ⑦ Evaluation), so the flow reads left to right.

## How a question is answered

Email, chat and evaluation all pass through the same nodes in zone ④:

```
question ─► 4 closest FAQ chunks ─► best score ≥ 0.20? ──no──► no answer (model not called)
                                             │
                                            yes
                                             ▼
                       model answers from those chunks only and returns
                       { answerable, answer, sources_used } ──► answered / abstained
```

Two guardrails sit in front of every answer:

1. **Retrieval gate.** If the closest FAQ chunk is not similar enough to the question, the model is never called. This filters out clearly unrelated questions.
2. **Model abstention.** The output schema requires an `answerable` flag, and the prompt tells the model to set it to false rather than guess prices, times or policies. This stops confident answers to questions like "which hotel do you recommend?".

Answers carry the names of the source files, which the chat shows and the email log records.

## Email routing

| Route | When | Gmail labels | Draft |
|---|---|---|---|
| `draft_ready` | Visitor or exhibitor question, classifier confidence ≥ 0.7, and the FAQ answers it | processed, draft-ready | Yes, in the same thread |
| `needs_human` | Complaint or urgent; confidence below 0.7; or the FAQ does not answer it | processed, needs-human | No |
| `ignored` | Sales pitch, newsletter, personal mail | processed | No |

Nothing is sent automatically. A person reviews each draft in Gmail and sends it. Each email is labelled first and then logged to the `inquiry_log` tab, so a failed write to the sheet never leaves an email unlabelled.

## Evaluation

[`evals/eval-dataset.csv`](evals/eval-dataset.csv) holds 30 labelled emails: 15 visitor questions, 7 exhibitor questions, 3 questions the FAQ cannot answer, 2 complaints and 3 unrelated emails. Each row has the expected category, whether a draft should be created, and the facts a correct answer must mention.

The evaluation trigger sits on the same canvas, so it tests exactly the nodes production uses. An **Evaluating?** check sends evaluation rows past every Gmail and Sheets step, then each row is scored:

| Metric | Meaning |
|---|---|
| `category_correct` | The classifier picked the expected category |
| `draft_decision_correct` | A draft would be created exactly when one is expected |
| `end_to_end_correct` | A draft is created *and* contains every required fact; or no draft when none is expected |

**Results** (30 emails):

| Metric | First run | After tuning |
|---|---|---|
| `category_correct` | 96.7% (29/30) | 93.3% (28/30) |
| `draft_decision_correct` | 90.0% (27/30) | 96.7% (29/30) |
| `end_to_end_correct` | 86.7% (26/30) | 93.3% (28/30) |
| Retrieval threshold | 0.35 | 0.20 |
| Chunk size / overlap | 800 / 120 | 400 / 0 |

- **What was wrong:** two answerable questions (children's tickets, dogs) were blocked by the retrieval threshold although the right FAQ section had been retrieved. Lowering the threshold fixed both.
- **Safety held:** none of the 8 emails that should not get a draft received one, before or after tuning.
- **Still wrong:** a refund question is classified as a complaint and goes to a person, and the wheelchair reply says to reserve by email but leaves out the address.
- **Limits:** the settings were tuned on these same 30 emails, so the second column is optimistic. Classification does not depend on either setting; its change is run-to-run variation in the model.

Every run, including the changes that did not help, is in [`docs/evaluation-log.md`](docs/evaluation-log.md).

## Design decisions

Reasoning and trade-offs are in [`docs/design-decisions.md`](docs/design-decisions.md).

- **One canvas, three triggers.** Email, chat and evaluation share the classification and answer nodes without sub-workflows, so there are no workflow ids to keep in sync and the 0.7 threshold lives in one place.
- **Ingest stays separate.** It clears and rebuilds the index on its own schedule; keeping it apart means a change to the answer flow can never wipe the index.
- **Retrieval is a fixed step, not an agent tool.** An agent may skip the lookup and answer from memory; a fixed search-then-answer step cannot.
- **A person sends every email.** The model drafts; the desk reviews and sends.
- **One question at a time, even in a batch.** When several emails arrive in one poll, each answer is built only from that email's own chunks.

## Try it yourself

Import the two JSON files into n8n (**Create workflow → ⋯ → Import from File**), connect your accounts, and pick your sheet, Pinecone index, Drive folder and Gmail labels from the dropdowns. Step-by-step instructions are in [`docs/setup.md`](docs/setup.md).

## CI

[`scripts/check_workflows.py`](scripts/check_workflows.py) runs on every push and pull request ([`.github/workflows/validate.yml`](.github/workflows/validate.yml)). It checks that each export is valid and fully connected, is committed inactive, and contains no API key or personal email address. The first version of this project had an API key committed in a workflow; this check exists so that cannot happen again.

## Repository structure

```
workflows/
├── visitor-desk.json     email, chat and evaluation on one canvas
├── kb-ingest.json        Drive folder → Pinecone
└── error-handler.json    optional failure alerts
knowledge-base/           sample FAQ files to upload to the Drive folder
evals/
├── eval-dataset.csv      30 labelled emails
└── results-run1..4.csv   answers and status per email, for each run
scripts/check_workflows.py
docs/
├── canvas*.png           screenshots used in this README
├── setup.md              accounts, sheet tabs, import and first run
├── design-decisions.md   why it is built this way
└── evaluation-log.md     what was tested and changed, run by run
```

## Related project

[Humanoid Robotics Market Intelligence Pipeline](https://github.com/FelixFelicis7/Humanoid-Robotics-Market-Intelligence-Pipeline) is a RAG system I built in code on Databricks. The two solve different problems:

| | Market intelligence pipeline | Visitor Desk (this repo) |
|---|---|---|
| Purpose | Analysts research an industry from news and filings | Front-line staff answer routine visitor questions |
| Where RAG sits | A query tool on top of a data platform, next to Genie Text-to-SQL | One step inside an operational email and chat process |
| Data | Multilingual articles through a Bronze → Silver → Gold medallion pipeline | A small FAQ maintained by business users in Google Drive |
| Built with | Python, SQL, dbt, Databricks Vector Search, FastAPI, Streamlit | n8n nodes, small JavaScript steps, Pinecone, Gmail, Google Sheets |
| Controlling wrong answers | Sentence-level citations checked in code; partial answers and refusals | Evidence threshold and abstention; outbound replies are drafts for a person |
| Evaluation | 34 questions, retrieval and generation scored separately | 30 labelled emails, classification and routing scored end to end |
| Delivery | CI and CD to Databricks with Asset Bundles | CI only; no deployment target |

The first shows how a retrieval system is built from the data layer up. This one shows how the same idea is put into a business process with routing, human review and failure handling, on a low-code platform.

## Known limitations

- **Publishing turns on email and chat together.** They share one workflow. To demo chat alone, use **Open chat** in the editor without publishing.
- **Chat is editor-only.** The chat trigger is not public. Putting it on a website needs the trigger set to public, with authentication and allowed origins.
- **Index size.** The rebuild clears the namespace once per embedding batch, so the FAQ must stay under 1,000 chunks. A larger corpus needs a blue/green namespace swap.
- **Personal data.** `inquiry_log` stores sender addresses and summaries; a production setup needs a retention period and access control on the sheet.
- **Chat has no memory.** Each message is answered on its own.

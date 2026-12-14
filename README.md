# Visitor Desk: AI Workflow Automation on n8n

[![validate](https://github.com/FelixFelicis7/Workflow_Automation/actions/workflows/validate.yml/badge.svg)](https://github.com/FelixFelicis7/Workflow_Automation/actions/workflows/validate.yml)

A set of n8n workflows that answer visitor and exhibitor questions for an events organiser from its own FAQ, over email and chat. Every answer is grounded in retrieved FAQ text, low-evidence questions go to a person, and email replies are saved as drafts for a human to approve.

Quayline Fairs is a fictional trade-fair organiser used for the demo. The FAQ content in [`knowledge-base/`](knowledge-base/) is invented.

## Overview

An events organiser's visitor desk answers the same questions again and again: opening hours, tickets, parking, accessibility, exhibitor badges, build-up times. The answers already exist in an FAQ, but the inbox also receives complaints, urgent safety issues, sales pitches and questions the FAQ does not cover.

This project automates the routine part and routes the rest:

- **Email triage**: classify each inbound email, draft a reply from the FAQ when it can be answered, and label everything else for a person
- **Chat assistant**: answer the same questions on a hosted chat page, with a hand-off message when the FAQ has no answer
- **Knowledge base**: keep a Pinecone index in sync with the FAQ files in a Google Drive folder
- **Evaluation**: score the classifier and the answer pipeline on 30 labelled cases before any prompt, model or threshold change goes live

A separate content workflow drafts LinkedIn posts from web research. It shares the project's infrastructure but not the Q&A logic.

## Architecture

```mermaid
flowchart TB
    subgraph entry["Entry points"]
        E["40 · Email triage<br/><i>Gmail trigger</i>"]
        C["30 · Chat assistant<br/><i>hosted chat page</i>"]
        V["90 · Evaluation<br/><i>labelled dataset</i>"]
    end
    subgraph shared["Shared sub-workflows"]
        CL["21 · Classify inquiry"]
        AN["20 · Answer question"]
    end
    I["10 · KB ingest<br/><i>Drive folder changes</i>"] --> P[("Pinecone<br/>namespace: faq")]
    E --> CL
    E --> AN
    C --> AN
    V --> CL
    V --> AN
    AN --> P

    L["50 · LinkedIn post drafts<br/><i>weekly, independent</i>"]
    X["00 · Error handler<br/><i>error workflow for all others</i>"]
```

| # | Workflow | Trigger | What it does |
|---|---|---|---|
| 00 | [Error handler](workflows/00-error-handler.json) | Any workflow fails | Logs the failure to the `errors` tab and emails the ops address with a link to the execution |
| 10 | [KB ingest](workflows/10-kb-ingest.json) | Drive folder changes, or manual | Rebuilds the `faq` namespace from every file in the folder, with source metadata on each chunk |
| 20 | [Answer question](workflows/20-kb-answer-question.json) | Called by 30, 40, 90 | Retrieves FAQ chunks, refuses below an evidence threshold, answers with a schema and cites sources |
| 21 | [Classify inquiry](workflows/21-classify-inquiry.json) | Called by 40, 90 | Returns category, confidence, language and a one-line summary |
| 30 | [Chat assistant](workflows/30-chat-assistant.json) | Hosted chat message | Answers through 20, or hands off to email |
| 40 | [Email triage](workflows/40-email-triage.json) | New Gmail message | Classifies, drafts or escalates, labels the email and logs one row to `inquiry_log` |
| 50 | [LinkedIn post drafts](workflows/50-linkedin-post-drafts.json) | Mondays 07:00, or manual | Researches the next topic with Tavily and writes a sourced draft for review |
| 90 | [Evaluation](workflows/90-evaluation.json) | n8n Evaluations tab | Runs the labelled cases through 21 and 20 and records three metrics |

## How a question is answered

[`20 · Answer question`](workflows/20-kb-answer-question.json) is the only place where the project answers from the FAQ. All three entry points call it, so a prompt or threshold change is evaluated once and applies everywhere.

```
question ─► retrieve top 4 chunks ─► best score ≥ 0.35? ──no──► no_evidence (model not called)
                                              │
                                             yes
                                              ▼
                        LLM answers from the chunks only, returns
                        { answerable, answer, sources_used } ──► answered / abstained
```

Two guardrails sit in front of every answer:

1. **Retrieval gate.** If the closest FAQ chunk is not similar enough to the question, the model is never called. This stops confident answers to questions like "which hotel do you recommend?".
2. **Model abstention.** The output schema requires an `answerable` flag, and the prompt tells the model to set it to false rather than guess prices, times or policies.

Answers carry the source file names, which the chat shows to the visitor and the email flow logs for the reviewer.

## Email triage routing

| Route | When | Gmail labels | Draft |
|---|---|---|---|
| `draft_ready` | Visitor or exhibitor question, classifier confidence ≥ 0.7, and 20 returns `answered` | processed, draft-ready | Yes, in the same thread |
| `needs_human` | Complaint or urgent; low confidence; or 20 returns `abstained` / `no_evidence` | processed, needs-human | No |
| `ignored` | Sales pitch, newsletter, personal mail | processed | No |

Nothing is sent automatically. A person reviews each draft in Gmail and sends it. Every email gets one row in the `inquiry_log` tab with category, confidence, route, evidence score and sources, which is the audit trail and the data for a weekly review of what the desk is asked.

## Evaluation

[`evals/eval-dataset.csv`](evals/eval-dataset.csv) holds 30 labelled emails: 15 visitor questions, 7 exhibitor questions, 3 questions the FAQ cannot answer, 2 complaints and 3 unrelated emails. Each row has the expected category, whether a draft should be created, and the facts a correct answer must mention.

[`90 · Evaluation`](workflows/90-evaluation.json) runs every row through the same sub-workflows production uses and records, per run:

| Metric | Meaning |
|---|---|
| `category_correct` | The classifier picked the expected category |
| `draft_decision_correct` | The email flow would create a draft exactly when one is expected |
| `end_to_end_correct` | A draft is created *and* contains every required fact; or no draft when none is expected |

The 0.35 retrieval threshold and the 0.7 classifier threshold are starting values; they are meant to be tuned against this set. **Results:** pending the first run with live credentials.

## Design decisions

Short version; the reasoning and trade-offs are in [`docs/design-decisions.md`](docs/design-decisions.md).

- **One answer pipeline, called from everywhere.** Chat, email and evaluation call the same sub-workflow, so what is evaluated is what runs.
- **Retrieval is a fixed step, not an agent tool.** An agent may skip the lookup and answer from memory; a fixed retrieve-then-answer step cannot.
- **Human in the loop for outbound email.** The model drafts, a person sends.
- **Classification with a JSON schema.** One LLM call returns category, confidence and language, which the evaluation can score directly.
- **Full rebuild of the index on any folder change.** Edited and deleted FAQ files never leave stale chunks behind.
- **No ids or secrets in the repo.** Account-specific ids are `__VD_*__` placeholders filled from `.env`; API keys live in n8n's encrypted credential store.

## Getting started

Full instructions, including importing through the n8n UI instead of Docker, are in [`docs/setup.md`](docs/setup.md).

```bash
cp .env.example .env        # set N8N_ENCRYPTION_KEY
make up                     # n8n on http://localhost:5678
# create the six credentials in n8n, then fill their ids and resource ids into .env
make import                 # validate, render, import all workflows, publish sub-workflows
```

Then upload the two files in [`knowledge-base/`](knowledge-base/) to the Drive folder and run `10 · KB ingest` once.

## CI

[`.github/workflows/validate.yml`](.github/workflows/validate.yml) runs on every push and pull request:

- [`scripts/validate_workflows.py`](scripts/validate_workflows.py) checks that every export is valid, every connection points at a real node, every sub-workflow call resolves to a workflow in the repo, every workflow reports to the error handler, and that no API key, personal email address or real credential id is committed
- the render step is run with dummy values, so every placeholder in the workflows is guaranteed to be documented in `.env.example`

There is no CD step: the project has no shared n8n instance to deploy to. With one, CD would import and publish the rendered workflows through the n8n API after each merge to `main`.

## Repository structure

```
.github/workflows/   validate.yml (CI on push and pull request)
workflows/           n8n exports, one file per workflow, with __VD_*__ placeholders
knowledge-base/      sample FAQ files to upload to the Drive folder
evals/               labelled evaluation dataset
scripts/
├── validate_workflows.py   static checks, also run in CI
└── render_workflows.py     fills .env values into build/workflows/
docs/
├── setup.md                accounts, sheet tabs, credentials, import options
└── design-decisions.md     why the workflows are built this way
docker-compose.yml   n8n 2.50.11, pinned to the version the workflows were tested on
Makefile             validate, render, up, import, down
.env.example         every setting the workflows need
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

## Roadmap / known limitations

- **Evaluation results are pending** the first run with live OpenAI and Pinecone credentials.
- **Index size.** The full rebuild clears the namespace once per embedding batch, so the corpus must stay under 1,000 chunks. A larger corpus needs a blue/green namespace swap. See [`docs/design-decisions.md`](docs/design-decisions.md#6-rebuild-the-whole-namespace-on-any-change).
- **Personal data.** `inquiry_log` stores sender addresses and summaries. A production setup needs a retention period and access control on the sheet.
- **Chat has no memory.** Each message is answered on its own; follow-up questions that rely on earlier turns are not resolved.
- **English prompts.** The model replies in the question's language, but the evaluation set is English only.

The first, tutorial-based versions of these workflows are in the git history before this rewrite.

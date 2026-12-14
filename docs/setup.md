# Setup

The workflows were built and tested on **n8n 2.50.11**. Older 1.x versions do not have some of the node versions used here.

## 1. Accounts and resources

| Service | What to create |
|---|---|
| OpenAI | An API key. Models used: `gpt-4.1-mini`, `text-embedding-3-small` |
| Pinecone | A serverless index, **1536 dimensions, cosine** metric (for example `visitor-desk`) |
| Tavily | An API key (only for `50 · LinkedIn post drafts`) |
| Google Drive | A folder for the FAQ files. Upload the two files from [`knowledge-base/`](../knowledge-base/) |
| Gmail | The inbox the desk monitors, with three labels: `visitor-desk-processed`, `visitor-desk-draft-ready`, `visitor-desk-needs-human` |
| Google Sheets | One spreadsheet with the five tabs below |

### Spreadsheet tabs

Create each tab with exactly these headers in row 1:

| Tab | Headers |
|---|---|
| `inquiry_log` | `received_at` `message_id` `from_address` `subject` `category` `classifier_confidence` `language` `summary` `route` `answer_status` `top_score` `sources` `draft_id` `processed_at` |
| `content_calendar` | `Topic` `Status` `Draft` `Sources` `Drafted at` `Notes` |
| `eval_dataset` | import [`evals/eval-dataset.csv`](../evals/eval-dataset.csv) (File → Import → Insert new sheet), then rename the tab |
| `kb_runs` | `run_at` `files` `chunks` `file_names` |
| `errors` | `occurred_at` `workflow_name` `failed_node` `error_message` `execution_url` `mode` |

Add a few topics to `content_calendar` with `Status` set to `To Do`.

## 2. Credentials in n8n

Create these under **Overview → Credentials**:

| Credential type | Used by |
|---|---|
| OpenAI | 10, 20, 21, 50 |
| Pinecone | 10, 20 |
| Gmail OAuth2 | 00, 40 |
| Google Drive OAuth2 | 10 |
| Google Sheets OAuth2 | 00, 10, 40, 50, 90 |
| Header Auth: name `Authorization`, value `Bearer <Tavily key>` | 50 |

## 3. Import

### Option A: Docker and the CLI (recommended)

Keeps the workflow ids, so every sub-workflow call and error-workflow setting works without editing.

```bash
cp .env.example .env
# set N8N_ENCRYPTION_KEY (openssl rand -hex 32)
make up                       # http://localhost:5678, create the owner account
```

Create the credentials (step 2). Open each one and copy its id from the URL (`/home/credentials/<id>`) into `.env`, together with the sheet id, Drive folder id, Pinecone index name, Gmail label ids and ops email. To find Gmail label ids, run a Gmail node with **Label → Get Many**.

```bash
make import                   # validate → render → import → publish 20 and 21
```

Running `make import` again updates the workflows in place.

### Option B: import through the n8n UI

Use this for n8n Cloud or an existing instance without CLI access. The UI gives each imported workflow a new id, so references must be reconnected by hand.

1. Import in this order, each into a new workflow (**⋯ → Import from File**): `00`, `20`, `21`, `10`, `30`, `40`, `50`, `90`.
2. In every node with a warning, select your credential and your resources (sheet, tab, folder, Pinecone index). The placeholders such as `__VD_GOOGLE_SHEET_ID__` show where.
3. In **40 · Email triage**, open *Settings* and replace the three `__VD_GMAIL_LABEL_*__` values with your label ids. In **00 · Error handler**, set the recipient in *Email ops*.
4. Reconnect the sub-workflows: in the *Classify inquiry* and *Answer question* nodes of `30`, `40` and `90`, choose **From list** and pick `21` or `20`.
5. In every workflow except `00`: **Settings → Error workflow → 00 · Error handler**.
6. **Publish** `20` and `21`. Callers run the published version, so publish again after every change to them.

## 4. First run

1. Run **10 · KB ingest** manually. Check that a row appears in `kb_runs` with 2 files.
2. Open **30 · Chat assistant**, click **Open chat**, and ask "What time do the halls open?". The answer should cite `visitor-faq.md`.
3. Run **90 · Evaluation** from its **Evaluations** tab. Copy the three metrics into the README.
4. Publish **40 · Email triage** and send a test email to the inbox. A draft should appear in the thread within a minute, with a matching row in `inquiry_log`.
5. Publish **10** and **50** if you want them to run on their own triggers.

## Changing thresholds

| Setting | Where | Default |
|---|---|---|
| Retrieval evidence threshold | `20`, *Build context* Code node, `MIN_SCORE` | 0.35 |
| Classifier confidence to auto-draft | `40`, *Settings* node; `90`, *Score case* node | 0.7 |
| Chunk size and overlap | `10`, *Split into chunks* | 800 / 120 |
| Tavily relevance cut-off | `50`, *Select sources* Code node | 0.5 |

Change one setting at a time and run `90 · Evaluation` before and after.

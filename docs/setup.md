# Setup

Built and tested on **n8n 2.50**. These steps use the n8n website (n8n Cloud); a self-hosted n8n works the same way.

## 1. Accounts and resources

| Service | What to prepare |
|---|---|
| OpenAI | An API key. Models used: `gpt-4.1-mini`, `text-embedding-3-small` |
| Pinecone | An API key and a serverless index with **1536 dimensions** and the **cosine** metric |
| Google Drive | A folder with the two files from [`knowledge-base/`](../knowledge-base/) |
| Gmail | A test inbox for the desk, with three labels: `visitor-desk-processed`, `visitor-desk-draft-ready`, `visitor-desk-needs-human` |
| Google Sheets | One spreadsheet with the tabs below |

Use a separate Gmail account for the desk, and a second address to send test emails from. The trigger ignores mail sent by the desk account itself.

### Spreadsheet tabs

| Tab | Row 1 headers |
|---|---|
| `inquiry_log` | `received_at` `message_id` `from_address` `subject` `category` `classifier_confidence` `language` `summary` `route` `answer_status` `top_score` `sources` `draft_id` `processed_at` |
| `eval_dataset` | Import [`evals/eval-dataset.csv`](../evals/eval-dataset.csv) (File → Import → Insert new sheet), then rename the tab |
| `kb_runs` | `run_at` `files` `chunks` `file_names` |
| `errors` | `occurred_at` `workflow_name` `failed_node` `error_message` `execution_url` (only for the optional error handler) |

## 2. Import

For each file in [`workflows/`](../workflows/): **Create workflow → ⋯ → Import from File**.

Then open every node with a warning and fill it in. On n8n Cloud, Google accounts connect with **Sign in with Google**.

**kb-ingest**

| Node | Set |
|---|---|
| Drive folder changed, List FAQ files | Your Google Drive account and the FAQ folder (both nodes) |
| Rebuild Pinecone | Your Pinecone account and index |
| Embeddings | Your OpenAI account |
| Log to kb_runs | Your Google Sheets account and spreadsheet |

**visitor-desk**

| Node | Set |
|---|---|
| Gmail: new email, Create reply draft | Your Gmail account |
| Label: draft ready | Labels `visitor-desk-processed` and `visitor-desk-draft-ready` |
| Label: needs human | Labels `visitor-desk-processed` and `visitor-desk-needs-human` |
| Label: processed | Label `visitor-desk-processed` |
| Classifier model, Answer model, Embeddings | Your OpenAI account |
| Search FAQ | Your Pinecone account and index |
| Append to inquiry_log, Eval dataset, Save outputs | Your Google Sheets account and spreadsheet |

## 3. First run

1. **kb-ingest → Execute workflow.** A row appears in `kb_runs` with `files = 2`.
2. **visitor-desk → Open chat** (below the canvas). Ask *What time do the halls open?* The reply gives 09:00–18:00 and `Source: visitor-faq.md`. Ask *Which hotel do you recommend?* The reply says it could not find this in the FAQ.
3. **visitor-desk → Evaluations tab → Run evaluation.** Three metrics appear, and `eval_dataset` gets the actual results per row.
4. **Publish visitor-desk.** Send three emails to the desk inbox from your other address: one about opening hours, one asking for a hotel recommendation, one complaining about a double charge. Within a minute or two the first has a draft in its thread, all three are labelled, and `inquiry_log` has three rows.
5. **Publish kb-ingest** if the index should rebuild by itself when the FAQ folder changes.

To see what happened at each step, open **Executions**, pick a run, and click any node to see its input and output.

## Optional: error alerts

Import `error-handler.json`, fill in its sheet and your email address in **Email me**, then in **visitor-desk** and **kb-ingest** open **Settings → Error workflow** and choose it. It only reacts to published runs, not to manual test runs.

## Settings worth tuning

| Setting | Where | Default |
|---|---|---|
| Confidence needed to handle an email automatically | `Classification` node, `auto_ok` | 0.7 |
| Retrieval evidence threshold | `Build context` Code node, `MIN_SCORE` | 0.35 |
| Chunk size and overlap | kb-ingest, `Split into chunks` | 800 / 120 |

Change one at a time and run the evaluation before and after.

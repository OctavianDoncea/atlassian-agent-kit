# Atlassian Agent Kit

A Python framework for calling Jira and Confluence as tools, then measuring whether an LLM picks the right tool and arguments. It ships a FastAPI backend, a React eval dashboard, an OAuth client for Atlassian Cloud, a Confluence sync pipeline, a local document search index, a human approval gate for write tools, inbound Atlassian webhooks that keep a local issue and page cache current, a redactor that strips sensitive text before it leaves the process, and a ledger of LLM token use and USD cost.

Python 3.11+. The LLM client talks to an OpenAI-compatible API (configured for Groq by default).

## What it does

- **Tool-calling agent.** `scripts/run_agent.py` loads every plugin, redacts the prompt, and runs a multi-turn loop. Read tools run immediately. Write tools wait for a human decision, then the result is redacted before the next turn.
- **Eval harness.** Cases in `evals/cases.yaml` ask the model to choose a tool and fill parameters. Judges score the result with exact match, subset match, or a second LLM for JQL that is semantically equivalent. Runs land in PostgreSQL (`eval_runs`) with duration and judge reasoning.
- **Description tuning.** `evals/variants.yaml` holds alternate tool descriptions. `make tune` runs the same cases against each variant and records pass rate so you can see which wording the model follows.
- **Eval Observatory.** The React app (`frontend/`) polls the API and shows pass rate over time, variant comparison, recent runs, regressions, the active JSON schemas, and LLM spend for the last 30 days. It can start a suite, run an agent session, and approve or reject queued writes. The approval queue and the webhook delivery table update from a server-sent event stream.
- **LLM usage.** Every model call goes through `agentkit.llm.chat_completion`. The gateway records input and output tokens, duration, and a USD cost in `llm_usage`. Eval cases are tagged `agent` and `judge`; the CLI agent is tagged `agent_loop`. Tuning reuses the agent path.
- **Atlassian access.** OAuth 2.0 (3LO) stores encrypted access and refresh tokens. Basic auth with an API token is also supported for scripts. Built-in tools cover Jira search, get, create, and transition, plus Confluence list spaces, fetch a page as Markdown, and create a page.
- **Confluence sync.** An async client pulls a space, converts storage format to Markdown, and upserts `page_snapshots` by content hash so unchanged pages are skipped.
- **Local document search.** Markdown and text files are chunked, embedded with Ollama, and stored in Postgres with pgvector. The agent tool `local_rag_search` returns cited excerpts ranked by cosine similarity.
- **Human approval.** `create_issue`, `transition_issue`, and `create_page` are stored as pending actions and are not sent to Atlassian until someone approves them. Other tools run immediately. Set `HITL_ENABLED=false` to skip the gate.
- **Inbound webhooks.** `POST /webhook/atlassian` checks an HMAC-SHA256 signature, writes an audit row, and treats a repeated body as a duplicate. Verified Jira issue events upsert or delete `jira_issue_cache`. Confluence page events refresh or remove the matching `page_snapshots` row. The dashboard lists recent deliveries.
- **PII redaction.** Pattern detectors (email, phone, card, IBAN, keys, and similar) replace matches with keyed placeholders before prompts, tool results, and judge payloads go to the model. The placeholder map stays in process. The approval queue shows redacted arguments. Optional Presidio is available via the `pii` extra.

Built-in plugins also include local time tools (`get_current_time`, `convert_timezone`) that do not call Atlassian.

## Architecture

```mermaid
graph TD
    Dash[Eval Observatory] -->|REST| API[FastAPI]
    CLI[run_agent.py] --> Registry[Plugin registry]
    API --> Registry
    API --> Runner[Eval runner]
    Runner --> Gateway[LLM gateway]
    CLI --> Gateway
    Gateway --> LLM[OpenAI-compatible LLM]
    Gateway --> Usage[(llm_usage)]
    Registry --> Jira[Jira Cloud]
    Registry --> Conf[Confluence Cloud]
    API -->|OAuth 2.0 3LO| Atlassian[Atlassian auth]
    Runner --> DB[(PostgreSQL)]
    API --> DB
    Sync[Confluence sync] --> Conf
    Sync --> DB
    AtlassianWH[Atlassian webhooks] --> API
    API --> Cache[(jira_issue_cache)]
    CLI --> Gate[Approval gate]
    Dash --> Gate
    Gate --> Registry
    CLI --> Redactor[PII redactor]
    Runner --> Redactor
```

Plugins are discovered from three places: `src/agentkit/plugins/builtin/`, `*.py` files in `plugins/` (`PLUGINS_DIR`), and the `agentkit.plugins` entry-point group.

## Quick start

```bash
cp .env.example .env
# Fill POSTGRES_*, DATABASE_URL, TOKEN_ENCRYPTION_KEY, GROQ_API_KEY, and WEBHOOK_SECRET.
# Generate a Fernet key with: make keygen

make install
make up          # Postgres 16 with pgvector via docker compose
make migrate
make seed        # jira and confluence integration rows
python scripts/seed_tool_schemas.py   # baseline tool descriptions the evals attach to
make verify
make run         # API on http://localhost:8000
make web         # dashboard on http://localhost:5173
```

The Vite dev server proxies `/api`, `/auth`, and `/health` to port 8000.

For a live agent call you also need Atlassian credentials. OAuth uses `ATLASSIAN_CLIENT_ID` and `ATLASSIAN_CLIENT_SECRET`; open `http://localhost:8000/auth/atlassian/authorize`. Basic auth uses `ATLASSIAN_SITE_URL`, `ATLASSIAN_EMAIL`, and `ATLASSIAN_API_TOKEN`:

```bash
make agent prompt="List Confluence spaces" auth=basic
```

`docker compose up` builds the API (runs migrations, then uvicorn on port 8000) and the frontend (nginx on port 80) alongside Postgres.

## Commands

| Command | What it does |
| --- | --- |
| `make test` | pytest |
| `make lint` | ruff on `src`, `tests`, and `scripts` |
| `make evals` | run `evals/cases.yaml` against the live model and persist results (`c=4` sets concurrency) |
| `make evals-dry-run` | score cases using the expected tool call, no LLM |
| `make tune tool=search_issues trials=3` | compare description variants for one tool |
| `make sync space=EW c=8` | concurrent Confluence space sync with a benchmark report |
| `make rag-ingest dir=docs` | chunk and embed every `.md` and `.txt` file under that directory |
| `make rag-search q="journal entries" k=5` | nearest chunks for a query |
| `make hitl-list` | pending actions waiting for a decision |
| `make approve id=<uuid> d=approve` | approve or reject one action (`d=reject` to refuse it) |
| `make webhook-demo kind=issue` | sign and POST a synthetic issue payload (`kind=page` sends a page update) |
| `make webhook-register url=https://<host>/webhook/atlassian` | register Jira issue webhooks at that public URL (`auth=oauth` uses stored tokens) |
| `make new-plugin name=github` | scaffold `plugins/github.py` |

## Evals

Each case names a prompt, `expected_tool`, `expected_params`, and a `judge_mode`:

- `exact_match`: arguments must equal the expected dict
- `subset_match`: every expected key must be present with the same value
- `semantic_jql`: a judge model decides whether the JQL would return the same issues

`GET /api/overview`, `/api/evals`, `/api/evals/timeseries`, `/api/tools`, and `/api/regressions` feed the dashboard. `POST /api/evals/run` starts a suite in the background. A regression is a case that previously passed for the same prompt and active tool schema and now fails.

## LLM usage

Prices are not hardcoded. The gateway loads Groq's published models table and prompt-caching page (`GROQ_MODELS_DOC_URL`, `GROQ_PROMPT_CACHING_DOC_URL`), caches them for `LLM_PRICING_TTL_SECONDS` (default one hour), and prices each call per million tokens. Cached prompt tokens use the discount Groq publishes for that model.

Token counts come from the provider's usage object. If that object is missing, the gateway estimates tokens and marks the row `estimated`. If a price cannot be resolved (unknown model, or `LLM_BASE_URL` pointing somewhere other than Groq), the call still completes and the row is stored with cost `0`. A failed insert is logged and does not fail the call.

`GET /api/usage/summary?days=30` returns totals, a breakdown by purpose and by model, and a daily series. `GET /api/usage/recent` returns the latest rows. The dashboard charts daily cost and cost by purpose from the summary.

## Local documents

Postgres runs from `pgvector/pgvector:pg16`. Migrations enable the `vector` extension and store chunks in `document_chunks` with a 768-dimension embedding and an HNSW index on cosine distance.

Ingest walks a directory for `.md` and `.txt` files, splits each file on paragraphs, lines, and sentences (`RAG_CHUNK_SIZE` 800, `RAG_CHUNK_OVERLAP` 120), and skips a chunk whose content hash is already stored. `replace_source` on the HTTP ingest route deletes that source first and writes it again.

Embeddings come from Ollama (`OLLAMA_BASE_URL`, default `http://localhost:11434`) using `RAG_EMBED_MODEL` (`nomic-embed-text`). Pull that model before the first ingest. If Ollama is down and `RAG_ALLOW_HASH_FALLBACK` is true, ingest and search fall back to a deterministic hash embedding of the same dimension. Otherwise they fail.

Search embeds the query the same way and returns the top `RAG_TOP_K` chunks (default 5) above an optional score floor. Each hit includes source, page, chunk index, score, and an excerpt. The eval harness offers `local_rag_search` as a tool schema. Ingest and search from the CLI or the API query the index directly.

```bash
ollama pull nomic-embed-text
make rag-ingest dir=docs
make rag-search q="journal entries"
```

`POST /api/rag/ingest` accepts `{"documents": [{"source", "content", "page"?}], "replace_source": false}`. `POST /api/rag/search` accepts `{"query", "k"?, "sources"?}`. `GET /api/rag/stats` returns chunk count, source count, and the embed model name.

## Human approval

The gate is on by default (`HITL_ENABLED=true`). A tool pauses when its `ToolSpec.requires_approval` flag is set. The built-in write tools are `create_issue`, `transition_issue`, and `create_page`. Reads such as `search_issues`, `get_issue`, `list_spaces`, and `get_page_markdown` run at once.

A paused call is a row in `pending_actions` with status `pending` and an expiry of `HITL_TTL_SECONDS` (15 minutes). The agent session blocks until the row is `executed`, `rejected`, or `expired`. Approval runs the tool once and stores the result, or the tool error, on that row. Rejection never calls Atlassian. A timed-out wait is reported back to the model as an error so the session can continue. Listing the queue also marks overdue rows `expired`.

Arguments shown in the queue are redacted. The stored arguments used at execution time are the originals, with placeholders restored before the call.

Postgres `NOTIFY` on channel `hitl_events` fans those changes out. `GET /api/hitl/stream` is a server-sent event stream: a snapshot of the queue, then `hitl` events, with a heartbeat every 15 seconds. `GET /api/hitl/pending` and `GET /api/hitl/history` read the table. `POST /api/hitl/{action_id}/decide` takes `{"decision": "approve"|"reject", "note"?, "decided_by"?}`.

`POST /api/agent/run` starts one background session (`prompt`, `auth_mode`, `max_turns`). A second start while one is running returns 409. The dashboard console uses that route, and the approval queue listens on the event stream. From a terminal:

```bash
make agent prompt="Create a Bug in ENG with summary 'HITL demo crash'" auth=basic
make hitl-list
make approve id=<action-id>
```

`make approve` records the decider as `octavian`. `python -m agentkit.hitl.cli decide --id <action-id> --decision reject --by <name>` sets both fields yourself.

## Webhooks

Atlassian posts to `POST /webhook/atlassian`. The handler reads the raw body, checks `WEBHOOK_SECRET` with HMAC-SHA256, and answers before the cache update runs. Set the secret to a long random string. With an empty secret every delivery is rejected.

The signature header defaults to `x-atlassian-webhook-signature`. `x-hub-signature-256` and `x-webhook-signature` are accepted when that header is absent. The value may be hex, base64, a `sha256=` prefix, or `t=<unix>,v1=<digest>`. When the value includes `t`, that timestamp is part of the signed bytes. `WEBHOOK_REQUIRE_TIMESTAMP=true` rejects a header with no timestamp and any timestamp older than `WEBHOOK_TIMESTAMP_TOLERANCE_S` (300 seconds).

A verified body is stored in `webhook_events` with status `received`, then processed in the background. The response is `{"status": "accepted", "event_id": ...}`. The same body hash later returns `duplicate` and is not processed again. A missing or wrong signature returns 401. That attempt is still audited, with status `rejected`, signature status `invalid` or `missing`, and no payload stored.

Processing routes on `webhookEvent`:

- Jira `issue_created` and `issue_updated` upsert `jira_issue_cache` (key, summary, status, priority, type, assignee). `issue_deleted` removes that key.
- Confluence `page_removed` deletes the `page_snapshots` row when the payload includes a space key. Other page events refetch the page and upsert the snapshot. That refetch uses the stored OAuth client, so a page update needs a completed OAuth login even if scripts use basic auth.
- Anything else is marked processed and left as an audit row.

A handler error sets the row to `failed` and stores the exception text. `GET /api/webhooks/events` returns the latest rows (type, signature status, status, error, timestamps) and omits the payload. The dashboard table reloads on each `hitl` server-sent event, including `webhook_received` and `webhook_processed`.

`WEBHOOK_TRIGGER_AGENT` does not start an agent session. When it is true, a successful handler also publishes `webhook_agent_hit` on the same Postgres channel.

Local check, with the API already running:

```bash
make webhook-demo kind=issue
python scripts/send_test_webhook.py --tamper          # signed, then the body is changed; expect 401
python scripts/send_test_webhook.py --wrong-secret    # expect 401
```

Atlassian Cloud cannot reach localhost. Point a tunnel at port 8000, then register the public URL. Jira is registered for issue created, updated, and deleted. Pass `--confluence` to also register `page_updated` (the Makefile target registers Jira only):

```bash
make webhook-register url=https://<tunnel>/webhook/atlassian auth=basic
python scripts/register_webhook.py --url https://<tunnel>/webhook/atlassian --confluence
```

## PII

Redaction is on by default (`PII_ENABLED=true`). `POST /api/pii/redact` returns the scrubbed text, a count, and the kinds that matched. It does not return the original values. Set `PII_USE_PRESIDIO=true` and install the extra if you want the Presidio engine:

```bash
pip install -e ".[dev,pii]"
```

## Plugins

A plugin subclasses `IntegrationPlugin`, declares `tools()` (name, description, Pydantic input model, handler), and optionally `create_client()`. The contract tests in `tests/test_plugin_contract.py` check schema validity, unique tool names, and dispatch.

```bash
make new-plugin name=github
pytest tests/test_plugin_contract.py
```

Third-party packages can register the same way:

```toml
[project.entry-points."agentkit.plugins"]
github = "my_pkg.plugins:GithubPlugin"
```

`GET /api/plugins` lists loaded plugins, their tools, and any load errors.
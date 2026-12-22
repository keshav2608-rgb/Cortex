# Cortex

**Portable intelligence and memory infrastructure**

Cortex is a self-hosted workspace for keeping project knowledge across conversations, applications, and AI models. Save a decision or upload a document, then ask what changed, when it changed, and which source supports the answer. An external assistant can read the memories you share and propose updates for you to review.

**Local use requires no model API key or GPU.** Cortex can extract structured claims, search your records, and show cited excerpts on your own machine. Remote generation and embeddings are optional.

[Quick start](#quick-start) · [Walkthrough](#walkthrough) · [Architecture](#architecture) · [Integrations](#integrations) · [Development](#development) · [Documentation](#documentation)

> **Release status** — The SQLite application has been exercised locally on Windows, including the browser, ingestion worker, and MCP client. The Docker Compose deployment, live PostgreSQL service, and hosted model calls still need verification. Use a private environment for evaluation.

## Quick start

Run the commands from the directory containing `run_local.py`. If you downloaded the source ZIP, extract it first and open the `cortex` directory.

### Local application

Use **Python 3.13**, **Node.js 24**, and **npm**. The initial setup needs internet access to install dependencies.

```sh
python run_local.py --install
```

The launcher creates a Python virtual environment, installs dependencies, builds the web client, applies SQLite migrations, and starts the web app, API, and worker. On systems where Python is installed as `python3`, use that command instead.

1. Wait for `Cortex ready`, then open [http://127.0.0.1:3000](http://127.0.0.1:3000).
2. Choose **Create account** and enter an email address and a password of at least 12 characters.
3. Keep the terminal open while you work. Press **Ctrl+C** to stop all three processes.

To start Cortex again, run `python run_local.py`. The default database is `backend/cortex.db`. Set `CORTEX_LOCAL_FILE` before startup to use a different SQLite file.

| Local service | Address |
| --- | --- |
| Web workspace | [127.0.0.1:3000](http://127.0.0.1:3000) |
| Interactive API documentation | [127.0.0.1:8000/docs](http://127.0.0.1:8000/docs) |
| API and database health | [127.0.0.1:8000/api/v1/health](http://127.0.0.1:8000/api/v1/health) |

### Docker Compose

For a separate PostgreSQL installation, start Docker with Compose v2 and run the following command from a fresh checkout with Python installed.

```sh
python start.py
```

The launcher generates three database credentials in a private `.env` file, builds the images, runs migrations, and waits for the services. Open [127.0.0.1:8080](http://127.0.0.1:8080). Use `docker compose ps -a` to inspect services and `docker compose down` to stop them while retaining the database volume.

Local Compose allows registration. Keep it on loopback. For a hosted installation, see [Deployment](#deployment). SQLite and PostgreSQL use separate data stores. Use [export and restore](#export-and-restore) to move memories between them.

## Walkthrough

Suppose a project called Atlas moved from SQLite to PostgreSQL. You want to answer questions about both periods and preserve the original note.

1. **Create a project.** Open **Projects**, select **New project**, and name it `Atlas`.
2. **Ingest the original note.** Save `Atlas uses SQLite.` in a file named `atlas.txt`. In **Memory explorer**, select **Upload**, choose Atlas, and click **Extract memories**.
3. **Check the evidence.** Open the extracted memory and expand **Original source**. Set its start date to `2024-01-01` and end date to `2024-02-01`. Save and inspect **Version history**.
4. **Record the change.** Create a second memory in Atlas with the text `Atlas uses PostgreSQL.` and a start date of `2024-02-01`. Leave the end date empty.
5. **Ask a historical question.** In **Cortex chat**, select Atlas and ask “What database did Atlas use in January 2024?” Expand the supporting memories to inspect the citation.
6. **Explore the graph.** Open **Knowledge graph**, select Atlas, and change **Valid on** between the dates below. Select a relationship to inspect its evidence.

| Valid on | Expected relationship | Reason |
| --- | --- | --- |
| January 31, 2024 | Atlas → USES → SQLite | The original claim is still valid. |
| February 1, 2024 | Atlas → USES → PostgreSQL | The end date of the original claim is exclusive. |

Cortex tracks two clocks. **Valid time** describes when a claim applied in the world. **Recorded time** describes when Cortex learned about a revision. The REST API accepts `as_of` and `known_at` so you can ask what the system knew at a particular point in time.

## How memory works

A memory can carry several classifications. A dated decision, for example, can be both episodic and decision memory.

| Category | What it captures | Example |
| --- | --- | --- |
| Semantic | Facts and concepts | Atlas uses PostgreSQL. |
| Episodic | Events and experiences | The migration finished on February 1. |
| Procedural | Repeatable steps | Run migrations before restarting the API. |
| Decision | Choices and supporting reasons | We chose PostgreSQL because we needed concurrent writes. |

**Ingestion.** Upload TXT, Markdown, PDF, DOCX, CSV, or JSON files. Cortex stores the original bytes separately from the extracted records. English-language rules identify candidate facts, dates, entities, and relationships. Review extracted claims before sharing them. Scanned PDFs need text extraction or OCR before upload.

**Revision and review.** Each edit creates a new version. A stale edit is rejected if somebody else has already changed the record. Overlapping claims with the same subject and predicate but different objects are flagged for review. A project can legitimately use two databases, so a warning alone never settles which claim is correct.

**Retrieval.** Cortex filters records by ownership, project, category, and time. It combines BM25 keyword ranking with cosine similarity over a small vocabulary of related concepts. Multi-hop retrieval follows up to two additional links within a project. Local chat streams cited excerpts from up to six records and reports when it finds no matching evidence.

**Maintenance.** An owner can run a LangGraph review to group related claims, identify missing rationale, and suggest archival candidates. Suggestions include supporting memory IDs and versions. The owner decides which changes to apply.

## Architecture

```mermaid
flowchart LR
    Browser[Browser] --> Web[Next.js workspace]
    Web --> API[FastAPI v1]
    Client[External AI client] --> Bridge[MCP stdio bridge]
    Bridge -->|Scoped bearer key| API
    API -->|Accounts, sources, versions, approvals| DB[(SQLite or PostgreSQL)]
    API -->|Queue larger uploads| DB
    Worker[Ingestion worker] <-->|Claim jobs and save results| DB
    API --> Recall[Hybrid retrieval and temporal graph]
    Recall --> DB
    API --> Review[LangGraph review]
    API -.->|Explicit opt-in| Model[Remote model provider]
```

The relational database owns the records and history. Cortex derives graph edges and local search scores from authorized SQL snapshots. This keeps the local installation small, but search and conflict checks become more expensive as a collection grows. Dedicated Qdrant and Neo4j indexes are planned.

| Component | Technology | Source |
| --- | --- | --- |
| Web application | Next.js App Router, React, TypeScript, Tailwind CSS, TanStack Query | [web/app](web/app) |
| Graph and dashboard | React Flow, Recharts | [Graph view](web/app/graph.tsx) · [Dashboard](web/app/page.tsx) |
| API and storage | FastAPI, Pydantic, SQLAlchemy, Alembic | [API entry point](backend/main.py) · [Migrations](backend/migrations) |
| Memory engine | Python extraction rules, versioned SQL records, durable job queue | [Extraction](backend/extract.py) · [Lifecycle](backend/memory.py) · [Worker](backend/jobs.py) |
| Retrieval and review | BM25, cosine similarity, graph traversal, LangGraph | [Recall](backend/recall.py) · [Graph](backend/graph.py) · [Workflows](backend/workflows.py) |
| Interoperability | REST, MCP, Server-Sent Events, Cortex Memory Exchange | [Bridge](backend/bridge.py) · [Exchange](backend/exchange.py) · [Chat](backend/conversations.py) |
| Deployment | Docker Compose, Nginx, PostgreSQL, GitHub Actions | [Compose](compose.yaml) · [CI workflow](.github/workflows/ci.yml) |

### Processing limits

| Operation | Current limit |
| --- | --- |
| Inline ingestion | 100,000 bytes per file |
| Queued ingestion | 2,000,000 bytes per file, 200,000 extracted characters, 250 pieces |
| Interactive project review | 500 active memories |
| Multipart backup restore | 16,000,000 bytes |
| MCP tool requests | 60 calls per minute per credential per API process |

The web client queues larger uploads automatically. If an upload remains queued, check that the worker is running. A successful API health response checks database connectivity but does not establish worker availability.

## Integrations

### Connect an MCP client

The Model Context Protocol bridge runs on the client machine. It calls the Cortex API with a revocable project credential.

1. In **Memory explorer**, enable sharing on the project memories the client should see.
2. In **Integrations**, select the project, name the client, and grant read access. Enable proposals only if the client should suggest changes.
3. Generate a key and save it immediately in the client’s secret store. Cortex displays it once.
4. In the client’s Python environment, run `python -m pip install -r backend/requirements-mcp.txt`.
5. Register `backend/bridge.py` as a stdio server using absolute paths. Supply `CORTEX_API_URL` and `CORTEX_API_KEY` through the client environment. For the local launcher, use `http://127.0.0.1:8000/api/v1`.
6. Call `search_memory` with the query `Atlas`. Confirm the client sees only the shared records you intended.

| Capability | MCP tools |
| --- | --- |
| Search and inspect | `search_memory`, `get_memory`, `get_related_memories`, `search_entities`, `get_memory_sources` |
| Assemble context | `get_project_context`, `get_user_context`, `get_timeline`, `get_decisions` |
| Propose changes | `save_memory`, `propose_memory_update`, `update_memory` |

All three write tools create proposals. The owner can approve or reject them in **Integrations**. Revisions carry an expected version, and requests use idempotency keys to handle retries. Approval of a new non-sensitive memory makes it visible to authorized readers of that project.

See the [MCP configuration example](MCP_SPECIFICATION.md) and the [independent client test](backend/test_bridge.py).

### Use the REST API

Open the [local API explorer](http://127.0.0.1:8000/docs) or inspect the [OpenAPI schema](openapi.json). Browser requests use a session cookie. Send `X-Cortex: 1` on mutations, including POST searches. The integration routes use bearer keys.

For example, send this JSON body to `POST /api/v1/memories/search` in an authenticated session after completing the walkthrough.

```json
{
  "query": "What database did Atlas use?",
  "as_of": "2024-01-31",
  "multi_hop": true,
  "limit": 5
}
```

The response is an array of matching memory snapshots. Each result includes a source ID, version, validity interval, and classification. Add `project_id` to restrict the search to one project.

### Enable remote models

Local evidence search works without credentials. To enable generated answers, configure the API process with a provider key and the model for the task. Keep credentials out of the frontend and version control.

| Provider | API key | Reasoning model |
| --- | --- | --- |
| OpenAI | `CORTEX_OPENAI_KEY` | `CORTEX_OPENAI_REASONING_MODEL` |
| Anthropic | `CORTEX_ANTHROPIC_KEY` | `CORTEX_ANTHROPIC_REASONING_MODEL` |
| Google Gemini | `CORTEX_GEMINI_KEY` | `CORTEX_GEMINI_REASONING_MODEL` |
| OpenAI-compatible | `CORTEX_COMPATIBLE_KEY` | `CORTEX_COMPATIBLE_REASONING_MODEL` |

For summarization, replace `_REASONING_MODEL` with `_SUMMARIZATION_MODEL`. Compatible providers also require `CORTEX_COMPATIBLE_URL`, the full HTTPS chat completions endpoint. Optional dense retrieval uses `CORTEX_EMBEDDING_URL`, `CORTEX_EMBEDDING_MODEL`, and an optional `CORTEX_EMBEDDING_KEY`.

Remote chat sends the question and up to eight eligible shared excerpts to the selected provider. Generated answers are labeled unverified. Inspect the citations before relying on them. Provider credentials are shared by the server, so restrict access before enabling paid services.

## Export and restore

Open **Import & export** and choose the output that matches your goal.

| Goal | Use | Contents |
| --- | --- | --- |
| Move a memory collection | Full JSON, JSONL, CSV, Markdown, or ZIP export | Projects, source material, memory versions, and relationships |
| Brief another assistant | Project context download | A selection of current evidence that may include private records |
| Share only approved evidence | `POST /api/v1/context` | Shared, non-sensitive memories in JSON, Markdown, or plain text |
| Recover the entire service | Database backup | Operational data, accounts, chat history, and integration state |

To restore a memory collection, select an unmodified Cortex export, choose **Preview import**, review duplicates or conflicts, and apply the import. New imports are private and labeled as imported. Copies between accounts receive new IDs while preserving links. Store full exports securely because they contain original documents and private history.

## Deployment

For a private server, start with a fresh checkout, a DNS hostname, Docker Compose v2, and a reverse proxy that terminates HTTPS. Replace the example hostname with your own.

```sh
python start.py --host memory.example.org
docker compose exec api python create_account.py
```

Hosted mode requires PostgreSQL and secure cookies. Public signup is disabled. Forward the original host header to the loopback proxy on port 8080. Protect the generated `.env` and use encrypted storage for database volumes and backups. The launcher refuses to overwrite credentials or silently switch an existing installation between local and hosted modes.

Review the [security model](SECURITY.md) and [recovery drill](DEPLOYMENT.md#backup-and-recovery-drill) before handling private data. Live PostgreSQL migration, recovery, TLS, and load testing remain release requirements.

## Development

After the local installation, activate `.venv` with `.venv\Scripts\Activate.ps1` in PowerShell or `source .venv/bin/activate` in a POSIX shell. From the repository root, run the following checks.

```sh
python -m unittest test_start
cd backend
python -m pip install -r requirements-mcp.txt pytest
python -m pytest -q
python -m pytest -s test_benchmark.py
cd ../web
npm test
npm run build
```

For the Chrome end-to-end test, start the local launcher in a separate terminal with `CORTEX_LOCAL_FILE` set to a fresh file, then run `npm run e2e` from `web/`. The test creates persistent accounts and documents. For PostgreSQL tests, use a disposable database whose name ends in `_test` and run `alembic upgrade head` from `backend/` first.

The local verification run passed **51 backend tests** and **4 launcher and distribution tests**. The [benchmark](BENCHMARK.md) uses a small synthetic fixture. It covers direct and multi-hop recall, temporal filtering, owner corrections, source attribution, and abstention.

## Documentation

| Topic | Guide |
| --- | --- |
| System design | [Architecture](ARCHITECTURE.md) · [Database schema](DATABASE_SCHEMA.md) |
| Memory behavior | [Memory model](MEMORY_MODEL.md) · [Agent workflows](AGENT_WORKFLOWS.md) |
| Client development | [REST API](API_SPECIFICATION.md) · [MCP tools](MCP_SPECIFICATION.md) |
| Operations | [Security](SECURITY.md) · [Backup and recovery](DEPLOYMENT.md#backup-and-recovery-drill) |
| Project progress | [Verification ledger](PROJECT_STATUS.md) · [Development plan](DEVELOPMENT_PLAN.md) · [Evaluation](BENCHMARK.md) |

## License

Released under the [MIT License](LICENSE).

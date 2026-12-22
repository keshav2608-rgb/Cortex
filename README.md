# CORTEX
Portable Intelligence & Memory Infrastructure

Cortex is a self-hosted memory workspace. You can import documents, inspect the extracted assertions, revise validity windows, investigate related claims and grant an MCP client access to selected project memories. Local search and cited answers run without provider credentials.

**Release status** — working local development build. See [verification and open gates](PROJECT_STATUS.md) before using sensitive data. The cloud stack has not been launched.

## Local start

In this prepared Windows workspace, run `python run_local.py` from the repository root when the services are stopped. Open http://127.0.0.1:3000 and create an account. The launcher starts the built web app, API on port 8000 and ingestion worker, using backend/cortex.db. Ctrl+C stops them. The ignored .deps directory supplies cached FastAPI in this environment. No sample users are required.

For a fresh checkout with network access use Python 3.13 and Node 24. In PowerShell run

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r backend/requirements.txt -r backend/requirements-mcp.txt pytest
Set-Location web
npm.cmd ci
npm.cmd run build
Set-Location ..
.venv\Scripts\python.exe run_local.py
```

On Linux substitute .venv/bin/python and npm. For separate development processes use `python bootstrap.py` once on a new SQLite database, then `python -m uvicorn main:app` and `python jobs.py` in backend/ and `npm run dev` in web/. The launcher initializes missing tables only. Never use it to migrate an existing production database. See [deployment](DEPLOYMENT.md) for PostgreSQL, Compose, TLS and backups.

## Exercise the lifecycle

1. Create a project. Upload a UTF-8 note containing “Atlas uses SQLite.” through Memory explorer. Open its source and inspect the inferred relation.
2. Set its valid dates to 2024-01-01 through 2024-02-01. The end is exclusive. Add “Atlas uses PostgreSQL.” from 2024-02-01 in the same project.
3. In Cortex chat ask “What database did Atlas use in January 2024?” Inspect the citation. Change the date filter in Knowledge graph. Use version history to inspect earlier edits.
4. Share one non-sensitive memory and issue a read credential under Integrations. Follow [MCP setup](MCP_SPECIFICATION.md). Write grants allow proposals. Owner review is mandatory.
5. Export the dataset and preview it before restoring. Full backups contain private content. Use encrypted storage. A project context download is a selection of evidence, not a restorable backup.

## Development and tests

From backend/ with the environment active run `python -m pytest -q` and `python -m pytest -s test_benchmark.py`. Use a fresh disposable DATABASE_URL for PostgreSQL tests and run `alembic upgrade head` first. Tests write accounts. Never target real data. On restricted Windows profiles, set PYTHONPATH to the absolute .deps path for the prepared system interpreter and pass a unique empty pytest --basetemp under .local/.

From web/ use `npm test` for TypeScript and `npm run e2e` for Chrome. For browser tests start the launcher with CORTEX_LOCAL_FILE set to a fresh relative path, set CORTEX_WEB_URL to http://127.0.0.1:3000 and keep the worker running. Tests create persistent data in that file.

Browse http://127.0.0.1:8000/docs or [OpenAPI](openapi.json). Read [architecture](ARCHITECTURE.md), [schema](DATABASE_SCHEMA.md), [memory model](MEMORY_MODEL.md), [workflows](AGENT_WORKFLOWS.md), [REST](API_SPECIFICATION.md), [security](SECURITY.md) and [roadmap](DEVELOPMENT_PLAN.md).

## Optional providers

Set environment variables on the API process only. For Compose inject them through a private override or secret manager. Each of OPENAI, ANTHROPIC, GEMINI and COMPATIBLE uses CORTEX_<PROVIDER>_KEY and CORTEX_<PROVIDER>_REASONING_MODEL or CORTEX_<PROVIDER>_SUMMARIZATION_MODEL. Compatible also requires CORTEX_COMPATIBLE_URL with the full HTTPS chat completions endpoint. CORTEX_EMBEDDING_URL, CORTEX_EMBEDDING_MODEL and optionally CORTEX_EMBEDDING_KEY enable explicit remote searches. The query and eligible shared excerpts leave Cortex on these calls. Provider credentials are server-wide. Restrict signups and enforce quotas before enabling them. The test suite uses mocked transports.

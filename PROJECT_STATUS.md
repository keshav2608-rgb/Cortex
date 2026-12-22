# Cortex project status

## Current release decision

Local development build verified on Windows with Python 3.13, Node 24, Chrome and SQLite. Cloud deployment and production readiness are open. No remote resources were provisioned. P0 remains open for service-backed PostgreSQL verification and broad semantic recall evaluation. The initial contracts distinguish target services from the running SQL-backed profile.

## Phase evidence

| Phase | Completed and checked | Outstanding |
|---|---|---|
| 0 | Architecture decisions, data flows, shared REST and MCP contracts, schema, ownership and roadmap | Update contracts as services are introduced |
| 1 | Argon2id sessions, logout, projects, live dashboard, password rotation and account erasure. API smoke and browser tests passed | PostgreSQL server, Alembic execution and container startup |
| 2 | Six file extensions, structured rules, multi-label memories, provenance, original bytes, edits, immutable history, archive. Initial 16 tests passed. Later verified queued ingestion | URL fetch, richer conversation parsers, object storage and isolated parsers |
| 3 | BM25 plus offline concept cosine, opt-in remote embeddings, valid and recorded time, cited answers and two-hop SQL-derived graph. Historical revision and isolation tests passed | Persistent vector embeddings, Qdrant, Neo4j, cross-encoder, broad semantic evaluation |
| 4 | Duplicate upload suppression, overlapping claim warnings and explicit owner resolution. Synthetic correction test passed | Semantic duplicates, structured decision reversals and automatic obsolete-claim suggestions |
| 5 | LangGraph review suggestions with provenance and audit timing, tested on SQLite. SQL worker retry and dead-letter tests passed | Durable agent checkpoints, scheduling, tool policy registry, autonomous investigation |
| 6 | All 12 stdio tools registered. Independent SDK exercised read, write proposal, owner approval, reread and revocation. Separate two-client REST test passed. All five exchange formats tested | OAuth, push sync, large backup jobs, historical schema upgrade beyond v1 |
| 7 | Production Next build, type check and Chrome desktop/mobile flow passed. Streaming local chat, clear history, graph, timeline, projects, settings, audit, integration grants and import screens | Full accessibility audit, exhaustive screen coverage, advanced analytics and user-configurable policy controls |
| 8 | Compose, Nginx, PostgreSQL migrations, CI workflow, deployment and recovery runbook. Static YAML checks and embedded DDL checks passed | Live cloud, TLS, encryption configuration, disaster recovery drill, load testing, monitoring and release hardening |

## Final local verification

- 51 backend tests and 4 launcher and distribution tests passed including independent stdio MCP with a real loopback API. All four generation adapters and optional dense embedding calls were checked with mocked provider responses only.
- Three frozen migrations created 11 tables in embedded PostgreSQL (PGlite). SQLite DDL columns matched ORM metadata. This validates schema statements only. Alembic upgrade, drift check, downgrade and re-upgrade passed on SQLite. PostgreSQL with psycopg remains unverified.
- npm test, npm run build and npm run e2e passed. Chrome exercised registration, new project, memory creation, a queued 110 KB upload, local cited chat, history reload and clearing, graph canvas, key creation, JSON download and preview, logout, mobile login, theme switching and explorer. Authentication and empty dashboard screenshots reviewed. Other exchange formats and account deletion were tested via API.
- OpenAPI generated for 42 paths. See BENCHMARK.md for synthetic probe results. No general hallucination or scale claims.

## Blockers and known risks

Docker and psql are unavailable. Network package downloads were denied. Local tests used installed dependencies and cached artifacts. A clean Linux npm and pip install, CI execution and hosted service checks remain unverified. No host, domain, deployment credentials or live model credentials were supplied.

Use only trusted small datasets. Retrieval and conflict annotation scan owner snapshots, with quadratic work possible in large claim groups. A differing object is a review signal and can reflect coexisting facts. Plaintext originals stay in SQL. Local registration is open, hosted enrollment is operator-only, throttles are process-local, parser resource isolation is incomplete and sensitivity rules can miss private content. Context downloads for owners can include private material. Each integration reader sees all explicitly shared normal records in its project. Account deletion removes live rows only. Restrict ingress before handling private data.

## Next gates

Run the existing CI workflow against an isolated PostgreSQL server and Linux Compose host, verify the recovery drill and tenant tests, and benchmark real retrieval data. Then add revision-aware persistent projections, improve evidence extraction and evaluate on held-out sessions. Keep external model and cloud deployment disabled until configured by the owner.

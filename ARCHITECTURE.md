# Cortex | architecture decisions
ADR 1. Deploy a modular monolith. Next App Router and FastAPI share an origin via reverse proxy. Sync SQLAlchemy runs in FastAPI's thread pool. PostgreSQL owns transactions. SQLite supports local testing. No network model is required. 
```mermaid
flowchart LR
 Browser --> Proxy --> Next
 Proxy --> API
 Client --> MCP --> API
 API --> SQL[(Postgres)]
 API --> Originals[(Private object storage)]
 SQL --> Worker --> Qdrant
 Worker --> Neo4j
 Worker --> Providers
```
ADR 2. Source -> bounded parser -> structured candidates -> owner-scoped transaction (version, audit, outbox) -> projections. For small deployments compute indexes from authorized snapshots on demand. At scale workers claim durable jobs using row locks, retry with bounded backoff, dead-letter poison inputs and upsert by tenant, memory and version. Reject stale results against SQL. Rebuild projections from SQL on loss. Reconcile deletes before serving from restored indexes.
ADR 3. Request -> session or scoped token -> authorized snapshot -> valid/recorded time filter -> retrieval -> cited evidence. External updates enter a separate approval queue. No model has a SQL tool. Risks include leaked derived context, stale ACLs, slow parsing, clock ambiguity, duplicate imports, conflicting edits and model drift. Gate production on isolation, concurrency, parser limits, recall benchmarks and recovery drills.
Target components may be pending. See PROJECT_STATUS.md for evidence.

## Running profile

The SQL queue is the implemented equivalent of a broker for document ingestion. A worker takes a five-minute lease and retries transient failures up to three attempts. Attempt numbers guard stale completion. Dead rows retain status and error, with payload removed. Resubmit identical bytes to retry. Deploy a single worker initially. The small local profile stores source bytes in SQL for transactional recovery. SQL snapshots are the only graph and lexical index inputs today. Qdrant, Neo4j and object storage in the diagram are target components.

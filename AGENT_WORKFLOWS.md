# Workflow contract
Ingestion state contains source, tenant, candidates, warnings and run ID. Extraction reads text, classification assigns types and sensitivity, resolution canonicalizes names, temporal checks intervals, importance assigns explainable weights, contradiction compares scoped claims. Only application service commits.
Maintenance reads approved claims. Consolidation groups related evidence. Reflection proposes gaps. Retention suggests archival. Human approval binds candidate and head revision. Recall plans subqueries and follows evidence links under original permissions. Persist checkpoints before side effects, record node duration and outcome, retry only idempotent operations. No autonomous deletion.

## Current workflow depth

The project review endpoint runs LangGraph consolidation, reflection and retention in sequence with request-local checkpoints and per-node audit events. Suggestions cite source IDs and revisions. A human applies changes through the versioned editor. The limit is 500 active project memories. Extraction and classification use deterministic rules. Retrieval plans are bounded searches with optional two-hop traversal. There is no continuous autonomous scheduler or durable LangGraph resume.

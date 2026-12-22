# Delivery gates and ownership
0 Principal owns contracts, integration review and status.
1 Backend owns db.py and foundation.py, frontend owns web/, operations owns deployment and CI in parallel. Verify sign-in and project isolation.
2 Memory owns models, extraction and versioning. Verify ingestion and source round trip.
3 Retrieval owns search and evaluation. Graph owns temporal edges. Verify historical citations.
4 Memory owns conflict and consolidation review.
5 Agent engineer owns LangGraph coordination and traces.
6 Interoperability owns exchange, MCP and synchronization. Front-load P0 read and exchange before advanced work. Test independent client.
7 Web owns visualizations and lifecycle controls.
8 Security reviews tenant boundaries and threat tests. Operations verifies recovery, load and cloud. 
One owner per file. Run focused tests, inspect diffs, record gaps at each gate. Additive changes only within v1.

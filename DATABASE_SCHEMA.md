# Relational contract
UUID strings unless specified. UTC times. User is tenant root. All owned rows have user_id FK and tenant lookup index. Check tenant on every reference, restrict destructive parent deletion while referenced.
- users(id PK,email unique,password_hash), sessions(token_hash PK,user_id,expires_at)
- projects(id PK,user_id,name,description), audit_logs(id PK,user_id,action,target,created_at)
- sources(id PK,user_id,project_id?,name,kind,content,digest,created_at), unique tenant/project scope/digest. Original binary separate from extracted text.
- memories(id PK,user_id,project_id?,source_id,version,current JSON), memory_versions(memory_id FK,version composite PK,snapshot JSON). Snapshot carries assertion fields and clocks. Use compare and swap on head.
- integrations(id PK,user_id,project_id,name,key_hash unique,read/write flags,revoked,last access). Permissions and key initially one-to-one. memory_approvals(id PK,integration_id,request key unique per client,payload,status,base_version).
- Growth path: documents(source_id PK,blob key), document_chunks(source_id,ordinal PK,text), entities(id PK,user_id,canonical name), relationships_metadata(memory_id,version,ordinal PK,from,to,predicate). Initially derive entities and edges from versioned snapshots.
- Planned agent_runs(id PK,user_id,state), agent_events(run_id,sequence PK,node,result), sync_events(id PK,memory_id,version,operation), jobs(id PK,user_id,kind,status,attempts,result) for imports, exports and maintenance.
- Qdrant semantic_memories, episodic_memories and document_chunks carry tenant and version filters. Neo4j User owns Project, Project contains Memory, Memory cites Document and links Entity pairs via typed assertions with evidence and both clocks. Decision and Event are additional labels.

## Implemented migrations

The frozen definitions live in backend/migrations/versions. Revision 0001 creates nine tables including integration grants and approvals. Source bytes use deferred BYTEA in PostgreSQL. The digest incorporates project and kind. UUIDs are stored as strings. The current JSON head and immutable version are written together. Application checks enforce tenant ownership, without PostgreSQL row-level security. Revisions reference their owner through memory_id.
Revision 0002 adds jobs keyed by UUID with tenant, project, source, unique tenant digest, attempts, status, next lease time, temporary payload and outcome. Revision 0003 adds conversations with tenant and recorded turn. Account erasure deletes dependent rows in one transaction. Project deletion is unsupported. Exchange covers memory data, excluding conversations, operational jobs, approvals, credentials and logs. Database recovery requires pg_dump or equivalent.

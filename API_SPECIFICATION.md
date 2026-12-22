# /api/v1 JSON contracts
Cookie session. Send X-Cortex: 1 on browser mutations. Errors detail string or validation array, 401/403/404/409/422/429. Lists are arrays. IDs and dates are strings.
- POST /auth/register and /auth/login {email,password} -> {id,email}, GET /auth/me same, POST /auth/logout -> {ok:true}
- GET /projects -> Project[], POST /projects and PATCH /projects/{id} {name,description} -> Project {id,name,description}
- GET /audit -> [{id,action,target,created_at}], GET /health -> {status:"ok"}
- POST /memories {content,title?,project_id?,types?,valid_from?,valid_until?,shared?} -> Memory. GET /memories?limit=100&offset=0 -> Memory[] including archived. GET /memories/{id} -> Memory. PATCH same with expected_version plus changed fields including status -> Memory. GET same /versions -> Memory[].
- Memory {id,project_id|null,title,content,types:string[],subject,predicate,object,entities:string[],source_id,source_type,created_at,updated_at,valid_from,valid_until|null,status,shared,version,confidence,importance,conflicts:string[]}. Dates YYYY-MM-DD, timestamps ISO. 
- POST /ingest multipart file, optional project_id -> {created:number,source_id}. GET /sources -> [{id,name,kind,created_at}], GET /sources/{id} adds content.
- POST /memories/search {query,project_id?,as_of?,known_at?,limit?,type?} -> Memory[]; POST /chat same -> {answer,sources:Memory[]}. GET /projects/{id}/context and /timeline -> Memory[].
- GET /dashboard -> {memories,projects,integrations,pending,conflicts,categories:Record<string,number>,growth:Record<date,number>} counts. 
- POST /export -> JSON Exchange. POST /import?apply=false or true with Exchange body -> {created,duplicates}. 
- GET /integrations -> [{id,name,project_id,read,write,revoked}], POST {name,project_id,read,write} -> {key}, DELETE /integrations/{id} -> {ok:true}. GET /approvals -> [{id,content,status}], POST /approvals/{id} {approve:boolean} -> {ok:true}.
- Service interfaces Python in backend/ (flat modules). db.py exports Base, engine, get_db() yields Session, User, Project, Audit, audit(db,user_id,action,target). foundation.py exports router (no prefix), current_user dependency returns User, owned_project(db,user_id,project_id) -> Project or raises 404. main.py mounts routers with prefix. engine functions operate on dict snapshots. MCP shares search and proposal paths through HTTP.

## Implemented v1 extensions

See openapi.json for route-specific payloads. All browser mutations including search require the session and X-Cortex header. The bridge authenticates with Authorization Bearer instead.

- POST /auth/password accepts password and new_password. DELETE /auth/account accepts password and literal confirmation DELETE. Both revoke sessions.
- POST /jobs/ingest accepts the same multipart fields as /ingest. Poll GET /jobs/{id} for status, attempts, created, source_id and error. Inline limit 100,000 bytes. Queue limit 2,000,000 bytes, 200,000 extracted characters and 250 pieces. Repeated uploads are scoped to owner and project.
- GET /sources/{id}/original returns the owner's bytes as an attachment.
- POST /chat/stream accepts search fields including multi_hop and emits SSE evidence lines encoded as JSON strings followed by a complete turn. Local turns persist. GET /chat/history accepts limit and offset. DELETE /chat/history removes only the owner's turns. POST /chat is stateless. POST /summarize accepts project_id, query, provider and task. Remote output carries verified=false.
- GET /graph and /entities/{entity_id}/relationships accept project_id, as_of, known_at, limit and offset. Edges identify the memory, version and original source. POST /memories/consolidate accepts project_id and optional retention_days and returns review suggestions.
- POST /context accepts project_id, topic, as_of, limit and format (json, text, markdown). It selects shared, normal records. Owner project context can include private records.
- POST /export/{format} supports jsonl, csv, markdown and zip. POST /restore?apply=false accepts a multipart file. JSON uses /export and /import. True applies atomically. Import v1 checks references, version sequence and conflicts, defaults to private and marks records imported. Same-owner IDs stay intact. Copies to another account deterministically remap IDs and links. Preserve Cortex formatting for reversible import. Large archives need a database backup instead.
- POST /tools/{tool} and /proposals/{tool} implement the client contracts in MCP_SPECIFICATION.md. Successful approval of a new normal assertion shares it with authorized project readers.

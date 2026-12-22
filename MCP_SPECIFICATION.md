# MCP boundary
Stdio bridge with CORTEX_API_URL ending /api/v1 and CORTEX_API_KEY supplied by client environment. Bearer credential restricted to one project. Tools search_memory(query,as_of?), get_memory(memory_id), get_related_memories(memory_id), get_project_context(), get_timeline(), get_decisions(), search_entities(query), get_memory_sources(memory_id), get_user_context() read only shared active snapshots. Never return entire original documents. save_memory(content,idempotency_key), propose_memory_update(memory_id,content,expected_version,idempotency_key) and update_memory use proposals. Return structured results, safe failures. Recheck grants per operation.

## Client setup

Install backend/requirements-mcp.txt on the client machine. Register the local stdio command with your MCP host. Use the absolute path to that Python environment and the absolute path of backend/bridge.py. Configure CORTEX_API_URL (for example http://127.0.0.1:8000/api/v1) and inject CORTEX_API_KEY from the host's local secret store. Never save a live key in a repository. Remote deployments require HTTPS. A host that inherits environment variables can use the following configuration.

```json
{
  "mcpServers": {
    "cortex": {
      "command": "/opt/cortex/.venv/bin/python",
      "args": ["/opt/cortex/backend/bridge.py"]
    }
  }
}
```

The bridge passes no cookies and uses a fresh bearer check for every tool. Read endpoints return a memory, memories, entities or a source ID and type. The project and user context tools both stay in the credential's project. Read grants are required for target-specific revisions. New proposals require write. Revision tools additionally require expected_version. Reuse an idempotency_key only for an identical request. Receipt id and status identify the review. Keys are rate limited to 60 calls per minute per API process. Revoke in Integrations. See backend/test_bridge.py for an independent SDK client that starts the bridge, reads, proposes, verifies approval and checks revocation.

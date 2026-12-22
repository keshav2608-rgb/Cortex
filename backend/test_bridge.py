"""Real MCP SDK over stdio and a disposable loopback HTTP API."""

import asyncio
import socket
import sys
from pathlib import Path
from threading import Thread
from time import sleep
from uuid import uuid4

import httpx
import pytest
import uvicorn
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from db import Base, get_db
from foundation import attempts
from main import app


def test_independent_client(tmp_path):
    mcp = pytest.importorskip("mcp")
    engine = create_engine(f"sqlite:///{tmp_path}/bridge.db")
    Base.metadata.create_all(engine)

    def database():
        with Session(engine, expire_on_commit=False) as db:
            yield db

    app.dependency_overrides[get_db] = database
    attempts.clear()
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        url = f"http://127.0.0.1:{sock.getsockname()[1]}/api/v1/"
        api = uvicorn.Server(uvicorn.Config(app, log_level="error", ws="none"))
        thread = Thread(target=api.run, kwargs={"sockets": [sock]}, daemon=True)
        thread.start()
        try:
            for _ in range(100):
                if api.started:
                    break
                sleep(0.05)
            assert api.started
            with httpx.Client(
                base_url=url, headers={"X-Cortex": "1"}, trust_env=False
            ) as c:
                c.post(
                    "auth/register",
                    json=dict(email="owner@example.org", password=uuid4().hex),
                ).raise_for_status()
                project = c.post("projects", json={"name": "Atlas"}).json()["id"]
                for shared in (True, False):
                    c.post(
                        "memories",
                        json=dict(
                            project_id=project,
                            content="Atlas uses PostgreSQL."
                            if shared
                            else "Atlas private",
                            shared=shared,
                        ),
                    ).raise_for_status()
                key = c.post(
                    "integrations",
                    json=dict(
                        name="Independent", project_id=project, read=True, write=True
                    ),
                ).json()["key"]
                config = mcp.StdioServerParameters(
                    command=sys.executable,
                    args=[str(Path(__file__).with_name("bridge.py"))],
                    env={"CORTEX_API_URL": url, "CORTEX_API_KEY": key},
                )

                async def check():
                    async with (
                        mcp.stdio_client(config) as streams,
                        mcp.ClientSession(*streams) as session,
                    ):
                        await session.initialize()
                        result = await session.call_tool(
                            "search_memory", {"query": "Atlas"}
                        )
                        assert "PostgreSQL" in str(
                            result.content
                        ) and "private" not in str(result.content)
                        proposal = await session.call_tool(
                            "save_memory",
                            {
                                "content": "Atlas depends on Redis.",
                                "idempotency_key": "client-entry",
                            },
                        )
                        assert not proposal.is_error and "pending" in str(
                            proposal.content
                        )
                        (pending,) = c.get("approvals").json()
                        c.post(
                            "approvals/" + pending["id"], json={"approve": True}
                        ).raise_for_status()
                        approved = await session.call_tool(
                            "search_memory", {"query": "Redis"}
                        )
                        assert "Redis" in str(approved.content)
                        client = c.get("integrations").json()[0]
                        c.delete("integrations/" + client["id"]).raise_for_status()
                        result = await session.call_tool("get_project_context", {})
                        assert result.is_error and "PostgreSQL" not in str(
                            result.content
                        )

                asyncio.run(check())
        finally:
            api.should_exit = True
            thread.join(5)
            app.dependency_overrides.clear()
            engine.dispose()

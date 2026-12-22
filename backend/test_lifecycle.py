from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from db import Base, engine, get_db
from foundation import attempts
from main import app


def signup(client):
    credentials = dict(email=f"{uuid4()}@example.org", password=uuid4().hex)
    assert client.post("auth/register", json=credentials).status_code == 200
    return credentials


@pytest.fixture
def client(tmp_path):
    # CI exercises the migrated PostgreSQL schema with unique accounts.
    target = engine
    if engine.dialect.name != "sqlite" and not (engine.url.database or "").endswith(
        "_test"
    ):
        pytest.fail("Use a disposable PostgreSQL database with a name ending in _test")
    if engine.dialect.name == "sqlite":
        target = create_engine(f"sqlite:///{tmp_path}/test.db")
        Base.metadata.create_all(target)

    def override():
        with Session(target, expire_on_commit=False) as db:
            yield db

    attempts.clear()
    app.dependency_overrides[get_db] = override
    try:
        with TestClient(
            app, base_url="https://testserver/api/v1/", headers={"X-Cortex": "1"}
        ) as c:
            signup(c)
            yield c
    finally:
        app.dependency_overrides.clear()
        attempts.clear()
        if target is not engine:
            target.dispose()


def test_document(client):
    project = client.post("projects", json={"name": "Atlas"}).json()["id"]
    data = dict(
        files={"file": ("notes.md", b"Atlas uses PostgreSQL.")},
        data={"project_id": project},
    )
    result = client.post("ingest", **data).json()
    assert result["created"] == 1
    assert client.post("ingest", **data).json()["created"] == 0
    source = "sources/" + result["source_id"]
    assert client.get(source).json()["content"].strip() == "Atlas uses PostgreSQL."
    (row,) = client.get("memories").json()
    assert row["source_type"] == "document" and row["subject"] == "Atlas"
    path = "memories/" + row["id"]
    edit = dict(content="Atlas uses SQLite.", expected_version=1)
    assert client.patch(path, json=edit).json()["version"] == 2
    assert client.patch(path, json=edit).status_code == 409
    history = client.get(path + "/versions").json()
    assert history[1] == row
    assert (
        client.patch(path, json=dict(expected_version=2, status="archived")).status_code
        == 200
    )
    assert client.get("dashboard").json()["memories"] == 0
    signup(client)
    for url in [path, path + "/versions", source, source + "/original"]:
        assert client.get(url).status_code == 404
    assert client.post("ingest", **data).status_code == 404


def test_validation(client):
    assert (
        client.post("ingest", files={"file": ("bad.exe", b"hello")}).status_code == 422
    )
    assert (
        client.post(
            "memories",
            json=dict(content="x", valid_from="2024-02-05", valid_until="2023-12-31"),
        ).status_code
        == 422
    )
    assert not client.get("sources").json()
    assert (
        client.post("memories", json=dict(content="x", shared=True)).status_code == 422
    )
    assert client.post("memories", json=dict(content=" ")).status_code == 422
    assert app.openapi()["paths"]["/api/v1/memories"]

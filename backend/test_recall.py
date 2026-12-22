import pytest
from fastapi import HTTPException

import recall
from test_lifecycle import client, signup  # noqa: F401


def test_semantic_and_literal_recall():
    db = {"content": "Atlas uses PostgreSQL."}
    web = {"content": "Atlas uses FastAPI."}
    assert recall.rank([web, db], "What database do we use?") == [db]
    assert recall.rank([web, db], "Atlas Postgres", limit=1) == [db]
    assert recall.rank([web, db], "unrelated") == []
    assert recall.rank([web, db], "FastAPI") == [web]


def test_remote_opt_in(monkeypatch):
    rows = [
        {"content": "a", "shared": True, "sensitivity": "normal"},
        {"content": "b", "shared": True, "sensitivity": "sensitive"},
        {"content": "c", "shared": False, "sensitivity": "normal"},
    ]
    monkeypatch.setenv("CORTEX_EMBEDDING_URL", "https://models.example/embeddings")
    monkeypatch.setenv("CORTEX_EMBEDDING_MODEL", "test")
    sent = []

    def post(url, json, **kwargs):
        sent.extend(json["input"])
        return recall.httpx.Response(
            200,
            request=recall.httpx.Request("POST", url),
            json={
                "data": [
                    {"index": 1, "embedding": [1, 0]},
                    {"index": 0, "embedding": [1, 0]},
                ]
            },
        )

    monkeypatch.setattr(recall.httpx, "post", post)
    assert recall.rank(rows, "test") == [] and not sent
    assert recall.rank(rows, "test", remote=True) == rows[:1]
    assert sent == ["test", "a"]
    monkeypatch.delenv("CORTEX_EMBEDDING_MODEL")
    with pytest.raises(HTTPException):
        recall.rank(rows, "test", remote=True)


def test_bitemporal_chat(client):  # noqa: F811
    project = client.post("projects", json={"name": "Atlas"}).json()["id"]
    route = f"projects/{project}/"
    initial = client.post(
        "memories",
        json={
            "project_id": project,
            "content": "Atlas uses PostgreSQL.",
            "valid_from": "2024-01-04",
        },
    ).json()
    client.patch(
        "memories/" + initial["id"],
        json={
            "expected_version": 1,
            "valid_until": "2024-02-01",
        },
    ).raise_for_status()
    historical = {"query": "What database in January 2024?", "project_id": project}
    answer = client.post("chat", json=historical).json()
    assert "[1]" in answer["answer"] and "PostgreSQL" in answer["answer"]
    assert answer["sources"][0]["source_id"] == initial["source_id"]
    question = dict(historical, as_of="2024-02-01")
    assert not client.post("memories/search", json=question).json()
    question["known_at"] = initial["updated_at"]
    assert client.post("memories/search", json=question).json() == [initial]
    assert client.get(route + "timeline").json()[0]["version"] == 2
    assert not client.get(route + "context").json()
    assert client.get(route + "context?as_of=2024-01-14").json()
    signup(client)
    assert client.post("chat", json=historical).status_code == 404
    assert client.get(route + "timeline").status_code == 404
    assert not client.post("chat", json={"query": "Atlas"}).json()["sources"]

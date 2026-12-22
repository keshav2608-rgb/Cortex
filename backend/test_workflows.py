from test_lifecycle import client, signup  # noqa: F401


def test_owner_review(client):  # noqa: F811
    project = client.post("projects", json={"name": "Atlas"}).json()["id"]
    body = {"project_id": project}
    path = "memories/consolidate"
    assert client.post(path, json=body).json()["status"] == "no_suggestions"
    for content in (
        "Atlas uses PostgreSQL.",
        "Atlas uses Redis.",
        "We decided on Atlas.",
    ):
        client.post("memories", json={**body, "content": content}).raise_for_status()
    expired = client.post(
        "memories",
        json={
            **body,
            "content": "Atlas uses MySQL.",
            "valid_from": "2001-01-01",
            "valid_until": "2002-01-01",
        },
    ).json()
    client.post("memories", json={"content": "Atlas uses SQLite."}).raise_for_status()
    before = client.get("memories").json()
    response = client.post(path, json=body)
    assert response.status_code == 200, response.text
    review = response.json()
    assert review["status"] == "review_required"
    (summary,) = review["summaries"]
    assert len(summary["evidence"]) == 2
    assert "PostgreSQL" in summary["text"] and "Redis" in summary["text"]
    assert len(review["gaps"]) == 3
    (candidate,) = review["archive_candidates"]
    assert candidate["evidence"] == [
        {
            "memory_id": expired["id"],
            "version": 1,
            "source_id": expired["source_id"],
        }
    ]
    assert before == client.get("memories").json()
    events = [e for e in client.get("audit").json() if review["run_id"] in e["target"]]
    assert len(events) == 3
    assert client.post(path, json={**body, "retention_days": 0}).status_code == 422
    signup(client)
    assert client.post(path, json=body).status_code == 404

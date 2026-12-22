"""Cross-boundary checks against the assembled REST application."""

from test_lifecycle import client, signup  # noqa: F401


def project(browser, name="Home"):
    return browser.post("projects", json={"name": name}).json()["id"]


def issue(browser, project_id, *, read=True, write=False):
    body = {"name": "Client", "project_id": project_id, "read": read, "write": write}
    response = browser.post("integrations", json=body)
    assert response.headers["cache-control"] == "no-store"
    key = response.json()["key"]
    assert key not in browser.get("integrations").text
    assert key not in browser.get("audit").text
    assert key not in browser.post("export").text
    return {"Authorization": "Bearer " + key}


def test_sensitive_fields_and_revision(client):  # noqa: F811
    pid = project(client)
    body = {"project_id": pid, "shared": True, "content": "Atlas uses PostgreSQL."}
    sensitive = "Contact owner@example.org"
    for field in ("content", "title"):
        request = body | {field: sensitive}
        assert client.post("memories", json=request).status_code == 422
    row = client.post("memories", json=body).json()
    update = {"expected_version": 1, "title": sensitive}
    path = "memories/" + row["id"]
    assert client.patch(path, json=update).status_code == 422
    assert client.get(path).json() == row


def test_project_grants_and_session_separation(client):  # noqa: F811
    pid = project(client)
    read = issue(client, pid)
    write = issue(client, pid, read=False, write=True)
    for owner, shared, text in [
        (pid, False, "South"),
        (project(client, "Other"), True, "North"),
    ]:
        record = client.post(
            "memories", json={"project_id": owner, "content": text, "shared": shared}
        ).json()
        for tool in ("get_memory", "get_memory_sources", "get_related_memories"):
            res = client.post(
                "tools/" + tool, json={"memory_id": record["id"]}, headers=read
            )
            assert res.status_code == 404
        assert client.post("tools/get_timeline", json={}, headers=read).json() == {
            "memories": []
        }
    assert (
        client.post("tools/get_user_context", json={}, headers=write).status_code == 403
    )
    body = {"content": "New memory", "idempotency_key": "request1"}
    assert (
        client.post("proposals/save_memory", headers=read, json=body).status_code == 403
    )
    assert client.post("export", headers={"X-Cortex": ""}).status_code == 403
    client.post("auth/logout").raise_for_status()
    assert client.post("export", headers=read).status_code == 401
    assert client.get("sources", headers=read).status_code == 401
    assert client.get("audit", headers=write).status_code == 401


def test_review_rechecks_owner_and_revocation(client):  # noqa: F811
    pid = project(client)
    writer = issue(client, pid, write=True)
    target = "integrations/" + client.get("integrations").json()[0]["id"]
    proposal = client.post(
        "proposals/save_memory",
        headers=writer,
        json={"content": "Proposed", "idempotency_key": "request2"},
    ).json()
    review = "approvals/" + proposal["id"]
    client.delete(target).raise_for_status()
    assert client.post(review, json={"approve": True}).status_code == 403
    assert client.get("memories").json() == []
    signup(client)
    assert client.get("approvals").json() == []
    assert client.post(review, json={"approve": False}).status_code == 404
    assert client.delete(target).status_code == 404

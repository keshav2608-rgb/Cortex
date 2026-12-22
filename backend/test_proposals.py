from test_lifecycle import client  # noqa: F401


def test_sync(client):  # noqa: F811
    project = client.post("projects", json={"name": "Demo"}).json()["id"]

    def issue(name, write):
        result = client.post(
            "integrations",
            json=dict(name=name, read=True, write=write, project_id=project),
        ).json()
        return {"Authorization": "Bearer " + result["key"]}

    reader = issue("Reader", False)
    writer = issue("Writer", True)
    create = "proposals/save_memory"
    body = {"content": "Atlas uses PostgreSQL.", "idempotency_key": "first"}
    assert client.post(create, headers=reader, json=body).status_code == 403
    receipt = client.post(create, headers=writer, json=body).json()
    assert client.post(create, headers=writer, json=body).json() == receipt
    assert not client.get("memories").json()
    approve = "approvals/" + receipt["id"]
    assert client.post(approve, json=dict(approve=True)).status_code == 200
    assert client.post(approve, json=dict(approve=True)).status_code == 409
    assert client.post(create, headers=writer, json=body).json()["status"] == "approved"
    (row,) = client.post("tools/get_project_context", headers=reader, json={}).json()[
        "memories"
    ]
    assert row["source_type"] == "integration"
    change = dict(
        memory_id=row["id"],
        content="Atlas uses MySQL.",
        expected_version=1,
        idempotency_key="second",
    )
    update = client.post("proposals/update_memory", headers=writer, json=change).json()
    assert (
        client.patch(
            "memories/" + row["id"],
            json={"expected_version": 1, "content": "Atlas uses SQLite."},
        ).status_code
        == 200
    )
    assert (
        client.post("approvals/" + update["id"], json=dict(approve=True)).status_code
        == 409
    )
    assert client.get("memories").json()[0]["content"] == "Atlas uses SQLite."

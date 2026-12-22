from test_lifecycle import client  # noqa: F401


def test_offline_context(client):  # noqa: F811
    project = client.post("projects", json={"name": "Atlas"}).json()["id"]
    for shared, storage in [(False, "private"), (True, "PostgreSQL")]:
        client.post(
            "memories",
            json={
                "project_id": project,
                "shared": shared,
                "content": "Atlas uses " + storage,
            },
        ).raise_for_status()
    for fmt in ("text", "markdown", "json"):
        response = client.post(
            "context", json={"project_id": project, "topic": "Atlas", "format": fmt}
        )
        assert "PostgreSQL" in response.text and "private" not in response.text

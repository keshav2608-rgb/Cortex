from graph import expand
from test_lifecycle import client, signup  # noqa: F401


def test_boundary_and_knowledge_time(client):  # noqa: F811
    record = client.post(
        "memories",
        json={
            "content": "Atlas uses Postgres.",
            "valid_from": "2024-01-01",
            "valid_until": "2024-03-01",
        },
    ).json()
    assert client.get("graph?as_of=2024-03-01").json()["total"] == 0
    params = {"as_of": "2024-01-01"}
    graph = client.get("graph", params=params).json()
    (edge,) = graph["edges"]
    assert edge["source_id"] == record["source_id"]
    assert edge["predicate"] == "USES"
    path = f"entities/{edge['source']}/relationships"
    client.patch(
        "memories/" + record["id"],
        json={
            "content": "ATLAS uses SQLite.",
            "expected_version": 1,
        },
    ).raise_for_status()
    (latest,) = client.get(path, params=params).json()["edges"]
    assert latest["version"] == 2
    assert latest["source"] == edge["source"]
    assert latest["target"] != edge["target"]
    params["known_at"] = record["updated_at"]
    assert client.get(path, params=params).json() == graph
    signup(client)
    assert client.get(path, params=params).status_code == 404


def test_expand_and_scope(client):  # noqa: F811
    pid = client.post("projects", json={"name": "Atlas"}).json()["id"]

    def add(content, project=pid):
        return client.post(
            "memories", json={"content": content, "project_id": project}
        ).json()

    a = add("Atlas uses Postgres.")
    b = add("PostgreSQL depends on Linux.")
    c = add("Linux uses C.")
    d = add("C uses Clang.")
    other = add("PostgreSQL uses Windows.", None)
    rows = [other, d, c, b, a]
    assert expand(rows, [a], 10) == [a, b, c]
    assert expand(rows, [a], 2) == [a, b]
    assert expand(rows, [{"id": "bogus"}], 10) == []
    page = client.get("graph", params={"project_id": pid, "limit": 1}).json()
    assert len(page["edges"]) == 1 and page["total"] == 4
    graph = client.get("graph").json()
    ids = {n["id"] for n in graph["nodes"] if n["label"] == "PostgreSQL"}
    assert len(ids) == 2
    signup(client)
    assert client.get("graph", params={"project_id": pid}).status_code == 404

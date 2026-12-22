from copy import deepcopy
from uuid import uuid4

from test_lifecycle import client, signup  # noqa: F401


def sample(browser):
    project = browser.post("projects", json={"name": "Atlas"}).json()
    row = browser.post(
        "memories",
        json={
            "content": "Atlas uses Postgres.",
            "project_id": project["id"],
            "shared": True,
            "valid_from": "2024-01-01",
        },
    ).json()
    browser.patch(
        "memories/" + row["id"], json={"expected_version": 1, "status": "archived"}
    )
    return browser.post("export").json()


def test_cross_account(client):  # noqa: F811
    bundle = sample(client)
    assert len(bundle["versions"]) == 2
    assert client.post("import?apply=true", json=bundle).json() == {
        "created": 0,
        "duplicates": 1,
    }
    signup(client)
    assert client.post("export").json()["versions"] == []
    assert client.post("import", json=bundle).json() == {"created": 1, "duplicates": 0}
    assert not client.get("projects").json()
    assert client.post("import?apply=true", json=bundle).json()["created"] == 1
    (result,) = client.get("memories").json()
    assert result["id"] != bundle["versions"][0]["id"]
    assert result["source_type"] == "imported"
    assert result["project_id"] == client.get("projects").json()[0]["id"]
    assert result["status"] == "archived"
    history = client.get("memories/" + result["id"] + "/versions").json()
    assert len(history) == 2 and not any(row["shared"] for row in history)
    assert history[-1]["valid_from"] == "2024-01-01"
    assert (
        client.get("sources/" + result["source_id"] + "/original").content
        == b"Atlas uses Postgres."
    )
    assert client.post("import?apply=true", json=bundle).json()["duplicates"] == 1
    bundle["versions"][0]["content"] = "Divergent version"
    assert client.post("import?apply=true", json=bundle).status_code == 409
    assert client.get("memories/" + result["id"] + "/versions").json() == history


def test_same_owner_untrusted(client):  # noqa: F811
    bundle = sample(client)
    key = str(uuid4())
    for row in bundle["versions"]:
        row.update(id=key, content="A private key")
    assert client.post("import?apply=true", json=bundle).status_code == 200
    result = client.get("memories/" + key).json()
    assert not result["shared"] and result["source_type"] == "imported"
    assert result["sensitivity"] == "sensitive"


def test_invalid_import(client):  # noqa: F811
    valid = sample(client)
    signup(client)
    for field, value in [
        ("project_id", str(uuid4())),
        ("source_id", str(uuid4())),
        ("conflicts", [str(uuid4())]),
        ("version", 5),
        ("updated_at", "2099-06-01T01:00:00Z"),
        ("title", "test\x00"),
    ]:
        bundle = deepcopy(valid)
        bundle["versions"][1][field] = value
        assert client.post("import?apply=true", json=bundle).status_code == 422
    valid["sources"][0]["original_base64"] = "@@@"
    assert client.post("import?apply=true", json=valid).status_code == 422
    assert not client.get("projects").json()

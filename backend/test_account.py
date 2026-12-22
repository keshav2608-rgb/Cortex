from test_lifecycle import client, signup  # noqa: F401


def test_erasure(client):  # noqa: F811
    owner = signup(client)
    client.post("memories", json={"content": "A private note"}).raise_for_status()
    client.post(
        "auth/password",
        json={"password": owner["password"], "new_password": "example new password"},
    ).raise_for_status()
    assert client.get("auth/me").status_code == 401
    assert client.post("auth/login", json=owner).status_code == 401
    owner["password"] = "example new password"
    client.post("auth/login", json=owner).raise_for_status()
    path = "auth/account"
    assert (
        client.request(
            "DELETE", path, json={"password": "wrong", "confirmation": "DELETE"}
        ).status_code
        == 403
    )
    assert len(client.get("memories").json()) == 1
    assert (
        client.request(
            "DELETE",
            path,
            json={"password": owner["password"], "confirmation": "DELETE"},
        ).status_code
        == 200
    )
    assert client.post("auth/login", json=owner).status_code == 401
    client.post("auth/register", json=owner).raise_for_status()
    assert client.get("memories").json() == []

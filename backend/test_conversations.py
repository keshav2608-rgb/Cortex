from test_lifecycle import client, signup  # noqa: F401


def test_stream(client):  # noqa: F811
    credentials = signup(client)
    client.post("memories", json={"content": "Atlas uses SQLite."}).raise_for_status()
    response = client.post("chat/stream", json={"query": "Atlas"})
    assert response.headers["content-type"].startswith("text/event-stream")
    assert "event: evidence" in response.text and "event: complete" in response.text
    assert client.get("chat/history").json()[0]["sources"][0]["object"] == "SQLite"
    signup(client)
    assert client.get("chat/history").json() == []
    client.post("auth/login", json=credentials).raise_for_status()
    client.delete("chat/history").raise_for_status()
    assert client.get("chat/history").json() == []
    assert len(client.get("memories").json()) == 1

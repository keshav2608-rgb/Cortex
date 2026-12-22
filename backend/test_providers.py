import pytest

import providers
from test_lifecycle import client, signup  # noqa: F401


@pytest.mark.parametrize("provider", ["openai", "compatible", "anthropic", "gemini"])
def test_provider(monkeypatch, provider):
    prefix = "CORTEX_" + provider.upper()
    monkeypatch.setenv(prefix + "_KEY", "test-only")
    monkeypatch.setenv(prefix + "_REASONING_MODEL", "example")
    monkeypatch.setenv("CORTEX_COMPATIBLE_URL", "https://example.org/api")
    request = providers.Request(
        project_id="example", query="Atlas", provider=provider, task="reasoning"
    )
    model, url, headers, body = providers.envelope(request, "Question")
    assert (
        model == "example"
        and "test-only" in str(headers)
        and "test-only" not in str(body)
    )
    assert "Question" in str(body) and url.startswith("https://")
    if provider == "gemini":
        reply = {
            "candidates": [{"content": {"parts": [{"text": "answer"}]}}],
            "usageMetadata": {"promptTokenCount": 8, "candidatesTokenCount": 2},
        }
    elif provider == "anthropic":
        reply = {
            "content": [{"type": "text", "text": "answer"}],
            "usage": {"input_tokens": 8, "output_tokens": 2},
        }
    else:
        reply = {
            "choices": [{"message": {"content": "answer"}}],
            "usage": {"prompt_tokens": 8, "completion_tokens": 2},
        }
    assert providers.decode(provider, reply) == ("answer", 8, 2)


def test_summary_boundary(client, monkeypatch):  # noqa: F811
    project = client.post("projects", json={"name": "Atlas"}).json()["id"]
    query = {"project_id": project, "query": "Atlas", "provider": "openai"}
    client.post(
        "memories", json={"project_id": project, "content": "Atlas confidential plans"}
    ).raise_for_status()
    sent = []
    reply = ["A database [1]", "Bad citation [2]"]

    def post(url, **kwargs):
        sent.append(kwargs)
        return providers.httpx.Response(
            200,
            request=providers.httpx.Request("POST", url),
            json={"choices": [{"message": {"content": reply.pop(0)}}]},
        )

    monkeypatch.setattr(providers.httpx, "post", post)
    assert client.post("summarize", json=query).status_code == 404
    row = client.post(
        "memories",
        json={"project_id": project, "content": "Atlas uses Postgres.", "shared": True},
    ).json()
    monkeypatch.delenv("CORTEX_OPENAI_KEY", raising=False)
    assert client.post("summarize", json=query).status_code == 503
    assert not sent
    monkeypatch.setenv("CORTEX_OPENAI_KEY", "test-only")
    monkeypatch.setenv("CORTEX_OPENAI_SUMMARIZATION_MODEL", "example")
    result = client.post("summarize", json=query).json()
    assert (
        not result["verified"] and result["sources"][0]["source_id"] == row["source_id"]
    )
    assert "Postgres" in str(sent) and "confidential" not in str(sent)
    assert client.post("summarize", json=query).status_code == 502
    signup(client)
    assert client.post("summarize", json=query).status_code == 404
    assert len(sent) == 2

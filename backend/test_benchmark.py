"""Deterministic acceptance probes. Run pytest -s test_benchmark.py for scores."""

import json

from test_lifecycle import client  # noqa: F401


def test_benchmark(client):  # noqa: F811
    def add(text, **fields):
        result = client.post(
            "memories", json={"content": text, "valid_from": "2023-01-01", **fields}
        )
        result.raise_for_status()
        return result.json()

    def ask(query, **fields):
        result = client.post("chat", json={"query": query, **fields})
        result.raise_for_status()
        return result.json()

    old = add("Atlas uses SQLite.", valid_until="2024-01-01")
    current = add("Atlas uses PostgreSQL.", valid_from="2024-01-01")
    decision = add(
        "We chose PostgreSQL because it supports transactions.", types=["decision"]
    )
    dependency = add("PostgreSQL depends on Storage.")
    add("Sparrow uses React.")
    direct = ask("Atlas Postgres")
    graph = ask("Atlas", multi_hop=True)
    past = ask("Atlas", as_of="2023-03-01")
    chosen = ask("PostgreSQL", type="decision")
    misses = [ask(term) for term in ("Mars", "Tungsten", "Carpentry")]
    competing = add("Atlas uses MySQL.", valid_from="2025-01-01")
    path = "memories/" + current["id"]
    flagged = client.get(path).json()["conflicts"]
    correction = client.patch(
        "memories/" + competing["id"],
        json={"status": "archived", "expected_version": 1},
    )
    correction.raise_for_status()
    revised = client.get(path).json()
    upload = {"file": ("log.txt", b"A meeting took place.")}
    counts = [client.post("ingest", files=upload).json()["created"] for _ in range(2)]
    scores = {
        "single_hop_at_1": direct["sources"][0]["id"] == current["id"],
        "two_hop_at_6": dependency["id"] in [r["id"] for r in graph["sources"]],
        "valid_time": past["sources"] == [old],
        "decision_filter": chosen["sources"] == [decision],
        "conflict_detection": flagged == [competing["id"]],
        "owner_resolution": not revised["conflicts"] and revised["version"] == 1,
        "source_attribution": direct["sources"][0]["source_id"] == current["source_id"],
        "abstention": sum(not m["sources"] for m in misses) / len(misses),
        "duplicate_upload": counts == [1, 0],
    }
    print(json.dumps(scores, indent=2))
    assert all(scores.values())

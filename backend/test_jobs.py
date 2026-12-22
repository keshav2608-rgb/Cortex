import jobs
from db import get_db
from main import app
from test_lifecycle import client, signup  # noqa: F401


def test_worker(client, monkeypatch):  # noqa: F811
    sessions = app.dependency_overrides[get_db]()
    db = next(sessions)

    def queue(name):
        return client.post(
            "jobs/ingest",
            files={"file": (name, b"Atlas uses Postgres." + b" " * 120000)},
        ).json()

    job = queue("notes.txt")
    assert queue("notes.txt") == job
    path = "jobs/" + job["id"]
    with monkeypatch.context() as patch:

        def fail(*args):
            raise RuntimeError

        patch.setattr(jobs, "process_document", fail)
        assert jobs.run_one(db.bind)
    assert client.get(path).json()["status"] == "queued"
    db.query(jobs.Job).filter_by(id=job["id"]).update({"available": 0})
    db.commit()
    assert jobs.run_one(db.bind)
    result = client.get(path).json()
    assert result["status"] == "done" and result["attempts"] == 2
    assert len(client.get("memories").json()) == 1
    bad = queue("invalid.exe")
    assert jobs.run_one(db.bind)
    assert client.get("jobs/" + bad["id"]).json()["status"] == "dead"
    signup(client)
    assert client.get(path).status_code == 404
    sessions.close()

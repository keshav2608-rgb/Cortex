from datetime import UTC, datetime, timedelta

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from db import Base, LoginSession, User, get_db
from foundation import COOKIE, attempts, router

LOGIN = {"email": "Jo@example.com", "password": "cortex-test-passphrase"}


@pytest.fixture
def client():
    test_engine = create_engine(
        "sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False}
    )
    Base.metadata.create_all(test_engine)
    app = FastAPI()
    app.include_router(router)

    def override():
        with Session(test_engine, expire_on_commit=False) as db:
            yield db

    app.dependency_overrides[get_db] = override
    attempts.clear()
    with TestClient(
        app, base_url="https://testserver", headers={"X-Cortex": "1"}
    ) as browser:
        yield browser, test_engine
    attempts.clear()
    test_engine.dispose()


def test_sign_in_and_revocation(client):
    browser, engine = client
    assert browser.get("/health").json() == {"status": "ok"}
    assert browser.get("/auth/me").status_code == 401
    result = browser.post("/auth/register", json=LOGIN)
    assert result.json()["email"] == "jo@example.com"
    assert "HttpOnly" in result.headers["set-cookie"]
    token = browser.cookies[COOKIE]
    with Session(engine) as db:
        assert db.scalar(select(User)).password_hash.startswith("$argon2id$")
        assert token != db.scalar(select(LoginSession)).token_hash
    assert browser.post("/auth/register", json=LOGIN).status_code == 409
    assert browser.post("/auth/logout").status_code == 200
    assert (
        browser.get("/auth/me", headers={"cookie": f"{COOKIE}={token}"}).status_code
        == 401
    )
    assert (
        browser.post(
            "/auth/login", json=dict(LOGIN, password="wrong-secret")
        ).status_code
        == 401
    )
    assert browser.post("/auth/login", json=LOGIN).json() == result.json()
    assert browser.cookies[COOKIE] != token
    with Session(engine) as db:
        db.scalar(select(LoginSession)).expires_at = datetime.now(UTC) - timedelta(
            days=1
        )
        db.commit()
    assert browser.get("/auth/me").status_code == 401


def test_project_isolation(client):
    browser, _ = client
    assert browser.post("/auth/register", json=LOGIN).is_success
    body = {"name": "Acme", "description": "Private"}
    assert (
        browser.post("/projects", headers={"X-Cortex": ""}, json=body).status_code
        == 403
    )
    assert browser.post("/projects", json=dict(name=" ")).status_code == 422
    project = browser.post("/projects", json=body).json()
    path = f"/projects/{project['id']}"
    assert browser.patch(path, json={"name": "Updated"}).json() == dict(
        project, name="Updated"
    )
    assert browser.get("/projects").json() == [dict(project, name="Updated")]
    assert browser.get("/audit?limit=1").json()[0]["action"] == "project updated"
    assert browser.post(
        "/auth/register", json=dict(LOGIN, email="other@example.com")
    ).is_success
    assert browser.patch(path, json=body).status_code == 404
    assert browser.get("/projects").json() == []
    assert project["id"] not in browser.get("/audit").text


def test_throttle(client):
    browser, _ = client
    for _ in range(30):
        assert browser.post("/auth/login", json={}).status_code == 422
    assert browser.post("/auth/login", json=LOGIN).status_code == 429

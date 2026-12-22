"""Self-hosting safety and migration regression checks."""

import io
import subprocess
from pathlib import Path
from uuid import uuid4
from zipfile import ZipFile

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect

import db
import foundation
from create_account import provision
from parse_file import parse_bounded
from settings import settings
from test_lifecycle import client  # noqa: F401


def test_production_configuration():
    env = {
        "CORTEX_MODE": "production",
        "CORTEX_HOST": "memory.example.org",
        "DATABASE_URL": "postgresql+psycopg://runtime:" + uuid4().hex + "@db/cortex",
    }
    assert settings(env)[0]
    for bad in (
        {"CORTEX_MODE": "prod"},
        {"CORTEX_HOST": "*"},
        {"CORTEX_HOST": ""},
        {"DATABASE_URL": "sqlite://"},
        {"SECURE_COOKIES": "false"},
    ):
        with pytest.raises(RuntimeError):
            settings(env | bad)


def test_private_signup(client, monkeypatch):  # noqa: F811
    from main import app

    monkeypatch.setattr(foundation, "PRODUCTION", True)
    monkeypatch.setattr(foundation, "SECURE", True)
    monkeypatch.setattr(foundation, "COOKIE", "__Host-cortex")
    assert client.get("auth/options").json() == {"registration": False}
    data = {"email": f"{uuid4()}@example.org", "password": uuid4().hex}
    assert client.post("auth/register", json=data).status_code == 403
    sessions = app.dependency_overrides[db.get_db]()
    try:
        provision(next(sessions), foundation.Credentials(**data))
    finally:
        sessions.close()
    response = client.post("auth/login", json=data)
    assert response.status_code == 200
    assert all(
        k in response.headers["set-cookie"]
        for k in ("__Host-cortex", "HttpOnly", "Secure", "SameSite=strict")
    )
    assert client.get("auth/me").json()["email"] == data["email"]


def test_document_child():
    with io.BytesIO() as stream:
        with ZipFile(stream, "w") as archive:
            archive.writestr(
                "word/document.xml",
                '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:p><w:t>Atlas</w:t></w:p></w:document>',
            )
        assert parse_bounded("notes.docx", stream.getvalue()) == "Atlas"
    with pytest.raises(ValueError):
        parse_bounded("invalid.pdf", b"broken")


def test_host_and_origin(client, monkeypatch):  # noqa: F811
    import main

    monkeypatch.setattr(main, "PRODUCTION", True)
    monkeypatch.setattr(main, "HOST", "memory.example.org")
    assert client.get("auth/me").status_code == 400
    headers = {"Host": "memory.example.org", "Origin": "https://other.example.org"}
    assert (
        client.post(
            "projects", json={"name": "disallowed"}, headers=headers
        ).status_code
        == 403
    )
    headers["Origin"] = "https://memory.example.org"
    assert (
        client.post("projects", json={"name": "allowed"}, headers=headers).status_code
        == 200
    )


def test_parser_timeout(monkeypatch):
    def timeout(*args, **kwargs):
        assert "DATABASE_URL" not in kwargs["env"]
        raise subprocess.TimeoutExpired("parser", 15)

    monkeypatch.setattr(subprocess, "run", timeout)
    with pytest.raises(ValueError):
        parse_bounded("slow.pdf", b"input")


def test_migration_roundtrip(tmp_path, monkeypatch):
    # Force a dedicated scratch file, even when the main test suite targets Postgres.
    target = create_engine(f"sqlite:///{tmp_path}/schema.db")
    monkeypatch.setattr(db, "engine", target)
    cfg = Config(str(Path(__file__).with_name("alembic.ini")))
    cfg.set_main_option("script_location", str(Path(__file__).with_name("migrations")))
    command.upgrade(cfg, "head")
    command.check(cfg)
    assert set(inspect(target).get_table_names()) == set(db.Base.metadata.tables) | {
        "alembic_version"
    }
    command.downgrade(cfg, "base")
    assert set(inspect(target).get_table_names()) == {"alembic_version"}
    command.upgrade(cfg, "head")
    target.dispose()

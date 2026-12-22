"""Durable ingestion queue. A lease and attempt number fence crashed workers."""

import logging
import os
import time
from pathlib import Path
from tempfile import gettempdir
from typing import Annotated

from fastapi import APIRouter, Form, HTTPException, UploadFile
from pydantic import BaseModel, ConfigDict
from sqlalchemy import ForeignKey, String, UniqueConstraint, select, update
from sqlalchemy.orm import Mapped, Session, mapped_column

from db import Base, audit, engine, new_id
from foundation import Database, Owner, owned_project
from memory import digest, owned, process_document

router = APIRouter()


class Job(Base):
    __tablename__ = "jobs"
    __table_args__ = (UniqueConstraint("user_id", "digest"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    project_id: Mapped[str | None] = mapped_column(ForeignKey("projects.id"))
    name: Mapped[str]
    digest: Mapped[str] = mapped_column(String(64))
    payload: Mapped[bytes | None] = mapped_column(deferred=True)
    status: Mapped[str] = mapped_column(default="queued")
    attempts: Mapped[int] = mapped_column(default=0)
    available: Mapped[float] = mapped_column(default=time.time, index=True)
    created: Mapped[int | None]
    source_id: Mapped[str | None] = mapped_column(ForeignKey("sources.id"))
    error: Mapped[str | None]


class Progress(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    status: str
    attempts: int
    created: int | None
    source_id: str | None
    error: str | None


@router.post("/jobs/ingest", response_model=Progress, status_code=202)
def enqueue(
    user: Owner,
    db: Database,
    file: UploadFile,
    project_id: Annotated[str | None, Form()] = None,
):
    if project_id:
        owned_project(db, user.id, project_id)
    name = (file.filename or "").replace("\\", "/").split("/")[-1][:240]
    if not name or "\0" in name:
        raise HTTPException(422, "Invalid name")
    data = file.file.read(2_000_001)
    if not 0 < len(data) <= 2_000_000:
        raise HTTPException(413, "Expected 1 byte to 2 MB")
    key = digest(project_id, name, data)
    row = db.scalar(select(Job).filter_by(user_id=user.id, digest=key))
    if row and row.status != "dead":
        return row
    if row:
        row.payload = data
        row.attempts = 0
        row.status = "queued"
        row.error = None
        row.available = time.time()
    else:
        row = Job(
            user_id=user.id, project_id=project_id, name=name, digest=key, payload=data
        )
        db.add(row)
    db.flush()
    audit(db, user.id, "ingestion queued", row.id)
    db.commit()
    return row


@router.get("/jobs/{key}", response_model=Progress)
def progress(key: str, user: Owner, db: Database):
    return owned(db, Job, user.id, key)


def run_one(target=engine):
    with Session(target, expire_on_commit=False) as db:
        eligible = (Job.status.in_(["queued", "running"]), Job.available <= time.time())
        candidate = db.scalar(
            select(Job.id)
            .where(*eligible)
            .order_by(Job.available)
            .limit(1)
            .with_for_update(skip_locked=True)
        )
        if not candidate:
            return False
        job = db.scalar(
            update(Job)
            .where(Job.id == candidate, *eligible)
            .values(
                status="running", attempts=Job.attempts + 1, available=time.time() + 300
            )
            .returning(Job)
        )
        if not job:
            return False
        attempt = job.attempts
        owner = job.user_id
        db.commit()
        lease = (Job.id == candidate, Job.status == "running", Job.attempts == attempt)
        try:
            if attempt > 3:
                raise HTTPException(503, "Worker lease expired")
            report = process_document(db, owner, job.project_id, job.name, job.payload)
            count = db.execute(
                update(Job)
                .where(*lease)
                .values(status="done", payload=None, error=None, **report.model_dump())
            ).rowcount
            if count:
                audit(db, owner, "ingestion completed", candidate)
                db.commit()
        except Exception as exc:
            db.rollback()
            permanent = isinstance(exc, HTTPException) or attempt >= 3
            state = "dead" if permanent else "queued"
            values = dict(
                status=state,
                available=time.time() + 2**attempt,
                error="Invalid document"
                if isinstance(exc, HTTPException) and exc.status_code == 422
                else "Processing failed",
            )
            if permanent:
                values["payload"] = None
            if db.execute(update(Job).where(*lease).values(**values)).rowcount:
                audit(db, owner, "ingestion " + state, candidate)
                db.commit()
            logging.warning(
                "ingest id=%s attempt=%s state=%s error=%s",
                candidate,
                attempt,
                state,
                type(exc).__name__,
            )
        return True


if __name__ == "__main__":
    heartbeat = Path(gettempdir()) / "cortex-worker"
    while True:
        worked = run_one()
        if os.getenv("CORTEX_WORKER_HEARTBEAT") == "1":
            heartbeat.touch()
        if not worked:
            time.sleep(1)

from typing import Annotated, Literal

from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import ForeignKey, String, UniqueConstraint, select, update
from sqlalchemy.orm import Mapped, mapped_column

from connect import Integration, authorize, visible
from db import Base, audit, new_id
from extract import analyze
from foundation import Database, Owner
from memory import create, owned, revise, source
from records import Draft, Edit, Memory, Text, now

router = APIRouter()


class Approval(Base):
    __tablename__ = "memory_approvals"
    __table_args__ = (UniqueConstraint("integration_id", "idempotency_key"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    integration_id: Mapped[str] = mapped_column(ForeignKey("integrations.id"))
    idempotency_key: Mapped[str] = mapped_column(String(128))
    memory_id: Mapped[str | None] = mapped_column(ForeignKey("memories.id"))
    expected_version: Mapped[int | None]
    content: Mapped[str]
    status: Mapped[str] = mapped_column(default="pending")
    created_at: Mapped[str] = mapped_column(default=now)


class Proposal(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    idempotency_key: str = Field(min_length=1, max_length=128, pattern=r"^[^\x00]+$")
    content: Text
    memory_id: str | None = None
    expected_version: int | None = Field(default=None, ge=1)


class Receipt(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    status: str


class Review(Receipt):
    integration_id: str
    memory_id: str | None
    expected_version: int | None
    created_at: str
    content: str


class Decision(BaseModel):
    approve: bool


def target(db, client, body):
    if not client.read:
        raise HTTPException(403, "Read permission required for revisions")
    row = owned(db, Memory, client.user_id, body.memory_id)
    if not visible(row.current) or row.project_id != client.project_id:
        raise HTTPException(404, "Record not found")
    if row.version != body.expected_version:
        raise HTTPException(409, "Stale proposal")
    return row


@router.post("/proposals/{tool}", response_model=Receipt)
def submit(
    tool: Literal["save_memory", "update_memory", "propose_memory_update"],
    body: Proposal,
    db: Database,
    authorization: Annotated[str, Header()] = "",
):
    client = authorize(db, authorization, tool, True)
    new = tool == "save_memory"
    if (body.memory_id is None) != new or (body.expected_version is None) != new:
        raise HTTPException(422, "Check target and version")
    old = db.scalar(
        select(Approval).filter_by(
            integration_id=client.id, idempotency_key=body.idempotency_key
        )
    )
    if old:
        if any(getattr(old, k) != v for k, v in body.model_dump().items()):
            raise HTTPException(409, "Key already used")
        db.commit()
        return old
    if not new:
        target(db, client, body)
    proposal = Approval(
        user_id=client.user_id, integration_id=client.id, **body.model_dump()
    )
    db.add(proposal)
    db.flush()
    audit(db, client.user_id, "proposal received", proposal.id)
    db.commit()
    return proposal


@router.get("/approvals", response_model=list[Review])
def pending(user: Owner, db: Database):
    return db.scalars(
        select(Approval).filter_by(user_id=user.id).order_by(Approval.created_at.desc())
    ).all()


@router.post("/approvals/{key}")
def review(key: str, decision: Decision, user: Owner, db: Database) -> dict[str, bool]:
    request = owned(db, Approval, user.id, key)
    client = owned(db, Integration, user.id, request.integration_id)
    status = "approved" if decision.approve else "rejected"
    if not db.execute(
        update(Approval)
        .where(Approval.id == key, Approval.status == "pending")
        .values(status=status)
    ).rowcount:
        raise HTTPException(409, "Already reviewed")
    if decision.approve:
        if client.revoked or not client.write:
            raise HTTPException(403, "Integration disabled")
        if request.memory_id:
            row = target(db, client, request)
            revise(
                db,
                user.id,
                row,
                Edit(
                    content=request.content, expected_version=request.expected_version
                ),
                "integration",
            )
        else:
            sensitive = analyze(request.content)["sensitivity"] == "sensitive"
            src, _ = source(
                db,
                user.id,
                client.project_id,
                "integration",
                client.name,
                request.content,
                request.content.encode(),
            )
            record = create(
                db,
                user.id,
                src,
                Draft(
                    content=request.content,
                    project_id=client.project_id,
                    shared=not sensitive,
                ),
            )
            audit(db, user.id, "proposal linked", key + "/" + record["id"])
    audit(db, user.id, "proposal " + status, key)
    db.commit()
    return {"ok": True}

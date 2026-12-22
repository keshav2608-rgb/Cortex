import secrets
from collections import deque
from datetime import date
from threading import Lock
from time import monotonic
from typing import Annotated, Literal

from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import ForeignKey, String, select
from sqlalchemy.orm import Mapped, mapped_column

from db import Base, audit, new_id
from foundation import Database, Owner, digest, owned_project
from memory import owned
from recall import rank
from records import Memory, now

router = APIRouter()


class Integration(Base):
    __tablename__ = "integrations"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    name: Mapped[str]
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"))
    key_hash: Mapped[str] = mapped_column(String(64), unique=True)
    read: Mapped[bool]
    write: Mapped[bool]
    revoked: Mapped[bool] = mapped_column(default=False)
    last_access: Mapped[str | None]


class Grant(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, from_attributes=True)
    name: str = Field(min_length=1, max_length=120, pattern=r"^[^\x00]+$")
    project_id: str
    read: bool
    write: bool = False


class Connection(Grant):
    id: str
    revoked: bool
    last_access: str | None


@router.get("/integrations", response_model=list[Connection])
def connections(user: Owner, db: Database):
    return db.scalars(select(Integration).filter_by(user_id=user.id)).all()


@router.post("/integrations")
def issue(grant: Grant, user: Owner, db: Database) -> dict[str, str]:
    owned_project(db, user.id, grant.project_id)
    if not (grant.read or grant.write):
        raise HTTPException(422, "Choose a permission")
    token = secrets.token_urlsafe(32)
    item = Integration(**grant.model_dump(), user_id=user.id, key_hash=digest(token))
    db.add(item)
    db.flush()
    audit(db, user.id, "integration created", item.id)
    db.commit()
    return {"key": token}


@router.delete("/integrations/{key}")
def revoke(key: str, user: Owner, db: Database) -> dict[str, bool]:
    row = owned(db, Integration, user.id, key)
    row.revoked = True
    audit(db, user.id, "integration revoked", row.id)
    db.commit()
    return {"ok": True}


ReadTool = Literal[
    "search_memory",
    "get_memory",
    "get_related_memories",
    "get_project_context",
    "get_timeline",
    "get_decisions",
    "search_entities",
    "get_memory_sources",
    "get_user_context",
]


class Call(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    query: str = Field(default="", max_length=1000)
    as_of: date | None = None
    memory_id: str | None = None


buckets = {}
lock = Lock()


def authorize(db, authorization, tool, write=False):
    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise HTTPException(401, "Bearer required")
    client = db.scalar(
        select(Integration).filter_by(key_hash=digest(token), revoked=False)
    )
    if client is None:
        raise HTTPException(401, "Invalid token")
    with lock:
        times = buckets.setdefault(client.id, deque())
        tick = monotonic()
        while times and times[0] < tick - 60:
            times.popleft()
        if len(times) >= 60:
            raise HTTPException(429, "Rate limited")
        times.append(tick)
    if not (client.write if write else client.read):
        raise HTTPException(403, "Permission denied")
    client.last_access = now()
    audit(db, client.user_id, tool, client.id)
    return client


def visible(row):
    return (
        row["status"] == "active" and row["shared"] and row["sensitivity"] == "normal"
    )


@router.post("/tools/{tool}")
def read_tool(
    tool: ReadTool,
    body: Call,
    db: Database,
    authorization: Annotated[str, Header()] = "",
) -> dict:
    client = authorize(db, authorization, tool)
    day = body.as_of.isoformat() if body.as_of else now()[:10]
    records = db.scalars(
        select(Memory.current).filter_by(
            user_id=client.user_id, project_id=client.project_id
        )
    )
    rows = [
        dict(r, conflicts=[])
        for r in records
        if visible(r)
        and (
            tool == "get_timeline"
            or (
                r["valid_from"] <= day
                and (not r["valid_until"] or r["valid_until"] > day)
            )
        )
    ]
    db.commit()
    if tool in ("get_memory", "get_memory_sources", "get_related_memories"):
        item = next((r for r in rows if r["id"] == body.memory_id), None)
        if not item:
            raise HTTPException(404, "Record not found")
        if tool == "get_memory_sources":
            return {"source_id": item["source_id"], "source_type": item["source_type"]}
        if tool == "get_memory":
            return {"memory": item}
        rows = [
            r
            for r in rows
            if r != item and set(item["entities"]).intersection(r["entities"])
        ]
    if tool == "search_memory":
        if not body.query:
            raise HTTPException(422, "Query required")
        rows = rank(rows, body.query, 20)
    if tool == "get_timeline":
        rows.sort(key=lambda r: r["valid_from"])
    if tool == "get_decisions":
        rows = [r for r in rows if "decision" in r["types"]]
    if tool == "search_entities":
        return {
            "entities": sorted(
                {
                    e
                    for r in rows
                    for e in r["entities"]
                    if body.query.casefold() in e.casefold()
                }
            )[:50]
        }
    return {"memories": rows[:50]}

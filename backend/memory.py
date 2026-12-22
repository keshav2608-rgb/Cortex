import hashlib
from typing import Annotated

from fastapi import APIRouter, Form, HTTPException, Query, Response, UploadFile
from pydantic import BaseModel, ValidationError
from sqlalchemy import select, update

from conflicts import annotate
from db import audit, new_id
from extract import SENSITIVE, analyze, split
from foundation import Database, Owner, owned_project
from parse_file import parse_bounded
from records import (
    Draft,
    Edit,
    Evidence,
    Memory,
    Snapshot,
    Source,
    SourceInfo,
    Version,
    now,
)

router = APIRouter()
Limit = Annotated[int, Query(ge=1, le=1000)]
Offset = Annotated[int, Query(ge=0)]


def owned(db, model, uid, key):
    row = db.scalar(select(model).filter_by(user_id=uid, id=key))
    if row is None:
        raise HTTPException(404, "Record not found")
    return row


def digest(project, kind, data):
    return hashlib.sha256(f"{project}/{kind}/".encode() + data).hexdigest()


def source(db, uid, project, kind, name, text, data):
    if project:
        owned_project(db, uid, project)
    key = digest(project, kind, data)
    old = db.scalar(select(Source).filter_by(user_id=uid, digest=key))
    if old:
        return old, False
    item = Source(
        user_id=uid,
        project_id=project,
        kind=kind,
        name=name,
        content=text,
        original=data,
        digest=key,
    )
    db.add(item)
    db.flush()
    return item, True


def validated(data):
    if SENSITIVE.search(data["title"]):
        data["sensitivity"] = "sensitive"
    try:
        Snapshot.model_validate(data)
    except ValidationError:
        raise HTTPException(422, "Check memory fields and validity interval") from None
    if data["shared"] and (
        not data["project_id"] or data["sensitivity"] == "sensitive"
    ):
        raise HTTPException(422, "Only non-sensitive project memories can be shared")
    return data


def create(db, uid, src, draft):
    fields = draft.model_dump(mode="json", exclude_none=True)
    claim = analyze(draft.content)
    stamp = now()
    claim.update(fields)
    claim["valid_from"] = claim.get("valid_from") or stamp[:10]
    claim.setdefault("valid_until", None)
    claim.setdefault("title", draft.content[:90].strip())
    claim.update(
        id=new_id(),
        source_id=src.id,
        project_id=src.project_id,
        source_type=src.kind,
        created_at=stamp,
        updated_at=stamp,
        version=1,
        status="active",
        conflicts=[],
        confidence=1.0 if src.kind == "manual" else 0.65,
    )
    validated(claim)
    db.add(
        Memory(
            id=claim["id"],
            user_id=uid,
            project_id=src.project_id,
            source_id=src.id,
            version=1,
            current=claim,
        )
    )
    db.flush()
    db.add(Version(memory_id=claim["id"], version=1, snapshot=claim))
    audit(db, uid, "memory created", claim["id"])
    return claim


def revise(db, uid, row, edit, origin="manual"):
    if row.version != edit.expected_version:
        raise HTTPException(409, "Refresh before editing")
    changes = edit.model_dump(
        mode="json", exclude_unset=True, exclude={"expected_version"}
    )
    claim = row.current.copy()
    if changes.get("content") and changes["content"] != claim["content"]:
        info = analyze(changes["content"])
        info.pop("valid_from")
        claim.update(info)
        claim.update(source_type=origin, confidence=1.0 if origin == "manual" else 0.65)
        if "title" not in changes:
            claim["title"] = changes["content"][:90].strip()
    claim.update(changes)
    claim.update(version=row.version + 1, updated_at=now())
    validated(claim)
    count = db.execute(
        update(Memory)
        .where(
            Memory.id == row.id,
            Memory.user_id == uid,
            Memory.version == edit.expected_version,
        )
        .values(version=claim["version"], current=claim)
    ).rowcount
    if not count:
        raise HTTPException(409, "Concurrent update")
    db.add(Version(memory_id=row.id, version=claim["version"], snapshot=claim))
    audit(db, uid, "memory " + (changes.get("status") or "updated"), row.id)
    return claim


@router.post("/memories", response_model=Snapshot)
def add(body: Draft, user: Owner, db: Database):
    src, _ = source(
        db,
        user.id,
        body.project_id,
        "manual",
        body.title or "Manual entry",
        body.content,
        body.content.encode(),
    )
    result = create(db, user.id, src, body)
    db.commit()
    return result


@router.get("/memories", response_model=list[Snapshot])
def browse(
    user: Owner,
    db: Database,
    limit: Limit = 100,
    offset: Offset = 0,
    project_id: str | None = None,
):
    stmt = select(Memory.current).where(Memory.user_id == user.id)
    if project_id:
        stmt = stmt.where(Memory.project_id == project_id)
    return annotate(
        db.scalars(
            stmt.order_by(Memory.current["updated_at"].as_string().desc(), Memory.id)
        )
    )[offset : offset + limit]


@router.get("/memories/{key}", response_model=Snapshot)
def read(key: str, user: Owner, db: Database):
    row = owned(db, Memory, user.id, key)
    peers = db.scalars(
        select(Memory.current).filter_by(user_id=user.id, project_id=row.project_id)
    )
    return next(r for r in annotate(peers) if r["id"] == key)


@router.patch("/memories/{key}", response_model=Snapshot)
def patch(key: str, body: Edit, user: Owner, db: Database):
    result = revise(db, user.id, owned(db, Memory, user.id, key), body)
    db.commit()
    return result


@router.get("/memories/{key}/versions", response_model=list[Snapshot])
def history(key: str, user: Owner, db: Database):
    owned(db, Memory, user.id, key)
    return db.scalars(
        select(Version.snapshot)
        .filter_by(memory_id=key)
        .order_by(Version.version.desc())
    ).all()


@router.get("/sources", response_model=list[SourceInfo])
def sources(user: Owner, db: Database, limit: Limit = 100, offset: Offset = 0):
    return db.scalars(
        select(Source)
        .filter_by(user_id=user.id)
        .order_by(Source.created_at.desc())
        .limit(limit)
        .offset(offset)
    ).all()


@router.get("/sources/{key}", response_model=Evidence)
def evidence(key: str, user: Owner, db: Database):
    return owned(db, Source, user.id, key)


@router.get("/sources/{key}/original", response_class=Response)
def download(key: str, user: Owner, db: Database):
    src = owned(db, Source, user.id, key)
    return Response(
        src.original,
        media_type="application/octet-stream",
        headers={
            "Content-Disposition": "attachment",
            "X-Content-Type-Options": "nosniff",
        },
    )


class Report(BaseModel):
    created: int
    source_id: str


@router.post("/ingest")
def ingest(
    user: Owner,
    db: Database,
    file: UploadFile,
    project_id: Annotated[str | None, Form()] = None,
) -> Report:
    data = file.file.read(2_000_001)
    if len(data) > 2_000_000:
        raise HTTPException(413, "2 MB maximum")
    name = (file.filename or "").replace("\\", "/").split("/")[-1][:240]
    if len(data) > 100_000:
        raise HTTPException(413, "Use /jobs/ingest for files larger than 100 KB")
    result = process_document(db, user.id, project_id, name, data)
    db.commit()
    return result


def process_document(db, uid, project_id, name, data):
    if project_id:
        owned_project(db, uid, project_id)
    try:
        text = parse_bounded(name, data)
        parts = list(dict.fromkeys(split(text)))
        if not parts:
            raise ValueError
    except ValueError:
        raise HTTPException(
            422, "Unsupported, unreadable or oversized document"
        ) from None
    src, fresh = source(db, uid, project_id, "document", name, text, data)
    if fresh:
        for piece in parts:
            create(db, uid, src, Draft(content=piece, project_id=project_id))
        audit(db, uid, "document ingested", src.id)
    return Report(created=len(parts) if fresh else 0, source_id=src.id)

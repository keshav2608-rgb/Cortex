"""Portable JSON exchange. Treat imported records as untrusted, private evidence."""

import base64
from collections import defaultdict
from datetime import UTC, datetime
from typing import Annotated, Literal
from uuid import UUID, uuid5

from fastapi import APIRouter, HTTPException
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import undefer

from db import Project, audit
from extract import SENSITIVE
from foundation import Database, Owner, ProjectOut
from memory import digest
from records import Memory, Snapshot, Source, Version

router = APIRouter()
Key = Annotated[str, Field(pattern=r"^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$")]


class ExchangeProject(ProjectOut):
    id: Key


class ExchangeSource(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: Key
    project_id: Key | None
    name: str = Field(min_length=1, max_length=255)
    kind: str = Field(min_length=1, max_length=100)
    content: str = Field(min_length=1, max_length=200_000)
    original_base64: str = Field(min_length=1, max_length=2_666_668)
    created_at: AwareDatetime


class ExchangeVersion(Snapshot):
    id: Key
    project_id: Key | None
    source_id: Key
    created_at: AwareDatetime
    updated_at: AwareDatetime
    conflicts: list[Key]


class Exchange(BaseModel):
    model_config = ConfigDict(extra="forbid")
    schema_version: Literal[1]
    owner_id: Key
    projects: list[ExchangeProject]
    sources: list[ExchangeSource]
    versions: list[ExchangeVersion]


class ImportReport(BaseModel):
    created: int
    duplicates: int


@router.post("/export")
def export_dataset(user: Owner, db: Database) -> Exchange:
    """Export only this account's data, including archived records and originals."""
    uid = user.id
    versions = db.scalars(
        select(Version.snapshot)
        .join(Memory)
        .where(Memory.user_id == uid)
        .order_by(Version.memory_id, Version.version)
    ).all()
    sources = [
        ExchangeSource(
            id=s.id,
            project_id=s.project_id,
            name=s.name,
            kind=s.kind,
            content=s.content,
            created_at=s.created_at,
            original_base64=base64.b64encode(s.original).decode("ascii"),
        )
        for s in db.scalars(
            select(Source).filter_by(user_id=uid).options(undefer(Source.original))
        )
    ]
    projects = db.scalars(select(Project).filter_by(user_id=uid)).all()
    bundle = Exchange(
        schema_version=1,
        owner_id=uid,
        projects=projects,
        sources=sources,
        versions=versions,
    )
    audit(db, uid, "memory exported", str(len(versions)))
    db.commit()
    return bundle


def require(condition):
    if not condition:
        raise HTTPException(
            422, "Invalid exchange source, reference or version history"
        )


def conflict():
    raise HTTPException(
        409, "Local records differ from this backup. No changes applied."
    )


def validated_histories(bundle: Exchange):
    now = datetime.now(UTC)
    projects = {p.id for p in bundle.projects}
    sources = {s.id: s for s in bundle.sources}
    require(
        len(projects) == len(bundle.projects) and len(sources) == len(bundle.sources)
    )
    require(
        all(
            s.created_at <= now and (not s.project_id or s.project_id in projects)
            for s in sources.values()
        )
    )
    histories = defaultdict(list)
    for row in bundle.versions:
        require(row.updated_at <= now)
        require(
            all(
                "\x00" not in value
                for value in [
                    row.title,
                    row.source_type,
                    row.subject,
                    row.predicate,
                    row.object,
                    *row.entities,
                ]
            )
        )
        require(
            row.source_id in sources
            and row.project_id == sources[row.source_id].project_id
        )
        history = histories[row.id]
        require(row.version == len(history) + 1 and row.created_at <= row.updated_at)
        if history:
            previous = history[-1]
            require(
                previous.created_at == row.created_at
                and previous.source_id == row.source_id
                and previous.updated_at <= row.updated_at
            )
        history.append(row)
    for row in bundle.versions:
        require(
            all(
                key in histories
                and key != row.id
                and histories[key][0].project_id == row.project_id
                for key in row.conflicts
            )
        )
    return histories


def local_rows(db, model, uid, ids):
    statement = select(model).where(model.user_id == uid, model.id.in_(ids))
    if model is Source:
        statement = statement.options(undefer(Source.original))
    return {row.id: row for row in db.scalars(statement)}


def restore_snapshot(row, mapped):
    record = row.model_dump(mode="json")
    record.update(
        id=mapped(row.id),
        project_id=mapped(row.project_id),
        source_id=mapped(row.source_id),
        conflicts=[mapped(key) for key in row.conflicts],
        shared=False,
        source_type="imported",
        created_at=row.created_at.astimezone(UTC).isoformat(),
        updated_at=row.updated_at.astimezone(UTC).isoformat(),
    )
    if SENSITIVE.search(
        " ".join(
            [
                row.title,
                row.content,
                row.subject,
                row.predicate,
                row.object,
                *row.entities,
            ]
        )
    ):
        record["sensitivity"] = "sensitive"
    return record


@router.post("/import")
def import_dataset(
    bundle: Exchange, user: Owner, db: Database, apply: bool = False
) -> ImportReport:
    """Validate the entire dataset. Only insert absent records when apply=true."""
    uid = user.id
    histories = validated_histories(bundle)

    def mapped(key):
        # Rebase all links together when copying between accounts on one server.
        return (
            key if key is None or uid == bundle.owner_id else str(uuid5(UUID(uid), key))
        )

    existing_projects = local_rows(
        db, Project, uid, [mapped(p.id) for p in bundle.projects]
    )
    existing_sources = local_rows(
        db, Source, uid, [mapped(s.id) for s in bundle.sources]
    )
    existing_memories = local_rows(db, Memory, uid, [mapped(k) for k in histories])
    local_history = defaultdict(list)
    if existing_memories:
        for version in db.scalars(
            select(Version)
            .join(Memory)
            .where(Memory.user_id == uid, Memory.id.in_(existing_memories.keys()))
            .order_by(Version.memory_id, Version.version)
        ):
            local_history[version.memory_id].append(
                restore_snapshot(
                    ExchangeVersion.model_validate(version.snapshot), lambda k: k
                )
            )
    projects, sources, memories, versions = [], [], [], []
    for item in bundle.projects:
        key = mapped(item.id)
        old = existing_projects.get(key)
        if old:
            if (old.name, old.description) != (item.name, item.description):
                conflict()
        else:
            projects.append(
                Project(
                    id=key, user_id=uid, name=item.name, description=item.description
                )
            )
    digests = set()
    for src in bundle.sources:
        try:
            original = base64.b64decode(src.original_base64, validate=True)
        except ValueError:
            raise HTTPException(422, "Malformed original") from None
        require(
            0 < len(original) <= 2_000_000
            and "\x00" not in src.content + src.name + src.kind
        )
        key, project = mapped(src.id), mapped(src.project_id)
        old = existing_sources.get(key)
        if old:
            if (
                old.project_id,
                old.content,
                old.original,
                old.name,
                old.created_at,
            ) != (
                project,
                src.content,
                original,
                src.name,
                src.created_at.astimezone(UTC).isoformat(),
            ):
                conflict()
            continue
        kind = "imported"
        # A manual note and a document may legitimately have identical bytes.
        fingerprint = digest(project, kind + "/" + key, original)
        if fingerprint in digests:
            conflict()
        digests.add(fingerprint)
        sources.append(
            Source(
                id=key,
                user_id=uid,
                project_id=project,
                kind=kind,
                name=src.name,
                content=src.content,
                original=original,
                digest=fingerprint,
                created_at=src.created_at.astimezone(UTC).isoformat(),
            )
        )
    if digests and db.scalar(
        select(Source.id).where(Source.user_id == uid, Source.digest.in_(digests))
    ):
        conflict()
    for key, history in histories.items():
        snapshots = [restore_snapshot(row, mapped) for row in history]
        old = existing_memories.get(mapped(key))
        if old:
            if local_history[old.id] != snapshots:
                conflict()
            continue
        head = snapshots[-1]
        memories.append(
            Memory(
                id=head["id"],
                user_id=uid,
                project_id=head["project_id"],
                source_id=head["source_id"],
                version=head["version"],
                current=head,
            )
        )
        versions.extend(
            Version(memory_id=head["id"], version=s["version"], snapshot=s)
            for s in snapshots
        )
    if apply:
        for batch in (projects, sources, memories, versions):
            db.add_all(batch)
            db.flush()
        audit(db, uid, "memory imported", str(len(memories)))
        db.commit()
    return ImportReport(created=len(memories), duplicates=len(existing_memories))

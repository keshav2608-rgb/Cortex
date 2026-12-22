"""Read-only temporal projection. Every edge points to one memory revision."""

from collections import defaultdict, deque
from datetime import UTC, date, datetime
from typing import Annotated
from unicodedata import normalize
from uuid import NAMESPACE_URL, uuid5

from fastapi import APIRouter, HTTPException, Query
from pydantic import AwareDatetime, BaseModel

from foundation import Database, Owner

router = APIRouter()


def canonical(value: str) -> str:
    return normalize("NFC", " ".join(value.split()).casefold())


def claims(rows):
    for row in rows:
        if row["status"] == "active" and row["predicate"].strip():
            left, right = canonical(row["subject"]), canonical(row["object"])
            if left and right:
                yield row, (row["project_id"], left), (row["project_id"], right)


def expand(rows: list[dict], seeds: list[dict], limit: int) -> list[dict]:
    """Extend authorized, time-filtered hits by up to two adjacent assertions.

    Traverse both directions without reversing the actual assertion in evidence.
    Re-read each seed from the eligible set, never from user-submitted data.
    """
    eligible = {r["id"]: r for r in rows if r["status"] == "active"}
    hits = {r["id"]: eligible[r["id"]] for r in seeds if r["id"] in eligible}
    if not hits or len(hits) >= limit:
        return list(hits.values())[: max(0, limit)]

    incident = defaultdict(list)
    frontier = deque()
    for row, left, right in claims(eligible.values()):
        incident[left].append((row, right))
        incident[right].append((row, left))
        if row["id"] in hits:
            frontier.extend([(left, 1), (right, 1)])

    visited = set()
    while frontier and len(hits) < limit:
        node, depth = frontier.popleft()
        if node in visited:
            continue
        visited.add(node)
        for item, other in incident[node]:
            if item["id"] in hits:
                continue
            hits[item["id"]] = item
            if len(hits) == limit:
                break
            if depth < 2:
                frontier.append((other, depth + 1))
    return list(hits.values())


class Node(BaseModel):
    id: str
    project_id: str | None
    label: str


class Edge(BaseModel):
    id: str
    source: str
    target: str
    predicate: str
    memory_id: str
    source_id: str
    source_type: str
    confidence: float
    version: int
    created_at: datetime
    updated_at: datetime
    valid_from: date
    valid_until: date | None
    status: str


class Graph(BaseModel):
    nodes: list[Node]
    edges: list[Edge]
    total: int


class Filters(BaseModel):
    project_id: str | None = None
    as_of: date | None = None
    known_at: AwareDatetime | None = None


def project(db, uid, filters, limit, offset, entity=None):
    from recall import snapshots, valid

    day = filters.as_of or datetime.now(UTC).date()
    rows = snapshots(db, uid, filters.project_id, filters.known_at)
    rows.sort(key=lambda r: (r["valid_from"], r["id"]), reverse=True)
    nodes = {}
    edges = []
    total = 0
    for row, left, right in claims(rows):
        if not valid(row, day, day):
            continue
        source, target = (
            str(uuid5(NAMESPACE_URL, f"cortex/{uid}/{pid}/{name}"))
            for pid, name in (left, right)
        )
        if entity is not None and entity not in (source, target):
            continue
        total += 1
        if not offset < total <= offset + limit:
            continue
        for key, label in [(source, row["subject"]), (target, row["object"])]:
            nodes.setdefault(
                key, Node(id=key, label=label, project_id=row["project_id"])
            )
        edges.append(
            Edge.model_validate(
                {
                    **row,
                    "source": source,
                    "target": target,
                    "memory_id": row["id"],
                    "id": f"{row['id']}/{row['version']}",
                }
            )
        )
    if entity is not None and not total:
        raise HTTPException(404, "Entity not found")
    return Graph(nodes=list(nodes.values()), edges=edges, total=total)


Limit = Annotated[int, Query(ge=1, le=1000)]
Offset = Annotated[int, Query(ge=0)]


@router.get("/graph")
def graph(
    user: Owner,
    db: Database,
    project_id: str | None = None,
    as_of: date | None = None,
    known_at: AwareDatetime | None = None,
    limit: Limit = 100,
    offset: Offset = 0,
) -> Graph:
    filters = Filters(project_id=project_id, as_of=as_of, known_at=known_at)
    return project(db, user.id, filters, limit, offset)


@router.get("/entities/{entity_id}/relationships")
def relationships(
    entity_id: str,
    user: Owner,
    db: Database,
    project_id: str | None = None,
    as_of: date | None = None,
    known_at: AwareDatetime | None = None,
    limit: Limit = 100,
    offset: Offset = 0,
) -> Graph:
    filters = Filters(project_id=project_id, as_of=as_of, known_at=known_at)
    return project(db, user.id, filters, limit, offset, entity_id)

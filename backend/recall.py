"""Hybrid ranking over authorized snapshots. SQL remains the source of evidence."""

import calendar
import logging
import math
import os
import re
from collections import Counter
from datetime import UTC, date, datetime
from typing import Annotated

import httpx
from fastapi import APIRouter, HTTPException, Query
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field
from sqlalchemy import select

from conflicts import annotate
from foundation import Database, Owner, owned_project
from records import Kind, Memory, Snapshot, Version

router = APIRouter()
logger = logging.getLogger("uvicorn.error")
STOP = frozenset(
    """
the a an is am are be been was were which what who why how when where does do did
my our this that these those for in on from of to with it and or by about at as
you tell me we have had show project using use uses used
""".split()  # noqa: SIM905
)

# Sparse concept coordinates. Synonyms have the same direction; narrower terms
# also receive their own coordinate so exact technology names retain specificity.
SYNONYMS = (
    "database databases db datastore storage persistence",
    "postgresql postgres pg",
    "decision decisions decide decided chose choose chosen selected selection rationale",
    "deploy deployed deployment deployments release rollout publish shipping",
    "failure failed outage incident crash errors error",
    "authentication auth login signin identity",
    "migration migrate migrated switch switched replaced move moved",
    "procedure instructions steps guide workflow runbook",
    "company organization business employer",
    "engineer engineers developer developers programmer",
    "client customer customers clients",
    "cost price budget pricing expenses",
    "meeting meetings discussion discussed sync",
    "performance speed latency throughput",
    "technology framework stack frameworks",
)
ALIASES = {word: group.split()[0] for group in SYNONYMS for word in group.split()}
PARENTS = {
    word: category
    for category, words in {
        "database": "postgresql sqlite mongodb mysql redis oracle mariadb neo4j qdrant dynamodb",
        "technology": "fastapi django react flask nextjs angular vue",
        "language": "python typescript javascript rust java ruby golang",
    }.items()
    for word in words.split()
}


def words(text):
    return [w for w in re.findall(r"[\w]+", text.casefold()) if w not in STOP]


def concepts(tokens):
    vector = Counter()
    for word in tokens:
        canonical = ALIASES.get(word, word)
        vector[canonical] += 1
        if canonical in PARENTS:
            vector[PARENTS[canonical]] += 0.7
    norm = math.hypot(*vector.values()) or 1
    return {key: value / norm for key, value in vector.items()}


def remote_scores(rows, query):
    """Opt-in provider. Do not submit private records even on owner searches."""
    url = os.getenv("CORTEX_EMBEDDING_URL", "")
    model = os.getenv("CORTEX_EMBEDDING_MODEL")
    secret = os.getenv("CORTEX_EMBEDDING_KEY")
    if not url.startswith("https://") or not model:
        raise HTTPException(503, "Remote embeddings unavailable")
    indexes = [
        i
        for i, row in enumerate(rows)
        if row.get("shared") and row.get("sensitivity") == "normal"
    ]
    if len(indexes) > 100:
        raise HTTPException(422, "Narrow the selection for remote embedding")
    if not indexes:
        return {}
    inputs = [query] + [rows[i]["content"][:2000] for i in indexes]
    try:
        response = httpx.post(
            url,
            json={"model": model, "input": inputs},
            headers={"Authorization": f"Bearer {secret}"} if secret else {},
            timeout=10,
        )
        response.raise_for_status()
        vectors = {}
        for item in response.json()["data"]:
            vector = item["embedding"]
            norm = math.hypot(*vector)
            if not math.isfinite(norm) or not norm:
                raise ValueError
            vectors[item["index"]] = [value / norm for value in vector]
        return {
            i: sum(a * b for a, b in zip(vectors[0], vectors[j], strict=True))
            for j, i in enumerate(indexes, 1)
        }
    except (httpx.HTTPError, KeyError, ValueError, TypeError, OverflowError):
        raise HTTPException(502, "Embedding request failed") from None


def rank(rows: list[dict], query: str, limit: int = 20, *, remote=False) -> list[dict]:
    """Fuse saturating BM25, sparse concept cosine and optional dense cosine."""
    if not rows:
        return []
    tokens = set(words(query))
    if not tokens:
        return []
    q = concepts(tokens)
    docs = [Counter(words(f"{row.get('title', '')} {row['content']}")) for row in rows]
    df = Counter(key for doc in docs for key in doc if key in tokens)
    avg = sum(doc.total() for doc in docs) / len(rows) or 1
    dense = remote_scores(rows, query) if remote else {}
    scores = []
    for i, doc in enumerate(docs):
        length_factor = 1.2 * (0.25 + 0.75 * doc.total() / avg)
        lexical = sum(
            math.log(1 + (len(rows) - df[w] + 0.5) / (df[w] + 0.5))
            * doc[w]
            * 2.2
            / (doc[w] + length_factor)
            for w in tokens
            if w in doc
        )
        vector = concepts(doc.elements())
        similarity = sum(v * vector.get(k, 0) for k, v in q.items())
        semantic = dense.get(i, 0)
        if semantic >= 0.5 or similarity > 0 or lexical:
            score = lexical / (1 + lexical) + similarity + max(0, semantic)
            scores.append((score, i))
    scores.sort(key=lambda pair: -pair[0])
    return [rows[i] for _, i in scores[:limit]]


class Search(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    query: str = Field(min_length=1, max_length=1000)
    project_id: str | None = None
    as_of: date | None = None
    known_at: AwareDatetime | None = None
    limit: int = Field(20, ge=1, le=100)
    type: Kind | None = None
    remote: bool = False
    multi_hop: bool = False


class Answer(BaseModel):
    answer: str
    sources: list[Snapshot]


def snapshots(db, uid, project=None, known_at=None):
    if project is not None:
        owned_project(db, uid, project)
    stmt = select(Memory.current)
    if known_at:
        stmt = select(Version.snapshot).join(Memory).order_by(Version.version.desc())
    stmt = stmt.where(Memory.user_id == uid)
    if project is not None:
        stmt = stmt.where(Memory.project_id == project)
    selected = {}
    for row in db.scalars(stmt):
        if known_at and datetime.fromisoformat(row["updated_at"]) > known_at:
            continue
        selected.setdefault(row["id"], row)
    return annotate(r for r in selected.values() if r["status"] == "active")


def window(body):
    """An explicit date wins. A named month and year search the whole month."""
    if body.as_of:
        return body.as_of, body.as_of
    match = re.search(r"\b\d{4}-\d{2}-\d{2}\b", body.query)
    if match:
        try:
            day = date.fromisoformat(match.group())
        except ValueError:
            raise HTTPException(422, "Invalid query date") from None
        return day, day
    for month in range(1, 13):
        match = re.search(
            rf"\b{calendar.month_name[month]}\s+([1-9]\d{{3}})\b",
            body.query,
            re.IGNORECASE,
        )
        if match:
            year = int(match[1])
            return date(year, month, 1), date(
                year, month, calendar.monthrange(year, month)[1]
            )
    today = datetime.now(UTC).date()
    return today, today


def valid(row, first, last):
    return date.fromisoformat(row["valid_from"]) <= last and (
        not row["valid_until"] or date.fromisoformat(row["valid_until"]) > first
    )


def retrieve(body, user, db):
    if body.known_at and body.remote:
        raise HTTPException(422, "Historical revisions require local retrieval")
    first, last = window(body)
    rows = [
        row
        for row in snapshots(db, user.id, body.project_id, body.known_at)
        if valid(row, first, last) and (not body.type or body.type in row["types"])
    ]
    results = rank(rows, body.query, body.limit, remote=body.remote)
    if body.multi_hop:
        from graph import expand

        results = expand(rows, results[:3], body.limit)
    logger.info(
        "recall candidates=%s results=%s remote=%s",
        len(rows),
        len(results),
        body.remote,
    )
    return results


@router.post("/memories/search", response_model=list[Snapshot])
def search(body: Search, user: Owner, db: Database):
    return retrieve(body, user, db)


@router.post("/chat")
def chat(body: Search, user: Owner, db: Database) -> Answer:
    rows = retrieve(body, user, db)[:6]
    if not rows:
        return Answer(
            answer="I found no matching evidence in the selected memories.", sources=[]
        )
    lines = []
    for i, row in enumerate(rows, 1):
        label = {"manual": "User statement", "document": "Document extract"}.get(
            row["source_type"], "External assertion"
        )
        if row["conflicts"]:
            label += " · unresolved conflict"
        lines.append(f"[{i}] {label} ({row['valid_from']})\n{row['content']}")
    return Answer(answer="\n\n".join(lines), sources=rows)


Page = Annotated[int, Query(ge=1, le=1000)]
Offset = Annotated[int, Query(ge=0)]


@router.get("/projects/{project_id}/context", response_model=list[Snapshot])
def context(
    project_id: str,
    user: Owner,
    db: Database,
    as_of: date | None = None,
    known_at: AwareDatetime | None = None,
    limit: Page = 100,
    offset: Offset = 0,
):
    day = as_of or datetime.now(UTC).date()
    rows = [
        row
        for row in snapshots(db, user.id, project_id, known_at)
        if valid(row, day, day) and row["sensitivity"] == "normal"
    ]
    rows.sort(key=lambda r: (r["importance"], r["updated_at"]), reverse=True)
    return rows[offset : offset + limit]


@router.get("/projects/{project_id}/timeline", response_model=list[Snapshot])
def timeline(
    project_id: str,
    user: Owner,
    db: Database,
    known_at: AwareDatetime | None = None,
    limit: Page = 100,
    offset: Offset = 0,
):
    rows = snapshots(db, user.id, project_id, known_at)
    rows.sort(key=lambda r: (r["valid_from"], r["created_at"], r["id"]))
    return rows[offset : offset + limit]

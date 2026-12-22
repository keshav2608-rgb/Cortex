"""Owner-initiated maintenance. Only the coordinator has access to the database."""

import re
from collections import defaultdict
from datetime import UTC, datetime, timedelta
from time import perf_counter
from typing import Literal, TypedDict

from fastapi import APIRouter, HTTPException
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from conflicts import annotate
from db import audit, new_id
from foundation import Database, Owner, owned_project
from records import Memory

router = APIRouter()


class Maintenance(BaseModel):
    model_config = ConfigDict(extra="forbid")
    project_id: str = Field(min_length=1, max_length=36)
    retention_days: int = Field(default=365, ge=1, le=36500)


class Reference(BaseModel):
    memory_id: str
    version: int
    source_id: str


class Suggestion(BaseModel):
    text: str
    evidence: list[Reference]


class Review(BaseModel):
    run_id: str
    status: Literal["review_required", "no_suggestions"]
    summaries: list[Suggestion]
    gaps: list[Suggestion]
    archive_candidates: list[Suggestion]


class State(TypedDict, total=False):
    rows: list[dict]
    today: str
    cutoff: str
    summaries: list[dict]
    gaps: list[dict]
    archive_candidates: list[dict]


def suggestion(text, *rows):
    return {
        "text": text,
        "evidence": [
            {"memory_id": r["id"], "version": r["version"], "source_id": r["source_id"]}
            for r in rows
        ],
    }


def current(state):
    for row in state["rows"]:
        if row["valid_from"] <= state["today"] and (
            not row["valid_until"] or row["valid_until"] > state["today"]
        ):
            yield row


def consolidate(state: State):
    groups = defaultdict(list)
    for row in current(state):
        if row["subject"] and row["predicate"] and row["object"]:
            groups[row["subject"].casefold()].append(row)
    summaries = []
    for group in groups.values():
        if len(group) < 2:
            continue
        facts = sorted(
            {
                r["predicate"].replace("_", " ").lower() + " " + r["object"]
                for r in group
            }
        )
        summary = f"{group[0]['subject']} — reported claims include " + ", ".join(facts)
        summaries.append(suggestion(summary, *group))
    return {"summaries": summaries}


def reflect(state: State):
    gaps = []
    for row in current(state):
        if "decision" in row["types"] and not re.search(
            r"\b(because|due to|reason|rationale|so that|in order to)\b",
            row["content"],
            re.IGNORECASE,
        ):
            gaps.append(
                suggestion(
                    "Check whether the decision has a documented rationale.", row
                )
            )
        if row["conflicts"]:
            gaps.append(
                suggestion("Review competing evidence before using this claim.", row)
            )
    return {"gaps": gaps}


def retention(state: State):
    return {
        "archive_candidates": [
            suggestion(
                "Validity ended outside the retention window. Review for archival.", row
            )
            for row in state["rows"]
            if row["valid_until"]
            and row["valid_until"] <= state["cutoff"]
            and "decision" not in row["types"]
            and not row["conflicts"]
        ]
    }


def build():
    graph = StateGraph(State)
    previous = START
    for node in (consolidate, reflect, retention):
        graph.add_node(node.__name__, node)
        graph.add_edge(previous, node.__name__)
        previous = node.__name__
    graph.add_edge(previous, END)
    return graph


workflow = build()


@router.post("/memories/consolidate")
def review(body: Maintenance, user: Owner, db: Database) -> Review:
    """Return suggestions only. Owner actions use the ordinary version-checked editor."""
    owned_project(db, user.id, body.project_id)
    rows = db.scalars(
        select(Memory.current)
        .where(
            Memory.user_id == user.id,
            Memory.project_id == body.project_id,
            Memory.current["status"].as_string() == "active",
        )
        .order_by(Memory.id)
        .limit(501)
    ).all()
    if len(rows) > 500:
        raise HTTPException(
            422, "Interactive review supports up to 500 active memories"
        )
    today = datetime.now(UTC).date()
    state = State(
        rows=annotate(rows),
        today=today.isoformat(),
        cutoff=(today - timedelta(days=body.retention_days)).isoformat(),
    )
    run_id = new_id()
    target = f"{body.project_id}/{run_id}"
    # Request-local checkpoint storage limits the lifetime of copied evidence.
    runner = workflow.compile(checkpointer=InMemorySaver())
    results = {}
    started = perf_counter()
    try:
        for event in runner.stream(
            state, {"configurable": {"thread_id": run_id}}, stream_mode="updates"
        ):
            for node, output in event.items():
                results.update(output)
                elapsed = round(1000 * (perf_counter() - started))
                audit(db, user.id, f"agent {node} completed in {elapsed}ms", target)
                started = perf_counter()
        result = Review(
            run_id=run_id,
            status="review_required" if any(results.values()) else "no_suggestions",
            **results,
        )
    except Exception:  # noqa: BLE001 - sanitize workflow failures at the API boundary
        audit(db, user.id, "maintenance failed", target)
        db.commit()
        raise HTTPException(500, "Maintenance could not finish") from None
    db.commit()
    return result

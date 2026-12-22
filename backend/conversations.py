"""Private local chat history. Stream complete evidence units to the client."""

import json
from typing import Annotated

from fastapi import APIRouter, Query
from fastapi.responses import StreamingResponse
from sqlalchemy import JSON, ForeignKey, String, delete, select
from sqlalchemy.orm import Mapped, mapped_column

from db import Base, audit, new_id
from foundation import Database, Owner
from recall import Answer, Search, chat
from records import now

router = APIRouter()


class Conversation(Base):
    __tablename__ = "conversations"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    created_at: Mapped[str] = mapped_column(default=now)
    turn: Mapped[dict] = mapped_column(JSON)


class Turn(Answer):
    query: str
    project_id: str | None


@router.get("/chat/history", response_model=list[Turn])
def history(
    user: Owner,
    db: Database,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
):
    return db.scalars(
        select(Conversation.turn)
        .filter_by(user_id=user.id)
        .order_by(Conversation.created_at.desc())
        .offset(offset)
        .limit(limit)
    ).all()


@router.delete("/chat/history")
def clear(user: Owner, db: Database) -> dict[str, bool]:
    db.execute(delete(Conversation).where(Conversation.user_id == user.id))
    audit(db, user.id, "chat history cleared", user.id)
    db.commit()
    return {"ok": True}


@router.post(
    "/chat/stream",
    response_class=StreamingResponse,
    responses={200: {"content": {"text/event-stream": {}}}},
)
def stream(body: Search, user: Owner, db: Database):
    answer = chat(body, user, db)
    turn = Turn(query=body.query, project_id=body.project_id, **answer.model_dump())
    db.add(Conversation(user_id=user.id, turn=turn.model_dump(mode="json")))
    db.commit()

    def events():
        for line in turn.answer.splitlines(keepends=True):
            yield "event: evidence\ndata: " + json.dumps(line) + "\n\n"
        yield "event: complete\ndata: " + turn.model_dump_json() + "\n\n"

    return StreamingResponse(
        events(), media_type="text/event-stream", headers={"X-Accel-Buffering": "no"}
    )

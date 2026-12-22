from typing import Literal

from cryptography.exceptions import InvalidKey
from cryptography.hazmat.primitives.kdf.argon2 import Argon2id
from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field, SecretStr
from sqlalchemy import delete, select

from connect import Integration
from conversations import Conversation
from db import Audit, LoginSession, Project, User, audit
from foundation import COOKIE, SECURE, Database, Owner, guard_login, hash_password
from jobs import Job
from proposals import Approval
from records import Memory, Source, Version

router = APIRouter(dependencies=[Depends(guard_login)])


class PasswordChange(BaseModel):
    password: SecretStr = Field(max_length=256)
    new_password: SecretStr = Field(min_length=12, max_length=256)


class Erasure(BaseModel):
    password: SecretStr = Field(max_length=256)
    confirmation: Literal["DELETE"]


def reauthenticate(db, user, password, response):
    current = db.scalar(
        select(User.password_hash).where(User.id == user.id).with_for_update()
    )
    if not current:
        raise HTTPException(401, "Session expired")
    try:
        Argon2id.verify_phc_encoded(password.get_secret_value().encode(), current)
    except InvalidKey:
        raise HTTPException(403, "Invalid password") from None
    db.execute(delete(LoginSession).where(LoginSession.user_id == user.id))
    response.delete_cookie(COOKIE, secure=SECURE, httponly=True, samesite="strict")


@router.post("/auth/password")
def change(
    body: PasswordChange, user: Owner, db: Database, response: Response
) -> dict[str, bool]:
    reauthenticate(db, user, body.password, response)
    user.password_hash = hash_password(body.new_password.get_secret_value().encode())
    audit(db, user.id, "password changed", user.id)
    db.commit()
    return {"ok": True}


@router.delete("/auth/account")
def erase(
    body: Erasure, user: Owner, db: Database, response: Response
) -> dict[str, bool]:
    reauthenticate(db, user, body.password, response)
    ids = select(Memory.id).filter_by(user_id=user.id)
    db.execute(delete(Version).where(Version.memory_id.in_(ids)))
    for table in (
        Conversation,
        Job,
        Approval,
        Integration,
        Memory,
        Source,
        Project,
        Audit,
    ):
        db.execute(delete(table).where(table.user_id == user.id))
    db.delete(user)
    db.commit()
    return {"ok": True}

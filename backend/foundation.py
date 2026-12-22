"""Owner authentication and tenant-scoped project administration."""

import hashlib
import os
import secrets
import time
from collections import OrderedDict, deque
from datetime import UTC, datetime, timedelta
from threading import Lock
from typing import Annotated

from cryptography.exceptions import InvalidKey
from cryptography.hazmat.primitives.kdf.argon2 import Argon2id
from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from db import Audit, LoginSession, Project, User, audit, get_db
from settings import PRODUCTION

router = APIRouter()
Database = Annotated[Session, Depends(get_db)]
SECURE = PRODUCTION or os.getenv("SECURE_COOKIES", "").lower() in {"true", "1", "yes"}
COOKIE = "__Host-cortex" if SECURE else "cortex"
LIFETIME = 86400
attempts: OrderedDict[str, deque] = OrderedDict()
attempt_lock = Lock()


class Credentials(BaseModel):
    email: str = Field(
        max_length=254, pattern=r"^[^@\s\x00]+@[^@\s\x00]+\.[^@\s\x00]+$"
    )
    password: SecretStr = Field(min_length=12, max_length=256)

    @field_validator("email")
    @classmethod
    def normalize(cls, value: str) -> str:
        return value.lower()


class Profile(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    email: str


class ProjectBody(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    name: str = Field(min_length=1, max_length=120, pattern=r"^[^\x00]+$")
    description: str = Field(default="", max_length=4000, pattern=r"^[^\x00]*$")


class ProjectOut(ProjectBody):
    model_config = ConfigDict(from_attributes=True)
    id: str


class EventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    action: str
    target: str
    created_at: datetime

    @field_validator("created_at")
    @classmethod
    def utc(cls, value: datetime) -> datetime:
        return value if value.tzinfo else value.replace(tzinfo=UTC)


def check_mutation(request: Request):
    if (
        request.method not in {"GET", "HEAD", "OPTIONS"}
        and request.headers.get("x-cortex") != "1"
    ):
        raise HTTPException(403, "Missing X-Cortex header")


def guard_login(request: Request):
    check_mutation(request)
    key = request.client.host if request.client else "unknown"
    now = time.monotonic()
    with attempt_lock:
        recent = attempts.setdefault(key, deque())
        attempts.move_to_end(key)
        if len(attempts) > 10000:
            attempts.popitem(last=False)
        while recent and recent[0] <= now - 60:
            recent.popleft()
        if len(recent) >= 30:
            raise HTTPException(429, "Try again in a minute")
        recent.append(now)


def digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def current_user(request: Request, db: Database) -> User:
    token = request.cookies.get(COOKIE)
    if not token:
        raise HTTPException(401, "Sign in required")
    check_mutation(request)
    user = db.scalar(
        select(User)
        .join(LoginSession)
        .where(
            LoginSession.token_hash == digest(token),
            LoginSession.expires_at > datetime.now(UTC),
        )
    )
    if user is None:
        raise HTTPException(401, "Session expired")
    return user


Owner = Annotated[User, Depends(current_user)]


def owned_project(db: Session, user_id: str, project_id: str) -> Project:
    project = db.scalar(select(Project).filter_by(user_id=user_id, id=project_id))
    if project is None:
        raise HTTPException(404, "Project not found")
    return project


def hash_password(password: bytes) -> str:
    return Argon2id(
        salt=secrets.token_bytes(16),
        length=32,
        iterations=3,
        lanes=1,
        memory_cost=32768,
    ).derive_phc_encoded(password)


def sign_in(db: Session, user: User, response: Response, action: str) -> User:
    token = secrets.token_urlsafe(32)
    now = datetime.now(UTC)
    db.execute(delete(LoginSession).where(LoginSession.expires_at <= now))
    db.add(
        LoginSession(
            user_id=user.id,
            token_hash=digest(token),
            expires_at=now + timedelta(seconds=LIFETIME),
        )
    )
    audit(db, user.id, action, user.id)
    db.commit()
    response.set_cookie(
        COOKIE, token, max_age=LIFETIME, secure=SECURE, httponly=True, samesite="strict"
    )
    return user


@router.get("/auth/options")
def options() -> dict[str, bool]:
    return {"registration": not PRODUCTION}


@router.post(
    "/auth/register", dependencies=[Depends(guard_login)], response_model=Profile
)
def register(body: Credentials, db: Database, response: Response):
    if PRODUCTION:
        raise HTTPException(403, "Contact the server operator for an account")
    user = User(
        email=body.email,
        password_hash=hash_password(body.password.get_secret_value().encode()),
    )
    db.add(user)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Account unavailable") from None
    return sign_in(db, user, response, "registered")


@router.post("/auth/login", dependencies=[Depends(guard_login)], response_model=Profile)
def login(body: Credentials, db: Database, response: Response):
    user = db.scalar(select(User).filter_by(email=body.email).with_for_update())
    password = body.password.get_secret_value().encode()
    if user is None:
        hash_password(password)
        raise HTTPException(401, "Invalid email or password")
    try:
        Argon2id.verify_phc_encoded(password, user.password_hash)
    except InvalidKey:
        raise HTTPException(401, "Invalid email or password") from None
    return sign_in(db, user, response, "logged in")


@router.get("/auth/me", response_model=Profile)
def me(user: Owner):
    return user


@router.post("/auth/logout")
def logout(
    user: Owner, db: Database, request: Request, response: Response
) -> dict[str, bool]:
    db.execute(
        delete(LoginSession).where(
            LoginSession.token_hash == digest(request.cookies[COOKIE])
        )
    )
    audit(db, user.id, "logged out", user.id)
    db.commit()
    response.delete_cookie(COOKIE, secure=SECURE, httponly=True, samesite="strict")
    return {"ok": True}


@router.get("/health")
def health(db: Database) -> dict[str, str]:
    db.scalar(select(1))
    return {"status": "ok"}


@router.get("/projects", response_model=list[ProjectOut])
def projects(
    user: Owner,
    db: Database,
    limit: Annotated[int, Query(ge=1, le=1000)] = 100,
    offset: Annotated[int, Query(ge=0)] = 0,
):
    return db.scalars(
        select(Project)
        .filter_by(user_id=user.id)
        .order_by(Project.name, Project.id)
        .limit(limit)
        .offset(offset)
    ).all()


@router.post("/projects", response_model=ProjectOut)
def create_project(body: ProjectBody, user: Owner, db: Database):
    project = Project(user_id=user.id, **body.model_dump())
    db.add(project)
    db.flush()
    audit(db, user.id, "project created", project.id)
    db.commit()
    return project


@router.patch("/projects/{project_id}", response_model=ProjectOut)
def edit_project(project_id: str, body: ProjectBody, user: Owner, db: Database):
    project = owned_project(db, user.id, project_id)
    project.name = body.name
    if "description" in body.model_fields_set:
        project.description = body.description
    audit(db, user.id, "project updated", project.id)
    db.commit()
    return project


@router.get("/audit", response_model=list[EventOut])
def events(
    user: Owner,
    db: Database,
    limit: Annotated[int, Query(ge=1, le=1000)] = 100,
    offset: Annotated[int, Query(ge=0)] = 0,
):
    return db.scalars(
        select(Audit)
        .filter_by(user_id=user.id)
        .order_by(Audit.created_at.desc(), Audit.id)
        .limit(limit)
        .offset(offset)
    ).all()

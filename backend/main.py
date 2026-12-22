import logging
import time
from collections import Counter
from uuid import uuid4

from fastapi import Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from starlette.middleware.trustedhost import TrustedHostMiddleware

import account
import connect
import conversations
import exchange
import exports
import graph
import jobs
import memory
import packages
import proposals
import providers
import recall
import workflows
from conflicts import annotate
from db import Project, User, get_db
from foundation import current_user, router
from records import Memory
from settings import HOST, PRODUCTION

app = FastAPI(
    title="Cortex", version="1.0", openapi_url=None if PRODUCTION else "/openapi.json"
)
if PRODUCTION:
    app.add_middleware(
        TrustedHostMiddleware, allowed_hosts=[HOST, "127.0.0.1"], www_redirect=False
    )
prefix = "/api/v1"
app.include_router(router, prefix=prefix)
app.include_router(conversations.router, prefix=prefix)
app.include_router(packages.router, prefix=prefix)
app.include_router(jobs.router, prefix=prefix)
app.include_router(exchange.router, prefix=prefix)
app.include_router(graph.router, prefix=prefix)
app.include_router(account.router, prefix=prefix)
app.include_router(exports.router, prefix=prefix)
app.include_router(providers.router, prefix=prefix)

app.include_router(memory.router, prefix=prefix)
app.include_router(recall.router, prefix=prefix)
app.include_router(connect.router, prefix=prefix)
app.include_router(proposals.router, prefix=prefix)
app.include_router(workflows.router, prefix=prefix)


@app.exception_handler(RequestValidationError)
async def invalid_request(request, exc):
    return JSONResponse({"detail": "Invalid request fields"}, 422)


@app.exception_handler(IntegrityError)
async def conflict(request, exc):
    return JSONResponse({"detail": "Conflicting record"}, 409)


@app.middleware("http")
async def trace(request: Request, call_next):
    if PRODUCTION and request.url.path != "/api/v1/health":
        if request.headers.get("host", "").lower().split(":")[0] != HOST:
            return JSONResponse({"detail": "Invalid host"}, 400)
        if request.method not in {"GET", "HEAD", "OPTIONS"}:
            origin = request.headers.get("origin")
            if origin and origin not in {f"https://{HOST}", f"https://{HOST}:443"}:
                return JSONResponse({"detail": "Invalid origin"}, 403)
    started = time.monotonic()
    request_id = uuid4().hex
    response = await call_next(request)
    response.headers["X-Request-ID"] = request_id
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    logging.getLogger("uvicorn.error").info(
        "request_id=%s method=%s route=%s status=%s duration_ms=%.1f",
        request_id,
        request.method,
        getattr(request.scope.get("route"), "path", "-"),
        response.status_code,
        1000 * (time.monotonic() - started),
    )
    return response


class Dashboard(BaseModel):
    projects: int
    memories: int
    integrations: int
    pending: int
    categories: dict[str, int]
    conflicts: int
    growth: dict[str, int]


@app.get(prefix + "/dashboard", response_model=Dashboard)
def dashboard(
    user: User = Depends(current_user), db: Session = Depends(get_db)
) -> dict:
    projects = db.scalar(
        select(func.count()).select_from(Project).where(Project.user_id == user.id)
    )
    rows = db.scalars(select(Memory.current).filter_by(user_id=user.id)).all()
    active = annotate(r for r in rows if r["status"] == "active")
    return dict(
        projects=projects,
        memories=len(active),
        pending=db.scalar(
            select(func.count())
            .select_from(proposals.Approval)
            .filter_by(user_id=user.id, status="pending")
        ),
        integrations=db.scalar(
            select(func.count())
            .select_from(connect.Integration)
            .filter_by(user_id=user.id, revoked=False)
        ),
        categories=Counter(t for r in active for t in r["types"]),
        conflicts=sum(bool(r["conflicts"]) for r in active),
        growth=Counter(r["created_at"][:10] for r in rows),
    )

from datetime import UTC, date, datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import JSON, ForeignKey, LargeBinary, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from db import Base, new_id


def now():
    return datetime.now(UTC).isoformat()


class Source(Base):
    __tablename__ = "sources"
    __table_args__ = (UniqueConstraint("user_id", "digest"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    project_id: Mapped[str | None] = mapped_column(ForeignKey("projects.id"))
    name: Mapped[str]
    kind: Mapped[str]
    content: Mapped[str]
    original: Mapped[bytes] = mapped_column(LargeBinary, deferred=True)
    digest: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[str] = mapped_column(default=now)


class Memory(Base):
    __tablename__ = "memories"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    project_id: Mapped[str | None] = mapped_column(
        ForeignKey("projects.id"), index=True
    )
    source_id: Mapped[str] = mapped_column(ForeignKey("sources.id"))
    version: Mapped[int]
    current: Mapped[dict] = mapped_column(JSON)


class Version(Base):
    __tablename__ = "memory_versions"
    memory_id: Mapped[str] = mapped_column(
        ForeignKey("memories.id", ondelete="CASCADE"), primary_key=True
    )
    version: Mapped[int] = mapped_column(primary_key=True)
    snapshot: Mapped[dict] = mapped_column(JSON)


Kind = Literal["semantic", "episodic", "procedural", "decision"]
Status = Literal["active", "archived"]
Text = Annotated[str, Field(min_length=1, max_length=16000, pattern=r"^[^\x00]+$")]
Title = Annotated[str, Field(min_length=1, max_length=240, pattern=r"^[^\x00]+$")]
Types = Annotated[list[Kind], Field(min_length=1, max_length=4)]


class Draft(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    content: Text
    title: Title | None = None
    types: Types | None = None
    project_id: str | None = None
    valid_from: date | None = None
    valid_until: date | None = None
    shared: bool = False


class Edit(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    expected_version: int = Field(ge=1)
    content: Text | None = None
    title: Title | None = None
    types: Types | None = None
    valid_from: date | None = None
    valid_until: date | None = None
    shared: bool | None = None
    status: Status | None = None

    @model_validator(mode="after")
    def check_fields(self):
        if any(
            getattr(self, k) is None for k in self.model_fields_set - {"valid_until"}
        ):
            raise ValueError("Only valid_until can be cleared")
        return self


class Snapshot(Draft):
    id: str
    source_id: str
    source_type: str
    title: Title
    types: Types
    subject: str
    predicate: str
    object: str
    entities: list[str]
    created_at: datetime
    updated_at: datetime
    valid_from: date
    status: Status
    version: int = Field(ge=1)
    confidence: float = Field(ge=0, le=1)
    importance: float = Field(ge=0, le=1)
    conflicts: list[str]
    sensitivity: Literal["normal", "sensitive"]

    @model_validator(mode="after")
    def interval(self):
        if self.valid_until and self.valid_until <= self.valid_from:
            raise ValueError("Empty interval")
        return self


class SourceInfo(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    project_id: str | None
    name: str
    kind: str
    created_at: str


class Evidence(SourceInfo):
    content: str

"""SQLAlchemy tables.

These types exist only in the persistence layer. The domain never imports
SQLAlchemy, and these rows are translated to and from domain contracts by
``persistence.mapping`` so a schema change cannot silently reshape the domain.
"""

from datetime import datetime
from typing import Any

from sqlalchemy import (
    JSON,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    MetaData,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

# Explicit names keep Alembic autogenerate stable across backends; SQLite in
# particular cannot drop an unnamed constraint.
NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)


class WorkflowRow(Base):
    __tablename__ = "workflows"

    workflow_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    user_request: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(40), index=True)
    current_stage: Mapped[str] = mapped_column(String(40))
    attempt: Mapped[int] = mapped_column(Integer, default=1)
    max_attempts: Mapped[int] = mapped_column(Integer, default=3)

    repository_path: Mapped[str | None] = mapped_column(String(1000), default=None)
    base_branch: Mapped[str | None] = mapped_column(String(200), default=None)
    task_branch: Mapped[str | None] = mapped_column(String(200), default=None)
    worktree_path: Mapped[str | None] = mapped_column(String(1000), default=None)
    commit_sha: Mapped[str | None] = mapped_column(String(40), default=None)

    # Reports are stored as JSON documents: they are validated Pydantic
    # contracts, and normalising them into tables would buy nothing but joins.
    task_specification: Mapped[dict[str, Any] | None] = mapped_column(
        JSON, default=None
    )
    investigation_report: Mapped[dict[str, Any] | None] = mapped_column(
        JSON, default=None
    )
    implementation_report: Mapped[dict[str, Any] | None] = mapped_column(
        JSON, default=None
    )
    review_report: Mapped[dict[str, Any] | None] = mapped_column(JSON, default=None)
    final_summary: Mapped[dict[str, Any] | None] = mapped_column(JSON, default=None)

    escalation_reason: Mapped[str | None] = mapped_column(Text, default=None)
    cancel_reason: Mapped[str | None] = mapped_column(Text, default=None)
    last_error_code: Mapped[str | None] = mapped_column(String(60), default=None)
    last_error: Mapped[str | None] = mapped_column(Text, default=None)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    started_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), default=None
    )
    finished_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), default=None
    )

    steps: Mapped[list["StepRow"]] = relationship(
        back_populates="workflow",
        cascade="all, delete-orphan",
    )
    events: Mapped[list["EventRow"]] = relationship(
        back_populates="workflow",
        cascade="all, delete-orphan",
    )
    stage_profiles: Mapped[list["RunStageProfileRow"]] = relationship(
        cascade="all, delete-orphan",
    )


class StepRow(Base):
    __tablename__ = "workflow_steps"

    step_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    workflow_id: Mapped[str] = mapped_column(
        ForeignKey("workflows.workflow_id", ondelete="CASCADE"),
        index=True,
    )
    stage: Mapped[str] = mapped_column(String(40))
    role: Mapped[str] = mapped_column(String(40))
    attempt: Mapped[int] = mapped_column(Integer, default=1)
    status: Mapped[str] = mapped_column(String(40), index=True)

    provider: Mapped[str | None] = mapped_column(String(40), default=None)
    model: Mapped[str | None] = mapped_column(String(200), default=None)
    tier: Mapped[str | None] = mapped_column(String(40), default=None)
    routing_reason: Mapped[str | None] = mapped_column(Text, default=None)
    execution_mode: Mapped[str] = mapped_column(String(20), default="automatic")
    requested_effort: Mapped[str] = mapped_column(String(20), default="automatic")
    effective_effort: Mapped[str] = mapped_column(String(20), default="automatic")
    session_id: Mapped[str | None] = mapped_column(String(200), default=None)

    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), default=None
    )
    duration_ms: Mapped[int] = mapped_column(Integer, default=0)

    error_code: Mapped[str | None] = mapped_column(String(60), default=None)
    error_message: Mapped[str | None] = mapped_column(Text, default=None)

    workflow: Mapped[WorkflowRow] = relationship(back_populates="steps")


class EventRow(Base):
    __tablename__ = "workflow_events"
    __table_args__ = (
        # The stream is replayed by (workflow, sequence); reconnection with a
        # Last-Event-ID is a range scan over this index.
        Index("ix_workflow_events_workflow_sequence", "workflow_id", "sequence"),
    )

    sequence: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    event_id: Mapped[str] = mapped_column(String(36), unique=True)
    workflow_id: Mapped[str] = mapped_column(
        ForeignKey("workflows.workflow_id", ondelete="CASCADE"),
        index=True,
    )
    event_type: Mapped[str] = mapped_column(String(60), index=True)
    stage: Mapped[str | None] = mapped_column(String(40), default=None)
    role: Mapped[str | None] = mapped_column(String(40), default=None)
    source: Mapped[str] = mapped_column(String(40), default="system")
    message: Mapped[str] = mapped_column(Text)
    data: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    artifact_ids: Mapped[list[str]] = mapped_column(JSON, default=list)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    workflow: Mapped[WorkflowRow] = relationship(back_populates="events")


class ArtifactRow(Base):
    __tablename__ = "artifacts"

    artifact_id: Mapped[str] = mapped_column(String(200), primary_key=True)
    workflow_id: Mapped[str] = mapped_column(
        ForeignKey("workflows.workflow_id", ondelete="CASCADE"),
        index=True,
    )
    artifact_type: Mapped[str] = mapped_column(String(60), index=True)
    created_by: Mapped[str] = mapped_column(String(40))
    agent_role: Mapped[str | None] = mapped_column(String(40), default=None)
    location: Mapped[str] = mapped_column(String(1000))
    content_type: Mapped[str] = mapped_column(String(200), default="application/json")
    size_bytes: Mapped[int] = mapped_column(Integer, default=0)
    sha256: Mapped[str | None] = mapped_column(String(64), default=None)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    extra: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)


class ApprovalRow(Base):
    __tablename__ = "approvals"

    approval_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    workflow_id: Mapped[str] = mapped_column(
        ForeignKey("workflows.workflow_id", ondelete="CASCADE"),
        index=True,
    )
    approval_type: Mapped[str] = mapped_column(String(60))
    stage: Mapped[str] = mapped_column(String(40))
    step_id: Mapped[str | None] = mapped_column(String(36), default=None)
    status: Mapped[str] = mapped_column(String(40), index=True)

    message: Mapped[str] = mapped_column(Text)
    summary: Mapped[str | None] = mapped_column(Text, default=None)
    risks: Mapped[list[str]] = mapped_column(JSON, default=list)
    artifact_ids: Mapped[list[str]] = mapped_column(JSON, default=list)
    requested_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    decision: Mapped[str | None] = mapped_column(String(40), default=None)
    decided_by: Mapped[str | None] = mapped_column(String(200), default=None)
    comment: Mapped[str | None] = mapped_column(Text, default=None)
    decided_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), default=None
    )


class ProviderSessionRow(Base):
    __tablename__ = "provider_sessions"
    __table_args__ = (
        UniqueConstraint("workflow_id", "provider", "agent_role", "session_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    session_id: Mapped[str] = mapped_column(String(200), index=True)
    workflow_id: Mapped[str] = mapped_column(
        ForeignKey("workflows.workflow_id", ondelete="CASCADE"),
        index=True,
    )
    provider: Mapped[str] = mapped_column(String(40))
    model: Mapped[str] = mapped_column(String(200))
    agent_role: Mapped[str] = mapped_column(String(40))
    status: Mapped[str] = mapped_column(String(40), default="active")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    last_used_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    extra: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)


class UsageRow(Base):
    __tablename__ = "provider_usage"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    workflow_id: Mapped[str] = mapped_column(
        ForeignKey("workflows.workflow_id", ondelete="CASCADE"),
        index=True,
    )
    step_id: Mapped[str | None] = mapped_column(String(36), default=None)
    provider: Mapped[str] = mapped_column(String(40), index=True)
    model: Mapped[str] = mapped_column(String(200))
    tier: Mapped[str | None] = mapped_column(String(40), default=None)
    execution_mode: Mapped[str] = mapped_column(String(20), default="automatic")
    requested_effort: Mapped[str] = mapped_column(String(20), default="automatic")
    effective_effort: Mapped[str] = mapped_column(String(20), default="automatic")
    succeeded: Mapped[int] = mapped_column(Integer, default=1)

    duration_ms: Mapped[int] = mapped_column(Integer, default=0)
    turns: Mapped[int] = mapped_column(Integer, default=0)
    input_tokens: Mapped[int | None] = mapped_column(Integer, default=None)
    output_tokens: Mapped[int | None] = mapped_column(Integer, default=None)
    cached_input_tokens: Mapped[int | None] = mapped_column(Integer, default=None)
    reasoning_output_tokens: Mapped[int | None] = mapped_column(Integer, default=None)
    cost_usd: Mapped[float | None] = mapped_column(Float, default=None)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class RunStageProfileRow(Base):
    __tablename__ = "run_stage_profiles"
    __table_args__ = (UniqueConstraint("workflow_id", "stage"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    workflow_id: Mapped[str] = mapped_column(
        ForeignKey("workflows.workflow_id", ondelete="CASCADE"),
        index=True,
    )
    stage: Mapped[str] = mapped_column(String(40))
    mode: Mapped[str] = mapped_column(String(20))
    requested_provider: Mapped[str | None] = mapped_column(String(40), default=None)
    requested_model: Mapped[str | None] = mapped_column(String(200), default=None)
    requested_effort: Mapped[str] = mapped_column(String(20), default="automatic")
    effective_provider: Mapped[str | None] = mapped_column(String(40), default=None)
    effective_model: Mapped[str | None] = mapped_column(String(200), default=None)
    effective_effort: Mapped[str] = mapped_column(String(20), default="automatic")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

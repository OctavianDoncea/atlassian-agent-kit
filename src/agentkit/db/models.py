from __future__ import annotations
import enum
import uuid
from datetime import datetime
from decimal import Decimal
from sqlalchemy import Boolean, DateTime, Enum, ForeignKey, Index, Integer, Numeric, String, Text, UniqueConstraint, Uuid, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql.expression import null
from pgvector.sqlalchemy import Vector
from agentkit.db.session import Base

class IntegrationType(str, enum.Enum):
    jira = 'jira'
    confluence = 'confluence'


class Integration(Base):
    __tablename__ = 'integrations'

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(120), unique=True, index=True, nullable=False)
    type: Mapped[IntegrationType] = mapped_column(Enum(IntegrationType, name='integration_type'), nullable=False)
    base_url: Mapped[str | None] = mapped_column(String(500))
    cloud_id: Mapped[str | None] = mapped_column(String(120))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)
    
    tools: Mapped[list[ToolSchema]] = relationship(back_populates='integration', cascade='all, delete-orphan')

    def __repr__(self) -> str:
        return f'<Integration {self.name} ({self.type.value})>'


class ToolSchema(Base):
    __tablename__ = 'tool_schemas'
    __table_args__ = (UniqueConstraint('integration_id', 'tool_name', 'version', name='uq_tool_schema'),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    integration_id: Mapped[uuid.UUID] = mapped_column(ForeignKey('integrations.id', ondelete='CASCADE'), index=True, nullable=False)
    tool_name: Mapped[str] = mapped_column(String(200), nullable=False)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    description_variant: Mapped[str | None] = mapped_column(String(60))
    description: Mapped[str] = mapped_column(Text, nullable=False)
    json_schema: Mapped[dict] = mapped_column(JSONB, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    integration: Mapped[Integration] = relationship(back_populates='tools')
    eval_runs: Mapped[list[EvalRun]] = relationship(back_populates='tool_schema', cascade='all, delete-orphan')


class EvalRun(Base):
    __tablename__ = 'eval_runs'
    __table_args__ = (Index('ix_eval_runs_schema_created', 'tool_schema_id', 'created_at'),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    tool_schema_id: Mapped[uuid.UUID] = mapped_column(ForeignKey('tool_schemas.id', ondelete='CASCADE'), nullable=False)
    prompt: Mapped[str] = mapped_column(Text, nullable=False)
    expected_tool: Mapped[str] = mapped_column(String(200), nullable=False)
    expected_params: Mapped[dict | None] = mapped_column(JSONB)
    actual_tool: Mapped[str | None] = mapped_column(String(200))
    actual_params: Mapped[dict | None] = mapped_column(JSONB)
    passed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    judge_provider: Mapped[str | None] = mapped_column(String(120))
    judge_reasoning: Mapped[str | None] = mapped_column(Text)
    duration_ms: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    tool_schema: Mapped[ToolSchema] = relationship(back_populates='eval_runs')


class OAuthToken(Base):
    __tablename__ = 'oauth_tokens'

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    cloud_id: Mapped[str] = mapped_column(String(120), unique=True, index=True, nullable=False)
    site_url: Mapped[str] = mapped_column(String(500), nullable=False)
    access_token: Mapped[str] = mapped_column(Text, nullable=False)
    refresh_token: Mapped[str] = mapped_column(Text, nullable=False)
    scope: Mapped[str | None] = mapped_column(Text)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)

    def __repr__(self) -> str:
        return f'<OAuthToken cloud={self.cloud_id} expires_at={self.expires_at}>'


class PageSnapshot(Base):
    __tablename__ = 'page_snapshots'
    __table_args__ = (UniqueConstraint('space_key', 'page_id', name='uq_snapshot_page'),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    integration_id: Mapped[uuid.UUID] = mapped_column(ForeignKey('integrations.id', ondelete='CASCADE'), index=True, nullable=False)
    space_key: Mapped[str] = mapped_column(String(60), index=True, nullable=False)
    page_id: Mapped[str] = mapped_column(String(60), nullable=False)
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    markdown: Mapped[str] = mapped_column(Text, nullable=False)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    synced_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)


class LLMUsage(Base):
    __tablename__ = 'llm_usage'
    __table_args__ = (Index('ix_llm_usage_purpose_created', 'purpose', 'created_at'),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    purpose: Mapped[str] = mapped_column(String(60), index=True, nullable=False)
    model: Mapped[str] = mapped_column(String(120), nullable=False)
    ref: Mapped[str | None] = mapped_column(String(200))
    input_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    output_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    cost_usd: Mapped[Decimal] = mapped_column(Numeric(12, 8), nullable=False, default=0)
    estimated: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    duration_ms: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class DocumentChunk(Base):
    __tablename__ = 'document_chunks'
    __table_args__ = (
        Index('uq_document_chunks_hash', 'content_hash', unique=True),
        Index('ix_document_chunks_hnsw', 'embedding', postgresql_using='hnsw', postgresql_ops={'embedding': 'vector_cosine_ops'}),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    source: Mapped[str] = mapped_column(String(300), index=True, nullable=False)
    page: Mapped[int | None] = mapped_column(Integer)
    chunk_index: Mapped[int] = mapped_column(Integer, nullable=False)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    token_count: Mapped[int] = mapped_column(Integer, nullable=False, server_default='0')
    embedding: Mapped[Vector] = mapped_column(Vector(768), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class ActionStatus(str, enum.Enum):
    pending = 'pending'
    approved = 'approved'
    executed = 'executed'
    rejected = 'rejected'
    expired = 'expired'


class PendingAction(Base):
    __tablename__ = 'pending_actions'
    __table_args__ = (Index('ix_pending_actions_status_created', 'status', 'created_at'),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    session_id: Mapped[str | None] = mapped_column(String(64), index=True)
    tool_name: Mapped[str] = mapped_column(String(200), nullable=False)
    arguments: Mapped[dict] = mapped_column(JSONB, nullable=False)
    auth_mode: Mapped[str] = mapped_column(String(20), nullable=False, default='basic')
    prompt: Mapped[str | None] = mapped_column(Text)
    status: Mapped[ActionStatus] = mapped_column(Enum(ActionStatus, name='action-status'), default=ActionStatus.pending, nullable=False)
    decided_by: Mapped[str | None] = mapped_column(String(120))
    decision_note: Mapped[str | None] = mapped_column(Text)
    result: Mapped[dict | None] = mapped_column(JSONB)
    error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    executed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class WebhookEvent(Base):
    __tablename__ = 'webhook_events'
    __table_args__ = (UniqueConstraint('dedupe_key', name='uq_webhook_dedupe'), Index('ix_webhook_events_status_received', 'status', 'received_at'),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    provider: Mapped[str] = mapped_column(String(60), nullable=False, default='atlassian')
    event_type: Mapped[str] = mapped_column(String(120), nullable=False, default='unknown')
    dedupe_key: Mapped[str] = mapped_column(String(64), nullable=False)
    signature_status: Mapped[str] = mapped_column(String(20), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    payload: Mapped[str | None] = mapped_column(JSONB)
    error: Mapped[str | None] = mapped_column(Text)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    proceessed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class JiraIssueCache(Base):
    __tablename__ = 'jira_issue_cache'

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    issue_key: Mapped[str] = mapped_column(String(60), unique=True, index=True, nullable=False)
    issue_id: Mapped[str | None] = mapped_column(String(60))
    summary: Mapped[str | None] = mapped_column(String(500))
    status: Mapped[str | None] = mapped_column(String(120))
    priority: Mapped[str | None] = mapped_column(String(120))
    issue_type: Mapped[str | None] = mapped_column(String(120))
    assignee: Mapped[str | None] = mapped_column(String(200))
    raw_fields: Mapped[dict | None] = mapped_column(JSONB)
    event_updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    synced_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)
import uuid
from datetime import datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base
from app.models.types import InetType, JSONType, PortableUUID, StringArrayType, new_uuid


class ResearchProject(Base):
    __tablename__ = "research_projects"

    id: Mapped[uuid.UUID] = mapped_column(PortableUUID(), primary_key=True, default=new_uuid)
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        PortableUUID(), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by: Mapped[uuid.UUID] = mapped_column(PortableUUID(), ForeignKey("users.id"), nullable=False)
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )


class SavedItem(Base):
    __tablename__ = "saved_items"

    id: Mapped[uuid.UUID] = mapped_column(PortableUUID(), primary_key=True, default=new_uuid)
    project_id: Mapped[uuid.UUID] = mapped_column(
        PortableUUID(), ForeignKey("research_projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    workspace_id: Mapped[uuid.UUID] = mapped_column(PortableUUID(), nullable=False)
    document_id: Mapped[uuid.UUID] = mapped_column(
        PortableUUID(), ForeignKey("legal_documents.id", ondelete="CASCADE"), nullable=False
    )
    chunk_id: Mapped[uuid.UUID | None] = mapped_column(PortableUUID(), nullable=True)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by: Mapped[uuid.UUID] = mapped_column(PortableUUID(), ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class ResearchQuery(Base):
    __tablename__ = "research_queries"

    id: Mapped[uuid.UUID] = mapped_column(PortableUUID(), primary_key=True, default=new_uuid)
    project_id: Mapped[uuid.UUID | None] = mapped_column(
        PortableUUID(), ForeignKey("research_projects.id", ondelete="SET NULL"), nullable=True
    )
    workspace_id: Mapped[uuid.UUID] = mapped_column(PortableUUID(), nullable=False, index=True)
    user_id: Mapped[uuid.UUID] = mapped_column(PortableUUID(), ForeignKey("users.id"), nullable=False)
    query_type: Mapped[str] = mapped_column(
        String(16), CheckConstraint("query_type IN ('SEARCH','ANSWER','RESEARCH')"), nullable=False
    )
    query_text: Mapped[str] = mapped_column(Text, nullable=False)
    filters: Mapped[dict] = mapped_column(JSONType, default=dict, nullable=False)
    options: Mapped[dict] = mapped_column(JSONType, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class ResearchRun(Base):
    __tablename__ = "research_runs"

    id: Mapped[uuid.UUID] = mapped_column(PortableUUID(), primary_key=True, default=new_uuid)
    research_query_id: Mapped[uuid.UUID] = mapped_column(
        PortableUUID(), ForeignKey("research_queries.id", ondelete="CASCADE"), nullable=False
    )
    workspace_id: Mapped[uuid.UUID] = mapped_column(PortableUUID(), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(32), default="QUEUED", nullable=False)
    state_snapshot: Mapped[dict] = mapped_column(JSONType, default=dict, nullable=False)
    plan: Mapped[dict] = mapped_column(JSONType, default=dict, nullable=False)
    llm_model: Mapped[str] = mapped_column(String(200), nullable=False)
    embedding_model: Mapped[str] = mapped_column(String(200), nullable=False)
    reranker_model: Mapped[str] = mapped_column(String(200), nullable=False)
    prompt_versions: Mapped[dict] = mapped_column(JSONType, default=dict, nullable=False)
    parameters: Mapped[dict] = mapped_column(JSONType, default=dict, nullable=False)
    token_usage: Mapped[dict] = mapped_column(JSONType, default=dict, nullable=False)
    cost_estimate_usd: Mapped[float | None] = mapped_column(Numeric(10, 4), nullable=True)
    error: Mapped[dict | None] = mapped_column(JSONType, nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class AgentRun(Base):
    __tablename__ = "agent_runs"

    id: Mapped[uuid.UUID] = mapped_column(PortableUUID(), primary_key=True, default=new_uuid)
    research_run_id: Mapped[uuid.UUID] = mapped_column(
        PortableUUID(), ForeignKey("research_runs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    agent_name: Mapped[str] = mapped_column(
        String(32),
        CheckConstraint(
            "agent_name IN ('planner','case_research','precedent_analysis','legal_reasoning','citation_auditor')"
        ),
        nullable=False,
    )
    subquestion_id: Mapped[str | None] = mapped_column(Text, nullable=True)
    attempt: Mapped[int] = mapped_column(SmallInteger, default=1, nullable=False)
    status: Mapped[str] = mapped_column(String(16), default="PENDING", nullable=False)
    input_data: Mapped[dict] = mapped_column("input", JSONType, default=dict, nullable=False)
    output_data: Mapped[dict] = mapped_column("output", JSONType, default=dict, nullable=False)
    tool_calls: Mapped[list] = mapped_column(JSONType, default=list, nullable=False)
    langfuse_trace_id: Mapped[str | None] = mapped_column(Text, nullable=True)
    tokens_in: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    tokens_out: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    error: Mapped[dict | None] = mapped_column(JSONType, nullable=True)


class EvidenceItem(Base):
    __tablename__ = "evidence_items"
    __table_args__ = (UniqueConstraint("research_run_id", "evidence_key", name="uq_run_evidence_key"),)

    id: Mapped[uuid.UUID] = mapped_column(PortableUUID(), primary_key=True, default=new_uuid)
    research_run_id: Mapped[uuid.UUID] = mapped_column(
        PortableUUID(), ForeignKey("research_runs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    evidence_key: Mapped[str] = mapped_column(String(16), nullable=False)
    chunk_id: Mapped[uuid.UUID] = mapped_column(
        PortableUUID(), ForeignKey("document_chunks.id", ondelete="CASCADE"), nullable=False
    )
    document_version_id: Mapped[uuid.UUID] = mapped_column(
        PortableUUID(), ForeignKey("document_versions.id", ondelete="CASCADE"), nullable=False
    )
    quote_char_start: Mapped[int | None] = mapped_column(Integer, nullable=True)
    quote_char_end: Mapped[int | None] = mapped_column(Integer, nullable=True)
    quote_text: Mapped[str] = mapped_column(Text, nullable=False)
    quote_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    subquestion_ids: Mapped[list] = mapped_column(StringArrayType, default=list, nullable=False)
    retrieval_scores: Mapped[dict] = mapped_column(JSONType, default=dict, nullable=False)
    selected_by: Mapped[str] = mapped_column(String(32), nullable=False)


class GeneratedReport(Base):
    __tablename__ = "generated_reports"
    __table_args__ = (UniqueConstraint("research_run_id", "version", name="uq_report_run_version"),)

    id: Mapped[uuid.UUID] = mapped_column(PortableUUID(), primary_key=True, default=new_uuid)
    research_run_id: Mapped[uuid.UUID] = mapped_column(
        PortableUUID(), ForeignKey("research_runs.id", ondelete="CASCADE"), nullable=False
    )
    workspace_id: Mapped[uuid.UUID] = mapped_column(PortableUUID(), nullable=False, index=True)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    status: Mapped[str] = mapped_column(
        String(16), CheckConstraint("status IN ('DRAFT','NEEDS_REVIEW','FINAL')"), default="DRAFT", nullable=False
    )
    content: Mapped[dict] = mapped_column(JSONType, default=dict, nullable=False)
    verification_summary: Mapped[dict] = mapped_column(JSONType, default=dict, nullable=False)
    finalized_by: Mapped[uuid.UUID | None] = mapped_column(PortableUUID(), ForeignKey("users.id"), nullable=True)
    finalized_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    export_keys: Mapped[dict] = mapped_column(JSONType, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class CitationVerification(Base):
    __tablename__ = "citation_verifications"

    id: Mapped[uuid.UUID] = mapped_column(PortableUUID(), primary_key=True, default=new_uuid)
    workspace_id: Mapped[uuid.UUID] = mapped_column(PortableUUID(), nullable=False, index=True)
    report_id: Mapped[uuid.UUID | None] = mapped_column(
        PortableUUID(), ForeignKey("generated_reports.id", ondelete="SET NULL"), nullable=True, index=True
    )
    research_run_id: Mapped[uuid.UUID | None] = mapped_column(PortableUUID(), nullable=True)
    original_citation: Mapped[str] = mapped_column(Text, nullable=False)
    original_case_name: Mapped[str | None] = mapped_column(Text, nullable=True)
    pinpoint: Mapped[dict] = mapped_column(JSONType, default=dict, nullable=False)
    quotation: Mapped[str | None] = mapped_column(Text, nullable=True)
    resolved_case_id: Mapped[uuid.UUID | None] = mapped_column(PortableUUID(), ForeignKey("cases.id"), nullable=True)
    resolved_document_version_id: Mapped[uuid.UUID | None] = mapped_column(
        PortableUUID(), ForeignKey("document_versions.id"), nullable=True
    )
    is_current_version: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    status: Mapped[str] = mapped_column(
        String(24),
        CheckConstraint(
            "status IN ('VERIFIED','PARTIALLY_VERIFIED','UNVERIFIED','SOURCE_NOT_FOUND','QUOTATION_MISMATCH','CONFLICTING_SOURCE')"
        ),
        nullable=False,
    )
    checks: Mapped[dict] = mapped_column(JSONType, default=dict, nullable=False)
    candidate_matches: Mapped[list] = mapped_column(JSONType, default=list, nullable=False)
    verifier_version: Mapped[str] = mapped_column(String(32), default="1.0.0", nullable=False)
    verified_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    acknowledged_by: Mapped[uuid.UUID | None] = mapped_column(PortableUUID(), ForeignKey("users.id"), nullable=True)
    acknowledged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class GraphOutbox(Base):
    __tablename__ = "graph_outbox"

    id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer(), "sqlite"), primary_key=True, autoincrement=True)
    aggregate_type: Mapped[str] = mapped_column(String(32), nullable=False)
    aggregate_id: Mapped[uuid.UUID] = mapped_column(PortableUUID(), nullable=False)
    operation: Mapped[str] = mapped_column(
        String(16), CheckConstraint("operation IN ('UPSERT','DELETE')"), nullable=False
    )
    payload: Mapped[dict] = mapped_column(JSONType, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer(), "sqlite"), primary_key=True, autoincrement=True)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(PortableUUID(), nullable=True)
    actor_type: Mapped[str] = mapped_column(
        String(16), CheckConstraint("actor_type IN ('USER','SERVICE','SYSTEM')"), default="USER", nullable=False
    )
    workspace_id: Mapped[uuid.UUID | None] = mapped_column(PortableUUID(), nullable=True, index=True)
    action: Mapped[str] = mapped_column(String(100), nullable=False)
    resource_type: Mapped[str | None] = mapped_column(String(64), nullable=True)
    resource_id: Mapped[uuid.UUID | None] = mapped_column(PortableUUID(), nullable=True)
    ip: Mapped[str | None] = mapped_column(InetType, nullable=True)
    user_agent: Mapped[str | None] = mapped_column(Text, nullable=True)
    details: Mapped[dict] = mapped_column(JSONType, default=dict, nullable=False)
    trace_id: Mapped[str | None] = mapped_column(String(32), nullable=True)

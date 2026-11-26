import uuid
from datetime import date, datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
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
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base
from app.models.types import (
    EmbeddingType,
    IntArrayType,
    JSONType,
    PortableUUID,
    StringArrayType,
    TSVectorType,
    UUIDArrayType,
    new_uuid,
)


class LegalSource(Base):
    __tablename__ = "legal_sources"

    id: Mapped[uuid.UUID] = mapped_column(PortableUUID(), primary_key=True, default=new_uuid)
    code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    base_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_type: Mapped[str] = mapped_column(
        String(32),
        CheckConstraint("source_type IN ('OFFICIAL_GOVT','COURT','THIRD_PARTY','USER_UPLOAD')"),
        nullable=False,
    )
    licence_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    terms_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    terms_reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    terms_reviewed_by: Mapped[uuid.UUID | None] = mapped_column(PortableUUID(), ForeignKey("users.id"), nullable=True)
    usage_flags: Mapped[dict] = mapped_column(JSONType, default=dict, nullable=False)
    connector_enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    rate_limit_per_min: Mapped[int | None] = mapped_column(Integer, nullable=True)
    update_schedule_cron: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )


class LegalDocument(Base):
    __tablename__ = "legal_documents"

    id: Mapped[uuid.UUID] = mapped_column(PortableUUID(), primary_key=True, default=new_uuid)
    workspace_id: Mapped[uuid.UUID | None] = mapped_column(
        PortableUUID(), ForeignKey("workspaces.id"), nullable=True, index=True
    )
    visibility: Mapped[str] = mapped_column(
        String(16), CheckConstraint("visibility IN ('GLOBAL','WORKSPACE','PRIVATE')"), nullable=False
    )
    uploaded_by: Mapped[uuid.UUID | None] = mapped_column(PortableUUID(), ForeignKey("users.id"), nullable=True)
    source_id: Mapped[uuid.UUID] = mapped_column(PortableUUID(), ForeignKey("legal_sources.id"), nullable=False)
    source_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_external_id: Mapped[str | None] = mapped_column(Text, nullable=True)
    document_type: Mapped[str] = mapped_column(
        String(24),
        CheckConstraint("document_type IN ('judgment','order','statute','rule','notification','other')"),
        nullable=False,
    )
    title: Mapped[str] = mapped_column(Text, nullable=False)
    jurisdiction: Mapped[str] = mapped_column(String(8), default="IN", nullable=False)
    court_entity_id: Mapped[uuid.UUID | None] = mapped_column(
        PortableUUID(), ForeignKey("legal_entities.id"), nullable=True, index=True
    )
    judgment_date: Mapped[date | None] = mapped_column(Date, nullable=True, index=True)
    language: Mapped[str] = mapped_column(String(8), default="en", nullable=False)
    current_version_id: Mapped[uuid.UUID | None] = mapped_column(PortableUUID(), nullable=True)
    ingestion_status: Mapped[str] = mapped_column(String(24), default="QUEUED", nullable=False)
    doc_metadata: Mapped[dict] = mapped_column("metadata", JSONType, default=dict, nullable=False)
    redaction_flags: Mapped[dict] = mapped_column(JSONType, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    versions: Mapped[list["DocumentVersion"]] = relationship(
        back_populates="document", cascade="all, delete-orphan", foreign_keys="DocumentVersion.document_id"
    )


class DocumentVersion(Base):
    __tablename__ = "document_versions"
    __table_args__ = (UniqueConstraint("document_id", "version_number", name="uq_doc_version_num"),)

    id: Mapped[uuid.UUID] = mapped_column(PortableUUID(), primary_key=True, default=new_uuid)
    document_id: Mapped[uuid.UUID] = mapped_column(
        PortableUUID(), ForeignKey("legal_documents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    storage_key_original: Mapped[str] = mapped_column(Text, nullable=False)
    storage_key_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    mime_type: Mapped[str] = mapped_column(String(100), nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    page_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    ocr_page_numbers: Mapped[list] = mapped_column(IntArrayType, default=list, nullable=False)
    ocr_mean_confidence: Mapped[float | None] = mapped_column(Numeric(4, 3), nullable=True)
    extraction_tool_versions: Mapped[dict] = mapped_column(JSONType, default=dict, nullable=False)
    fetched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    source_last_modified: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    supersedes_version_id: Mapped[uuid.UUID | None] = mapped_column(PortableUUID(), nullable=True)
    change_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    document: Mapped["LegalDocument"] = relationship(back_populates="versions", foreign_keys=[document_id])
    chunks: Mapped[list["DocumentChunk"]] = relationship(back_populates="version", cascade="all, delete-orphan")


class DocumentChunk(Base):
    __tablename__ = "document_chunks"
    __table_args__ = (UniqueConstraint("document_version_id", "ordinal", name="uq_chunk_version_ordinal"),)

    id: Mapped[uuid.UUID] = mapped_column(PortableUUID(), primary_key=True, default=new_uuid)
    document_version_id: Mapped[uuid.UUID] = mapped_column(
        PortableUUID(), ForeignKey("document_versions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    document_id: Mapped[uuid.UUID] = mapped_column(
        PortableUUID(), ForeignKey("legal_documents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    workspace_id: Mapped[uuid.UUID | None] = mapped_column(PortableUUID(), nullable=True, index=True)
    visibility: Mapped[str] = mapped_column(String(16), nullable=False)
    parent_chunk_id: Mapped[uuid.UUID | None] = mapped_column(PortableUUID(), nullable=True)
    chunk_level: Mapped[str] = mapped_column(
        String(16),
        CheckConstraint("chunk_level IN ('DOCUMENT','SECTION','PARAGRAPH','SUBPARAGRAPH')"),
        default="PARAGRAPH",
        nullable=False,
    )
    ordinal: Mapped[int] = mapped_column(Integer, nullable=False)
    structure_path: Mapped[list] = mapped_column(StringArrayType, default=list, nullable=False)
    paragraph_labels: Mapped[list] = mapped_column(StringArrayType, default=list, nullable=False)
    paragraph_is_official: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    page_start: Mapped[int] = mapped_column(Integer, nullable=False)
    page_end: Mapped[int] = mapped_column(Integer, nullable=False)
    char_start: Mapped[int] = mapped_column(Integer, nullable=False)
    char_end: Mapped[int] = mapped_column(Integer, nullable=False)
    bboxes: Mapped[dict] = mapped_column(JSONType, default=dict, nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    text_normalized_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    token_count: Mapped[int] = mapped_column(Integer, nullable=False)
    section_role: Mapped[str] = mapped_column(String(24), default="UNKNOWN", nullable=False)
    court_entity_id: Mapped[uuid.UUID | None] = mapped_column(PortableUUID(), nullable=True)
    judgment_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    document_type: Mapped[str] = mapped_column(String(24), nullable=False)
    jurisdiction: Mapped[str] = mapped_column(String(8), default="IN", nullable=False)
    provision_ids: Mapped[list] = mapped_column(UUIDArrayType, default=list, nullable=False)
    fts: Mapped[str] = mapped_column(TSVectorType, default="", nullable=False)
    embedding: Mapped[list | None] = mapped_column(EmbeddingType, nullable=True)
    embedding_model: Mapped[str | None] = mapped_column(String(200), nullable=True)
    embedding_model_revision: Mapped[str | None] = mapped_column(String(64), nullable=True)
    embedding_dim: Mapped[int] = mapped_column(SmallInteger, default=1024, nullable=False)
    embedded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    ocr_confidence: Mapped[float | None] = mapped_column(Numeric(4, 3), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False, index=True)

    version: Mapped["DocumentVersion"] = relationship(back_populates="chunks")


class IngestionJob(Base):
    __tablename__ = "ingestion_jobs"

    id: Mapped[uuid.UUID] = mapped_column(PortableUUID(), primary_key=True, default=new_uuid)
    document_id: Mapped[uuid.UUID] = mapped_column(
        PortableUUID(), ForeignKey("legal_documents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    version_id: Mapped[uuid.UUID] = mapped_column(
        PortableUUID(), ForeignKey("document_versions.id", ondelete="CASCADE"), nullable=False
    )
    workspace_id: Mapped[uuid.UUID | None] = mapped_column(PortableUUID(), nullable=True)
    status: Mapped[str] = mapped_column(String(24), default="QUEUED", nullable=False)
    progress: Mapped[dict] = mapped_column(JSONType, default=dict, nullable=False)
    stages: Mapped[list] = mapped_column(JSONType, default=list, nullable=False)
    warnings: Mapped[list] = mapped_column(JSONType, default=list, nullable=False)
    error: Mapped[dict | None] = mapped_column(JSONType, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

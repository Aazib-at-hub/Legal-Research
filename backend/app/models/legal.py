import uuid
from datetime import date, datetime

from sqlalchemy import (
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
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base
from app.models.types import JSONType, PortableUUID, StringArrayType, UUIDArrayType, new_uuid


class LegalEntity(Base):
    __tablename__ = "legal_entities"
    __table_args__ = (UniqueConstraint("entity_type", "name_normalized", name="uq_entity_type_name"),)

    id: Mapped[uuid.UUID] = mapped_column(PortableUUID(), primary_key=True, default=new_uuid)
    entity_type: Mapped[str] = mapped_column(
        String(24),
        CheckConstraint("entity_type IN ('COURT','JUDGE','LEGAL_PRINCIPLE','LEGAL_TOPIC')"),
        nullable=False,
    )
    name: Mapped[str] = mapped_column(Text, nullable=False)
    name_normalized: Mapped[str] = mapped_column(Text, nullable=False, index=True)
    aliases: Mapped[list] = mapped_column(StringArrayType, default=list, nullable=False)
    attributes: Mapped[dict] = mapped_column(JSONType, default=dict, nullable=False)
    canonical_entity_id: Mapped[uuid.UUID | None] = mapped_column(PortableUUID(), nullable=True)
    review_status: Mapped[str] = mapped_column(String(24), default="AUTO", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class Case(Base):
    __tablename__ = "cases"

    id: Mapped[uuid.UUID] = mapped_column(PortableUUID(), primary_key=True, default=new_uuid)
    document_id: Mapped[uuid.UUID | None] = mapped_column(
        PortableUUID(), ForeignKey("legal_documents.id", ondelete="SET NULL"), nullable=True, index=True
    )
    workspace_id: Mapped[uuid.UUID | None] = mapped_column(PortableUUID(), nullable=True, index=True)
    case_name: Mapped[str] = mapped_column(Text, nullable=False)
    case_name_normalized: Mapped[str] = mapped_column(Text, nullable=False, index=True)
    petitioners: Mapped[list] = mapped_column(StringArrayType, default=list, nullable=False)
    respondents: Mapped[list] = mapped_column(StringArrayType, default=list, nullable=False)
    court_entity_id: Mapped[uuid.UUID | None] = mapped_column(
        PortableUUID(), ForeignKey("legal_entities.id"), nullable=True
    )
    decision_date: Mapped[date | None] = mapped_column(Date, nullable=True, index=True)
    case_numbers: Mapped[list] = mapped_column(StringArrayType, default=list, nullable=False)
    neutral_citation: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    citation_aliases: Mapped[list] = mapped_column(StringArrayType, default=list, nullable=False)
    bench_size: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)
    canonical_case_id: Mapped[uuid.UUID | None] = mapped_column(PortableUUID(), nullable=True)
    graph_synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )


class CaseJudge(Base):
    __tablename__ = "case_judges"

    case_id: Mapped[uuid.UUID] = mapped_column(
        PortableUUID(), ForeignKey("cases.id", ondelete="CASCADE"), primary_key=True
    )
    judge_entity_id: Mapped[uuid.UUID] = mapped_column(
        PortableUUID(), ForeignKey("legal_entities.id", ondelete="CASCADE"), primary_key=True
    )
    role: Mapped[str] = mapped_column(
        String(16), CheckConstraint("role IN ('AUTHOR','MEMBER','DISSENT','CONCUR')"), default="MEMBER", nullable=False
    )


class Statute(Base):
    __tablename__ = "statutes"
    __table_args__ = (UniqueConstraint("short_title", "year", "jurisdiction", name="uq_statute_title_year_jur"),)

    id: Mapped[uuid.UUID] = mapped_column(PortableUUID(), primary_key=True, default=new_uuid)
    document_id: Mapped[uuid.UUID | None] = mapped_column(
        PortableUUID(), ForeignKey("legal_documents.id"), nullable=True
    )
    short_title: Mapped[str] = mapped_column(Text, nullable=False)
    act_number: Mapped[str | None] = mapped_column(String(32), nullable=True)
    year: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)
    jurisdiction: Mapped[str] = mapped_column(String(8), default="IN", nullable=False)
    status: Mapped[str] = mapped_column(
        String(24),
        CheckConstraint("status IN ('IN_FORCE','REPEALED','PARTIALLY_IN_FORCE','UNKNOWN')"),
        default="UNKNOWN",
        nullable=False,
    )
    enacted_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    commencement_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    repeal_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    repealed_by_statute_id: Mapped[uuid.UUID | None] = mapped_column(PortableUUID(), nullable=True)
    india_code_id: Mapped[str | None] = mapped_column(Text, nullable=True)


class Provision(Base):
    __tablename__ = "provisions"

    id: Mapped[uuid.UUID] = mapped_column(PortableUUID(), primary_key=True, default=new_uuid)
    statute_id: Mapped[uuid.UUID] = mapped_column(
        PortableUUID(), ForeignKey("statutes.id", ondelete="CASCADE"), nullable=False, index=True
    )
    parent_provision_id: Mapped[uuid.UUID | None] = mapped_column(PortableUUID(), nullable=True)
    provision_type: Mapped[str] = mapped_column(
        String(16),
        CheckConstraint(
            "provision_type IN ('PART','CHAPTER','SECTION','SUBSECTION','CLAUSE','PROVISO','EXPLANATION','SCHEDULE','ARTICLE')"
        ),
        nullable=False,
    )
    label: Mapped[str] = mapped_column(String(64), nullable=False)
    heading: Mapped[str | None] = mapped_column(Text, nullable=True)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(
        String(16),
        CheckConstraint("status IN ('IN_FORCE','AMENDED','REPEALED','SUBSTITUTED','OMITTED','UNKNOWN')"),
        default="IN_FORCE",
        nullable=False,
    )
    valid_from: Mapped[date | None] = mapped_column(Date, nullable=True)
    valid_to: Mapped[date | None] = mapped_column(Date, nullable=True)
    version_no: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    successor_provision_id: Mapped[uuid.UUID | None] = mapped_column(PortableUUID(), nullable=True)
    mapping_verification_status: Mapped[str] = mapped_column(String(24), default="UNVERIFIED", nullable=False)
    source_chunk_id: Mapped[uuid.UUID | None] = mapped_column(PortableUUID(), nullable=True)


class CaseProvision(Base):
    __tablename__ = "case_provisions"

    id: Mapped[uuid.UUID] = mapped_column(PortableUUID(), primary_key=True, default=new_uuid)
    case_id: Mapped[uuid.UUID] = mapped_column(
        PortableUUID(), ForeignKey("cases.id", ondelete="CASCADE"), nullable=False, index=True
    )
    provision_id: Mapped[uuid.UUID] = mapped_column(
        PortableUUID(), ForeignKey("provisions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    relation: Mapped[str] = mapped_column(
        String(16), CheckConstraint("relation IN ('MENTIONS','INTERPRETS','APPLIES')"), nullable=False
    )
    evidence_chunk_id: Mapped[uuid.UUID | None] = mapped_column(PortableUUID(), nullable=True)
    verification_status: Mapped[str] = mapped_column(String(24), default="EXTRACTED", nullable=False)


class CaseCitation(Base):
    __tablename__ = "case_citations"

    id: Mapped[uuid.UUID] = mapped_column(PortableUUID(), primary_key=True, default=new_uuid)
    citing_case_id: Mapped[uuid.UUID] = mapped_column(
        PortableUUID(), ForeignKey("cases.id", ondelete="CASCADE"), nullable=False, index=True
    )
    citing_document_version_id: Mapped[uuid.UUID] = mapped_column(
        PortableUUID(), ForeignKey("document_versions.id", ondelete="CASCADE"), nullable=False
    )
    cited_case_id: Mapped[uuid.UUID | None] = mapped_column(
        PortableUUID(), ForeignKey("cases.id", ondelete="SET NULL"), nullable=True, index=True
    )
    raw_text: Mapped[str] = mapped_column(Text, nullable=False)
    normalized_citation: Mapped[str | None] = mapped_column(Text, nullable=True, index=True)
    citation_type: Mapped[str] = mapped_column(String(24), default="REPORTER", nullable=False)
    chunk_id: Mapped[uuid.UUID] = mapped_column(
        PortableUUID(), ForeignKey("document_chunks.id", ondelete="CASCADE"), nullable=False
    )
    page: Mapped[int] = mapped_column(Integer, nullable=False)
    paragraph_label: Mapped[str | None] = mapped_column(Text, nullable=True)
    char_start: Mapped[int] = mapped_column(Integer, nullable=False)
    char_end: Mapped[int] = mapped_column(Integer, nullable=False)
    resolution_status: Mapped[str] = mapped_column(
        String(16), CheckConstraint("resolution_status IN ('RESOLVED','AMBIGUOUS','UNRESOLVED')"), nullable=False
    )
    resolution_method: Mapped[str | None] = mapped_column(String(24), nullable=True)
    resolution_confidence: Mapped[float | None] = mapped_column(Numeric(4, 3), nullable=True)
    extractor_version: Mapped[str] = mapped_column(String(32), default="1.0.0", nullable=False)


class CaseTreatment(Base):
    __tablename__ = "case_treatments"

    id: Mapped[uuid.UUID] = mapped_column(PortableUUID(), primary_key=True, default=new_uuid)
    case_citation_id: Mapped[uuid.UUID | None] = mapped_column(
        PortableUUID(), ForeignKey("case_citations.id"), nullable=True
    )
    source_case_id: Mapped[uuid.UUID] = mapped_column(
        PortableUUID(), ForeignKey("cases.id", ondelete="CASCADE"), nullable=False, index=True
    )
    target_case_id: Mapped[uuid.UUID] = mapped_column(
        PortableUUID(), ForeignKey("cases.id", ondelete="CASCADE"), nullable=False, index=True
    )
    treatment_type: Mapped[str] = mapped_column(
        String(24), CheckConstraint("treatment_type IN ('FOLLOWS','DISTINGUISHES','OVERRULES','APPLIES')"), nullable=False
    )
    evidence_chunk_ids: Mapped[list] = mapped_column(UUIDArrayType, nullable=False)
    proposed_by_type: Mapped[str] = mapped_column(String(16), nullable=False)
    proposed_by_ref: Mapped[str] = mapped_column(Text, nullable=False)
    rationale: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(
        String(24),
        CheckConstraint("status IN ('PROPOSED','HUMAN_VERIFIED','REJECTED','AUTHORITATIVE_SOURCE')"),
        default="PROPOSED",
        nullable=False,
    )
    reviewed_by: Mapped[uuid.UUID | None] = mapped_column(PortableUUID(), ForeignKey("users.id"), nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    review_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    workspace_id: Mapped[uuid.UUID | None] = mapped_column(PortableUUID(), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

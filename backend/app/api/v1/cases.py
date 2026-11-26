from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_workspace_id, require_role
from app.core.db import get_db
from app.core.exceptions import NotFoundError
from app.models.identity import WorkspaceMember
from app.models.legal import Case, CaseCitation, CaseTreatment

router = APIRouter(prefix="/cases", tags=["cases"])


@router.get("")
async def search_cases(
    q: str | None = None,
    citation: str | None = None,
    limit: int = 20,
    workspace_id: UUID = Depends(get_workspace_id),
    _: WorkspaceMember = Depends(require_role("viewer")),
    db: AsyncSession = Depends(get_db),
):
    stmt = (
        select(Case)
        .where((Case.workspace_id == workspace_id) | (Case.workspace_id.is_(None)))
        .limit(min(limit, 100))
    )
    if q:
        stmt = stmt.where(Case.case_name_normalized.ilike(f"%{q.lower()}%"))
    if citation:
        stmt = stmt.where(Case.neutral_citation.ilike(f"%{citation}%"))
    rows = list((await db.scalars(stmt)).all())
    return {
        "items": [
            {
                "case_id": str(c.id),
                "case_name": c.case_name,
                "decision_date": c.decision_date.isoformat() if c.decision_date else None,
                "neutral_citation": c.neutral_citation,
                "citations": c.citation_aliases,
                "document_id": str(c.document_id) if c.document_id else None,
            }
            for c in rows
        ],
        "next_cursor": None,
    }


@router.get("/{case_id}")
async def get_case_details(
    case_id: UUID,
    workspace_id: UUID = Depends(get_workspace_id),
    _: WorkspaceMember = Depends(require_role("viewer")),
    db: AsyncSession = Depends(get_db),
):
    c = await db.get(Case, case_id)
    if not c or (c.workspace_id is not None and c.workspace_id != workspace_id):
        raise NotFoundError("Case not found")

    outgoing = list(await db.scalars(select(CaseCitation).where(CaseCitation.citing_case_id == c.id)))
    incoming = list(await db.scalars(select(CaseCitation).where(CaseCitation.cited_case_id == c.id)))
    verified_treatments = list(
        await db.scalars(
            select(CaseTreatment).where(
                (CaseTreatment.source_case_id == c.id) | (CaseTreatment.target_case_id == c.id),
                CaseTreatment.status.in_(["HUMAN_VERIFIED", "AUTHORITATIVE_SOURCE"]),
            )
        )
    )

    return {
        "case_id": str(c.id),
        "case_name": c.case_name,
        "decision_date": c.decision_date.isoformat() if c.decision_date else None,
        "neutral_citation": c.neutral_citation,
        "citations": c.citation_aliases,
        "document_id": str(c.document_id) if c.document_id else None,
        "outgoing_citations_count": len(outgoing),
        "incoming_citations_count": len(incoming),
        "treatments": {
            "verified": [
                {
                    "id": str(t.id),
                    "type": t.treatment_type,
                    "source_case_id": str(t.source_case_id),
                    "target_case_id": str(t.target_case_id),
                    "status": t.status,
                }
                for t in verified_treatments
            ]
        },
    }


@router.get("/{case_id}/citations")
async def get_case_citations(
    case_id: UUID,
    direction: str = "outgoing",
    workspace_id: UUID = Depends(get_workspace_id),
    _: WorkspaceMember = Depends(require_role("viewer")),
    db: AsyncSession = Depends(get_db),
):
    c = await db.get(Case, case_id)
    if not c or (c.workspace_id is not None and c.workspace_id != workspace_id):
        raise NotFoundError("Case not found")

    if direction == "incoming":
        rows = list(await db.scalars(select(CaseCitation).where(CaseCitation.cited_case_id == c.id)))
    else:
        rows = list(await db.scalars(select(CaseCitation).where(CaseCitation.citing_case_id == c.id)))

    return {
        "items": [
            {
                "citation_id": str(r.id),
                "raw_text": r.raw_text,
                "citing_case_id": str(r.citing_case_id),
                "cited_case_id": str(r.cited_case_id) if r.cited_case_id else None,
                "resolution_status": r.resolution_status,
                "paragraph_label": r.paragraph_label,
                "page": r.page,
            }
            for r in rows
        ]
    }

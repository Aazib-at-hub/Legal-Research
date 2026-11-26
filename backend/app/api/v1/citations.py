from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_workspace_id, require_role
from app.core.db import get_db
from app.core.exceptions import NotFoundError, ValidationError
from app.models.identity import WorkspaceMember
from app.models.research import CitationVerification
from app.modules.ingestion.parsers import extract_citations_from_text
from app.modules.verification.service import verify_single_citation

router = APIRouter(tags=["citations"])


class PinpointInput(BaseModel):
    paragraph: str | None = None
    page: int | None = None


class CitationVerifyItem(BaseModel):
    client_ref: str | None = None
    citation_text: str = Field(min_length=2, max_length=500)
    case_name: str | None = None
    pinpoint: PinpointInput = Field(default_factory=PinpointInput)
    quotation: str | None = Field(default=None, max_length=5000)
    expected_document_version_id: UUID | None = None


class VerifyCitationsRequest(BaseModel):
    items: list[CitationVerifyItem] | None = None
    free_text: str | None = Field(default=None, max_length=50000)


@router.post("/citations/verify")
async def verify_citations(
    body: VerifyCitationsRequest,
    workspace_id: UUID = Depends(get_workspace_id),
    _: WorkspaceMember = Depends(require_role("viewer")),
    db: AsyncSession = Depends(get_db),
):
    if bool(body.items) == bool(body.free_text):
        raise ValidationError("Provide either 'items' or 'free_text', not both or neither")

    items = body.items or [
        CitationVerifyItem(client_ref=f"ft_{idx}", citation_text=c.raw_text)
        for idx, c in enumerate(extract_citations_from_text(body.free_text or ""), start=1)
    ]

    results = []
    for item in items[:100]:
        rec = await verify_single_citation(
            db,
            workspace_id=workspace_id,
            citation_text=item.citation_text,
            case_name=item.case_name,
            pinpoint_paragraph=item.pinpoint.paragraph,
            pinpoint_page=item.pinpoint.page,
            quotation=item.quotation,
            expected_document_version_id=item.expected_document_version_id,
        )
        results.append(
            {
                "client_ref": item.client_ref,
                "verification_id": str(rec.id),
                "status": rec.status,
                "original_citation": rec.original_citation,
                "resolved": {
                    "case_id": str(rec.resolved_case_id) if rec.resolved_case_id else None,
                    "document_version_id": str(rec.resolved_document_version_id)
                    if rec.resolved_document_version_id
                    else None,
                    "is_current_version": rec.is_current_version,
                },
                "checks": rec.checks,
                "conflicts": rec.candidate_matches,
                "verified_at": rec.verified_at.isoformat(),
                "verifier_version": rec.verifier_version,
                "notice": (
                    "Verification confirms textual presence in indexed source only; "
                    "it does not establish that the authority is good law."
                ),
            }
        )
    await db.commit()
    return {"results": results}


@router.get("/citation-verifications/{verification_id}")
async def get_verification(
    verification_id: UUID,
    workspace_id: UUID = Depends(get_workspace_id),
    _: WorkspaceMember = Depends(require_role("viewer")),
    db: AsyncSession = Depends(get_db),
):
    rec = await db.get(CitationVerification, verification_id)
    if not rec or rec.workspace_id != workspace_id:
        raise NotFoundError("Citation verification record not found")
    return {
        "verification_id": str(rec.id),
        "status": rec.status,
        "original_citation": rec.original_citation,
        "checks": rec.checks,
        "verified_at": rec.verified_at.isoformat(),
    }

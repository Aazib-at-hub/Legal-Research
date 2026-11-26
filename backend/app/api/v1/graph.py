from datetime import UTC, datetime
from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_workspace_id, require_role
from app.core.db import get_db
from app.core.exceptions import ForbiddenError, NotFoundError
from app.models.identity import User, WorkspaceMember
from app.models.legal import CaseTreatment
from app.modules.audit.service import record_audit
from app.modules.graph.service import query_graph

router = APIRouter(tags=["graph"])


class GraphQueryRequest(BaseModel):
    query: str = Field(
        pattern="^(case_ego_network|cited_by|citing|statute_interpretations|principle_neighbourhood|verified_precedent_paths)$"
    )
    params: dict = Field(default_factory=dict)


@router.post("/graph/query")
async def run_graph_query(
    body: GraphQueryRequest,
    workspace_id: UUID = Depends(get_workspace_id),
    _: WorkspaceMember = Depends(require_role("viewer")),
    db: AsyncSession = Depends(get_db),
):
    return await query_graph(db, workspace_id=workspace_id, query_name=body.query, params=body.params)


class ReviewTreatmentRequest(BaseModel):
    decision: str = Field(pattern="^(VERIFY|REJECT)$")
    note: str | None = Field(default=None, max_length=2000)


@router.post("/treatments/{treatment_id}/review")
async def review_treatment(
    treatment_id: UUID,
    body: ReviewTreatmentRequest,
    user: User = Depends(get_current_user),
    workspace_id: UUID = Depends(get_workspace_id),
    _: WorkspaceMember = Depends(require_role("editor")),
    db: AsyncSession = Depends(get_db),
):
    if not user.is_legal_reviewer:
        raise ForbiddenError("Only designated legal reviewers may verify treatment edges")
    tr = await db.get(CaseTreatment, treatment_id)
    if not tr:
        raise NotFoundError("Treatment proposal not found")

    tr.status = "HUMAN_VERIFIED" if body.decision == "VERIFY" else "REJECTED"
    tr.reviewed_by = user.id
    tr.reviewed_at = datetime.now(UTC)
    tr.review_note = body.note

    await record_audit(
        db,
        action="TREATMENT_REVIEWED",
        actor_user_id=user.id,
        workspace_id=workspace_id,
        resource_type="case_treatment",
        resource_id=tr.id,
        details={"decision": body.decision},
    )
    await db.commit()
    return {"id": str(tr.id), "status": tr.status}

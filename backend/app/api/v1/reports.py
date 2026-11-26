from uuid import UUID

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_workspace_id, require_role
from app.core.db import get_db
from app.core.exceptions import NotFoundError
from app.models.identity import User, WorkspaceMember
from app.models.research import GeneratedReport
from app.modules.reporting.service import create_report_for_run, finalize_report

router = APIRouter(tags=["reports"])


@router.post("/research-runs/{run_id}/reports", status_code=status.HTTP_201_CREATED)
async def create_report(
    run_id: UUID,
    workspace_id: UUID = Depends(get_workspace_id),
    _: WorkspaceMember = Depends(require_role("editor")),
    db: AsyncSession = Depends(get_db),
):
    report = await create_report_for_run(db, run_id, workspace_id)
    return {
        "report_id": str(report.id),
        "version": report.version,
        "status": report.status,
        "verification_summary": report.verification_summary,
    }


@router.get("/reports/{report_id}")
async def get_report(
    report_id: UUID,
    workspace_id: UUID = Depends(get_workspace_id),
    _: WorkspaceMember = Depends(require_role("viewer")),
    db: AsyncSession = Depends(get_db),
):
    report = await db.get(GeneratedReport, report_id)
    if not report or report.workspace_id != workspace_id:
        raise NotFoundError("Report not found")
    return {
        "report_id": str(report.id),
        "version": report.version,
        "status": report.status,
        "sections": report.content.get("sections", []),
        "run_metadata": report.content.get("run_metadata", {}),
        "verification_summary": report.verification_summary,
    }


class FinalizeRequest(BaseModel):
    acknowledged_verification_ids: list[UUID] = Field(default_factory=list)


@router.post("/reports/{report_id}/finalize")
async def finalize(
    report_id: UUID,
    body: FinalizeRequest,
    user: User = Depends(get_current_user),
    workspace_id: UUID = Depends(get_workspace_id),
    _: WorkspaceMember = Depends(require_role("editor")),
    db: AsyncSession = Depends(get_db),
):
    report = await finalize_report(
        db,
        report_id=report_id,
        workspace_id=workspace_id,
        user_id=user.id,
        acknowledged_verification_ids=body.acknowledged_verification_ids,
    )
    return {
        "report_id": str(report.id),
        "status": report.status,
        "finalized_at": report.finalized_at.isoformat() if report.finalized_at else None,
    }

from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_workspace_id, require_role
from app.core.db import get_db
from app.models.documents import LegalDocument, LegalSource
from app.models.identity import WorkspaceMember
from app.models.research import AuditLog

router = APIRouter(tags=["admin"])


@router.get("/coverage")
async def get_coverage(
    workspace_id: UUID = Depends(get_workspace_id),
    _: WorkspaceMember = Depends(require_role("viewer")),
    db: AsyncSession = Depends(get_db),
):
    total_docs = await db.scalar(
        select(func.count(LegalDocument.id)).where(
            LegalDocument.deleted_at.is_(None),
            (LegalDocument.workspace_id == workspace_id) | (LegalDocument.visibility == "GLOBAL"),
        )
    )
    sources = list(await db.scalars(select(LegalSource)))
    return {
        "jurisdiction": "IN",
        "total_indexed_documents": int(total_docs or 0),
        "sources": [{"code": s.code, "name": s.name, "source_type": s.source_type} for s in sources],
        "limitation": "Coverage is limited to documents indexed in your workspace and permitted global sources.",
    }


@router.get("/admin/audit-logs")
async def list_audit_logs(
    workspace_id: UUID = Depends(get_workspace_id),
    _: WorkspaceMember = Depends(require_role("owner")),
    db: AsyncSession = Depends(get_db),
):
    rows = list(
        await db.scalars(
            select(AuditLog)
            .where(AuditLog.workspace_id == workspace_id)
            .order_by(AuditLog.occurred_at.desc())
            .limit(100)
        )
    )
    return {
        "items": [
            {
                "id": r.id,
                "occurred_at": r.occurred_at.isoformat(),
                "action": r.action,
                "resource_type": r.resource_type,
                "resource_id": str(r.resource_id) if r.resource_id else None,
                "details": r.details,
            }
            for r in rows
        ]
    }

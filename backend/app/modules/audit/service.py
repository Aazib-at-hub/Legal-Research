from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.research import AuditLog


async def record_audit(
    db: AsyncSession,
    *,
    action: str,
    actor_user_id: UUID | None = None,
    actor_type: str = "USER",
    workspace_id: UUID | None = None,
    resource_type: str | None = None,
    resource_id: UUID | None = None,
    details: dict | None = None,
    ip: str | None = None,
    trace_id: str | None = None,
) -> None:
    entry = AuditLog(
        actor_user_id=actor_user_id,
        actor_type=actor_type,
        workspace_id=workspace_id,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        details=details or {},
        ip=ip,
        trace_id=trace_id,
    )
    db.add(entry)
    await db.flush()

from uuid import UUID

from fastapi import Depends, Header
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db
from app.core.exceptions import UnauthenticatedError, ValidationError
from app.core.security import decode_access_token
from app.models.identity import User, WorkspaceMember
from app.modules.identity.service import require_workspace_role

bearer_scheme = HTTPBearer(auto_error=False)


async def get_current_user(
    creds: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: AsyncSession = Depends(get_db),
) -> User:
    if not creds:
        raise UnauthenticatedError("Missing bearer token")
    payload = decode_access_token(creds.credentials)
    user = await db.get(User, UUID(payload["sub"]))
    if not user or user.status != "ACTIVE" or user.deleted_at is not None:
        raise UnauthenticatedError("User not active")
    return user


async def get_workspace_id(x_workspace_id: str | None = Header(default=None, alias="X-Workspace-Id")) -> UUID:
    if not x_workspace_id:
        raise ValidationError("X-Workspace-Id header is required")
    try:
        return UUID(x_workspace_id)
    except ValueError as exc:
        raise ValidationError("Invalid X-Workspace-Id UUID") from exc


def require_role(min_role: str = "viewer"):
    async def _dep(
        user: User = Depends(get_current_user),
        workspace_id: UUID = Depends(get_workspace_id),
        db: AsyncSession = Depends(get_db),
    ) -> WorkspaceMember:
        return await require_workspace_role(db, user.id, workspace_id, min_role=min_role)

    return _dep

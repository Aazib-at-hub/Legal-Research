from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.exceptions import (
    ConflictError,
    ForbiddenError,
    LexIntelError,
    NotFoundError,
    UnauthenticatedError,
)
from app.core.security import (
    create_access_token,
    generate_refresh_token,
    hash_password,
    hash_token,
    verify_password,
)
from app.models.identity import RefreshToken, User, Workspace, WorkspaceMember
from app.models.types import new_uuid


async def register_user(
    db: AsyncSession, email: str, password: str, full_name: str
) -> tuple[User, Workspace]:
    normalized_email = email.strip().lower()
    existing = await db.scalar(select(User).where(User.email == normalized_email))
    if existing:
        raise ConflictError("An account with this email already exists")

    user = User(
        email=normalized_email,
        password_hash=hash_password(password),
        full_name=full_name.strip(),
        status="ACTIVE",
    )
    db.add(user)
    await db.flush()

    workspace = Workspace(
        name=f"{user.full_name}'s Workspace",
        is_personal=True,
        owner_user_id=user.id,
    )
    db.add(workspace)
    await db.flush()

    membership = WorkspaceMember(
        workspace_id=workspace.id,
        user_id=user.id,
        role="owner",
    )
    db.add(membership)
    await db.commit()
    await db.refresh(user)
    await db.refresh(workspace)
    return user, workspace


async def authenticate_user(db: AsyncSession, email: str, password: str) -> tuple[User, str, str]:
    settings = get_settings()
    normalized_email = email.strip().lower()
    user = await db.scalar(select(User).where(User.email == normalized_email, User.deleted_at.is_(None)))
    if not user or not user.password_hash:
        raise UnauthenticatedError("Invalid email or password")

    if user.status == "LOCKED":
        raise LexIntelError("ACCOUNT_LOCKED", "Account is locked due to repeated failed logins", 423)
    if user.status != "ACTIVE":
        raise UnauthenticatedError("Account is disabled")

    if not verify_password(password, user.password_hash):
        user.failed_login_count += 1
        if user.failed_login_count >= settings.max_failed_logins:
            user.status = "LOCKED"
        await db.commit()
        raise UnauthenticatedError("Invalid email or password")

    user.failed_login_count = 0
    user.last_login_at = datetime.now(UTC)

    access_token = create_access_token(user.id)
    raw_refresh = generate_refresh_token()
    refresh_row = RefreshToken(
        user_id=user.id,
        family_id=new_uuid(),
        token_hash=hash_token(raw_refresh),
        expires_at=datetime.now(UTC) + timedelta(days=settings.jwt_refresh_token_expire_days),
    )
    db.add(refresh_row)
    await db.commit()
    return user, access_token, raw_refresh


async def rotate_refresh_token(db: AsyncSession, raw_refresh: str) -> tuple[str, str]:
    settings = get_settings()
    token_hash = hash_token(raw_refresh)
    row = await db.scalar(select(RefreshToken).where(RefreshToken.token_hash == token_hash))
    if not row:
        raise UnauthenticatedError("Invalid refresh token")

    now = datetime.now(UTC)
    if row.revoked_at is not None:
        # Reuse detected: revoke entire family (SEC-004)
        family_rows = await db.scalars(
            select(RefreshToken).where(RefreshToken.family_id == row.family_id, RefreshToken.revoked_at.is_(None))
        )
        for item in family_rows:
            item.revoked_at = now
        await db.commit()
        raise UnauthenticatedError("Refresh token reuse detected; session revoked")

    expires_at = row.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=UTC)
    if expires_at <= now:
        raise UnauthenticatedError("Refresh token expired")

    new_raw = generate_refresh_token()
    new_row = RefreshToken(
        user_id=row.user_id,
        family_id=row.family_id,
        token_hash=hash_token(new_raw),
        expires_at=now + timedelta(days=settings.jwt_refresh_token_expire_days),
    )
    db.add(new_row)
    await db.flush()
    row.revoked_at = now
    row.replaced_by_id = new_row.id
    await db.commit()

    return create_access_token(row.user_id), new_raw


async def revoke_refresh_token(db: AsyncSession, raw_refresh: str) -> None:
    token_hash = hash_token(raw_refresh)
    row = await db.scalar(select(RefreshToken).where(RefreshToken.token_hash == token_hash))
    if row and row.revoked_at is None:
        row.revoked_at = datetime.now(UTC)
        await db.commit()


ROLE_ORDER = {"viewer": 1, "editor": 2, "owner": 3}


async def require_workspace_role(
    db: AsyncSession, user_id: UUID, workspace_id: UUID, min_role: str = "viewer"
) -> WorkspaceMember:
    member = await db.scalar(
        select(WorkspaceMember).where(
            WorkspaceMember.workspace_id == workspace_id,
            WorkspaceMember.user_id == user_id,
        )
    )
    if not member:
        raise NotFoundError("Workspace not found")
    if ROLE_ORDER.get(member.role, 0) < ROLE_ORDER.get(min_role, 1):
        raise ForbiddenError(f"Requires {min_role} role in workspace")
    return member

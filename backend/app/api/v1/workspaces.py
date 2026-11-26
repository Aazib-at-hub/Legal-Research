from uuid import UUID

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.db import get_db
from app.core.exceptions import ConflictError, NotFoundError
from app.models.identity import User, Workspace, WorkspaceMember
from app.modules.identity.service import require_workspace_role

router = APIRouter(prefix="/workspaces", tags=["workspaces"])


class CreateWorkspaceRequest(BaseModel):
    name: str = Field(min_length=1, max_length=120)


class AddMemberRequest(BaseModel):
    email: EmailStr
    role: str = Field(pattern="^(editor|viewer)$")


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_workspace(
    body: CreateWorkspaceRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    ws = Workspace(name=body.name.strip(), is_personal=False, owner_user_id=user.id)
    db.add(ws)
    await db.flush()
    db.add(WorkspaceMember(workspace_id=ws.id, user_id=user.id, role="owner"))
    await db.commit()
    return {"id": str(ws.id), "name": ws.name, "role": "owner"}


@router.get("")
async def list_workspaces(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    rows = (
        await db.execute(
            select(Workspace, WorkspaceMember.role)
            .join(WorkspaceMember, Workspace.id == WorkspaceMember.workspace_id)
            .where(WorkspaceMember.user_id == user.id, Workspace.deleted_at.is_(None))
        )
    ).all()
    return {"items": [{"id": str(ws.id), "name": ws.name, "role": role, "is_personal": ws.is_personal} for ws, role in rows]}


@router.post("/{workspace_id}/members", status_code=status.HTTP_201_CREATED)
async def add_member(
    workspace_id: UUID,
    body: AddMemberRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await require_workspace_role(db, user.id, workspace_id, min_role="owner")
    target = await db.scalar(select(User).where(User.email == body.email.lower()))
    if not target:
        raise NotFoundError("Target user not found")
    existing = await db.scalar(
        select(WorkspaceMember).where(
            WorkspaceMember.workspace_id == workspace_id, WorkspaceMember.user_id == target.id
        )
    )
    if existing:
        raise ConflictError("User is already a workspace member")
    member = WorkspaceMember(
        workspace_id=workspace_id, user_id=target.id, role=body.role, invited_by=user.id
    )
    db.add(member)
    await db.commit()
    return {"workspace_id": str(workspace_id), "user_id": str(target.id), "role": body.role}


@router.delete("/{workspace_id}/members/{target_user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_member(
    workspace_id: UUID,
    target_user_id: UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await require_workspace_role(db, user.id, workspace_id, min_role="owner")
    member = await db.scalar(
        select(WorkspaceMember).where(
            WorkspaceMember.workspace_id == workspace_id, WorkspaceMember.user_id == target_user_id
        )
    )
    if not member:
        raise NotFoundError("Member not found")
    await db.delete(member)
    await db.commit()

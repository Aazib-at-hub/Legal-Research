from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_workspace_id, require_role
from app.core.config import get_settings
from app.core.db import get_db
from app.core.exceptions import NotFoundError
from app.models.identity import User, WorkspaceMember
from app.models.research import AgentRun, ResearchProject, ResearchQuery, ResearchRun, SavedItem
from app.modules.agents.workflow import execute_research_workflow

router = APIRouter(tags=["research"])


class CreateProjectRequest(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    description: str | None = None


@router.post("/research-projects", status_code=status.HTTP_201_CREATED)
async def create_project(
    body: CreateProjectRequest,
    user: User = Depends(get_current_user),
    workspace_id: UUID = Depends(get_workspace_id),
    _: WorkspaceMember = Depends(require_role("editor")),
    db: AsyncSession = Depends(get_db),
):
    proj = ResearchProject(
        workspace_id=workspace_id,
        name=body.name.strip(),
        description=body.description,
        created_by=user.id,
    )
    db.add(proj)
    await db.commit()
    await db.refresh(proj)
    return {"id": str(proj.id), "name": proj.name, "description": proj.description}


@router.get("/research-projects")
async def list_projects(
    workspace_id: UUID = Depends(get_workspace_id),
    _: WorkspaceMember = Depends(require_role("viewer")),
    db: AsyncSession = Depends(get_db),
):
    rows = list(
        await db.scalars(
            select(ResearchProject)
            .where(ResearchProject.workspace_id == workspace_id, ResearchProject.archived_at.is_(None))
            .order_by(ResearchProject.created_at.desc())
        )
    )
    return {"items": [{"id": str(p.id), "name": p.name, "description": p.description} for p in rows]}


class StartRunRequest(BaseModel):
    question: str = Field(min_length=5, max_length=4000)
    scope: dict = Field(default_factory=dict)
    options: dict = Field(default_factory=dict)


@router.post("/research-projects/{project_id}/runs", status_code=status.HTTP_202_ACCEPTED)
async def start_research_run(
    project_id: UUID,
    body: StartRunRequest,
    background_tasks: BackgroundTasks,
    user: User = Depends(get_current_user),
    workspace_id: UUID = Depends(get_workspace_id),
    _: WorkspaceMember = Depends(require_role("editor")),
    db: AsyncSession = Depends(get_db),
):
    proj = await db.get(ResearchProject, project_id)
    if not proj or proj.workspace_id != workspace_id:
        raise NotFoundError("Research project not found")

    settings = get_settings()
    rq = ResearchQuery(
        project_id=proj.id,
        workspace_id=workspace_id,
        user_id=user.id,
        query_type="RESEARCH",
        query_text=body.question,
        filters=body.scope.get("filters", {}),
        options=body.options,
    )
    db.add(rq)
    await db.flush()

    run = ResearchRun(
        research_query_id=rq.id,
        workspace_id=workspace_id,
        status="QUEUED",
        llm_model=settings.llm_model,
        embedding_model=settings.embedding_model,
        reranker_model=settings.reranker_model,
        prompt_versions={"planner": "v1", "legal_reasoning": "v1"},
        parameters=body.options,
    )
    db.add(run)
    await db.commit()
    await db.refresh(run)

    background_tasks.add_task(_run_workflow_bg, run.id)
    return {
        "run_id": str(run.id),
        "status": run.status,
        "events_url": f"/api/v1/research-runs/{run.id}/events",
    }


async def _run_workflow_bg(run_id: UUID) -> None:
    from app.core.db import get_session_factory

    async with get_session_factory()() as session:
        await execute_research_workflow(session, run_id)


@router.get("/research-runs/{run_id}")
async def get_research_run(
    run_id: UUID,
    workspace_id: UUID = Depends(get_workspace_id),
    _: WorkspaceMember = Depends(require_role("viewer")),
    db: AsyncSession = Depends(get_db),
):
    run = await db.get(ResearchRun, run_id)
    if not run or run.workspace_id != workspace_id:
        raise NotFoundError("Research run not found")
    agents = list(await db.scalars(select(AgentRun).where(AgentRun.research_run_id == run.id)))
    return {
        "run_id": str(run.id),
        "status": run.status,
        "plan": run.plan,
        "state_snapshot": run.state_snapshot,
        "agents": [
            {
                "agent_run_id": str(a.id),
                "agent": a.agent_name,
                "status": a.status,
                "attempt": a.attempt,
                "output": a.output_data,
            }
            for a in agents
        ],
        "models": {
            "llm": run.llm_model,
            "embedding": run.embedding_model,
            "reranker": run.reranker_model,
        },
    }


class SaveItemRequest(BaseModel):
    document_id: UUID
    chunk_id: UUID | None = None
    note: str | None = None


@router.post("/projects/{project_id}/saved-items", status_code=status.HTTP_201_CREATED)
async def save_item(
    project_id: UUID,
    body: SaveItemRequest,
    user: User = Depends(get_current_user),
    workspace_id: UUID = Depends(get_workspace_id),
    _: WorkspaceMember = Depends(require_role("editor")),
    db: AsyncSession = Depends(get_db),
):
    item = SavedItem(
        project_id=project_id,
        workspace_id=workspace_id,
        document_id=body.document_id,
        chunk_id=body.chunk_id,
        note=body.note,
        created_by=user.id,
    )
    db.add(item)
    await db.commit()
    return {"id": str(item.id)}


@router.get("/history")
async def get_history(
    workspace_id: UUID = Depends(get_workspace_id),
    _: WorkspaceMember = Depends(require_role("viewer")),
    db: AsyncSession = Depends(get_db),
):
    rows = list(
        await db.scalars(
            select(ResearchQuery)
            .where(ResearchQuery.workspace_id == workspace_id)
            .order_by(ResearchQuery.created_at.desc())
            .limit(50)
        )
    )
    return {
        "items": [
            {
                "query_id": str(r.id),
                "query_type": r.query_type,
                "query_text": r.query_text,
                "created_at": r.created_at.isoformat(),
            }
            for r in rows
        ]
    }

from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_workspace_id, require_role
from app.core.db import get_db
from app.models.identity import User, WorkspaceMember
from app.models.research import ResearchQuery
from app.modules.retrieval.service import grounded_answer, hybrid_search

router = APIRouter(prefix="/search", tags=["search"])


class SearchFilters(BaseModel):
    document_types: list[str] | None = None
    jurisdiction: str | None = None
    date_from: str | None = None
    date_to: str | None = None


class SearchScope(BaseModel):
    include_workspace: bool = True
    include_global: bool = True


class SearchOptions(BaseModel):
    top_k: int = Field(default=20, ge=1, le=100)
    dense_k: int = Field(default=100, ge=10, le=500)
    lexical_k: int = Field(default=100, ge=10, le=500)
    rerank_top_n: int = Field(default=50, ge=1, le=200)
    rrf_k: int = Field(default=60, ge=1, le=200)
    use_reranker: bool = True


class SearchRequest(BaseModel):
    query: str = Field(min_length=2, max_length=1000)
    scope: SearchScope = Field(default_factory=SearchScope)
    filters: SearchFilters = Field(default_factory=SearchFilters)
    options: SearchOptions = Field(default_factory=SearchOptions)


@router.post("")
async def search(
    body: SearchRequest,
    user: User = Depends(get_current_user),
    workspace_id: UUID = Depends(get_workspace_id),
    _: WorkspaceMember = Depends(require_role("viewer")),
    db: AsyncSession = Depends(get_db),
):
    rq = ResearchQuery(
        workspace_id=workspace_id,
        user_id=user.id,
        query_type="SEARCH",
        query_text=body.query,
        filters=body.filters.model_dump(exclude_none=True),
        options=body.options.model_dump(),
    )
    db.add(rq)
    await db.commit()

    res = await hybrid_search(
        db,
        workspace_id=workspace_id,
        query=body.query,
        include_workspace=body.scope.include_workspace,
        include_global=body.scope.include_global,
        filters=body.filters.model_dump(exclude_none=True),
        top_k=body.options.top_k,
        dense_k=body.options.dense_k,
        lexical_k=body.options.lexical_k,
        rerank_top_n=body.options.rerank_top_n,
        rrf_k=body.options.rrf_k,
        use_reranker=body.options.use_reranker,
    )
    res["query_id"] = str(rq.id)
    return res


@router.post("/answer")
async def search_answer(
    body: SearchRequest,
    user: User = Depends(get_current_user),
    workspace_id: UUID = Depends(get_workspace_id),
    _: WorkspaceMember = Depends(require_role("viewer")),
    db: AsyncSession = Depends(get_db),
):
    rq = ResearchQuery(
        workspace_id=workspace_id,
        user_id=user.id,
        query_type="ANSWER",
        query_text=body.query,
        filters=body.filters.model_dump(exclude_none=True),
    )
    db.add(rq)
    await db.commit()

    res = await grounded_answer(
        db,
        workspace_id=workspace_id,
        query=body.query,
        filters=body.filters.model_dump(exclude_none=True),
    )
    res["query_id"] = str(rq.id)
    return res

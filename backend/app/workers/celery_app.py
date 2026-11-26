import asyncio
from uuid import UUID

from celery import Celery
from sqlalchemy import select

from app.core.config import get_settings
from app.core.db import get_session_factory
from app.models.research import GraphOutbox
from app.modules.agents.workflow import execute_research_workflow
from app.modules.graph.service import sync_outbox_to_neo4j
from app.modules.ingestion.pipeline import process_ingestion_job

settings = get_settings()

celery_app = Celery("lexintel", broker=settings.redis_url, backend=settings.redis_url)
celery_app.conf.task_default_queue = "ingest"


@celery_app.task(name="lexintel.ingest_document")
def ingest_document_task(job_id: str) -> str:
    async def _run():
        async with get_session_factory()() as db:
            job = await process_ingestion_job(db, UUID(job_id))
            return job.status

    return asyncio.run(_run())


@celery_app.task(name="lexintel.run_research")
def run_research_task(run_id: str) -> str:
    async def _run():
        async with get_session_factory()() as db:
            run = await execute_research_workflow(db, UUID(run_id))
            return run.status

    return asyncio.run(_run())


@celery_app.task(name="lexintel.sync_graph_outbox")
def sync_graph_outbox_task() -> int:
    async def _run():
        async with get_session_factory()() as db:
            entries = list(
                await db.scalars(select(GraphOutbox).where(GraphOutbox.processed_at.is_(None)).limit(100))
            )
            count = sync_outbox_to_neo4j(entries)
            await db.commit()
            return count

    return asyncio.run(_run())

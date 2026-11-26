from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflictError, NotFoundError
from app.models.research import CitationVerification, GeneratedReport, ResearchQuery, ResearchRun

LEGAL_DISCLAIMER = (
    "LexIntel AI is a legal research support platform, not a substitute for qualified legal advice. "
    "AI-generated analysis requires independent professional review. Citation verification confirms "
    "textual presence in indexed sources only and does not establish that an authority remains good law."
)


async def create_report_for_run(db: AsyncSession, run_id: UUID, workspace_id: UUID) -> GeneratedReport:
    run = await db.get(ResearchRun, run_id)
    if not run or run.workspace_id != workspace_id:
        raise NotFoundError("Research run not found")

    rq = await db.get(ResearchQuery, run.research_query_id)
    snap = run.state_snapshot or {}
    ver_summary = snap.get("verification_summary", {})
    has_unverified = any(st != "VERIFIED" and cnt > 0 for st, cnt in ver_summary.items())

    max_ver = await db.scalar(
        select(func.coalesce(func.max(GeneratedReport.version), 0)).where(GeneratedReport.research_run_id == run_id)
    )
    next_ver = int(max_ver or 0) + 1

    content = {
        "sections": [
            {"type": "QUESTION", "content": rq.query_text if rq else ""},
            {"type": "AI_SUMMARY", "label": "AI-generated analysis", "content": snap.get("claims", [])},
            {"type": "AUTHORITIES", "items": snap.get("authorities", [])},
            {"type": "CONFLICTS", "items": snap.get("conflicts", [])},
            {"type": "GAPS", "items": snap.get("gaps", [])},
            {"type": "DISCLAIMER", "content": LEGAL_DISCLAIMER},
        ],
        "run_metadata": {
            "run_id": str(run.id),
            "models": {
                "llm": run.llm_model,
                "embedding": run.embedding_model,
                "reranker": run.reranker_model,
            },
            "created_at": datetime.now(UTC).isoformat(),
        },
    }

    report = GeneratedReport(
        research_run_id=run.id,
        workspace_id=workspace_id,
        version=next_ver,
        status="NEEDS_REVIEW" if has_unverified else "DRAFT",
        content=content,
        verification_summary=ver_summary,
    )
    db.add(report)
    await db.commit()
    await db.refresh(report)
    return report


async def finalize_report(
    db: AsyncSession,
    *,
    report_id: UUID,
    workspace_id: UUID,
    user_id: UUID,
    acknowledged_verification_ids: list[UUID],
) -> GeneratedReport:
    report = await db.get(GeneratedReport, report_id)
    if not report or report.workspace_id != workspace_id:
        raise NotFoundError("Report not found")

    ver_rows = list(
        await db.scalars(
            select(CitationVerification).where(CitationVerification.research_run_id == report.research_run_id)
        )
    )
    ack_set = set(acknowledged_verification_ids)
    unresolved = [v for v in ver_rows if v.status != "VERIFIED" and v.id not in ack_set and v.acknowledged_at is None]
    if unresolved:
        raise ConflictError(
            f"{len(unresolved)} non-VERIFIED citation(s) must be acknowledged before finalising report"
        )

    now = datetime.now(UTC)
    for v in ver_rows:
        if v.id in ack_set and v.acknowledged_at is None:
            v.acknowledged_by = user_id
            v.acknowledged_at = now

    report.status = "FINAL"
    report.finalized_by = user_id
    report.finalized_at = now
    await db.commit()
    await db.refresh(report)
    return report

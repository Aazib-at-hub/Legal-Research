import hashlib
from datetime import UTC, datetime
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, UploadFile, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_workspace_id, require_role
from app.core.config import get_settings
from app.core.db import get_db
from app.core.exceptions import LexIntelError, NotFoundError, ValidationError
from app.core.storage import get_storage
from app.models.documents import (
    DocumentChunk,
    DocumentVersion,
    IngestionJob,
    LegalDocument,
    LegalSource,
)
from app.models.identity import User, WorkspaceMember
from app.modules.audit.service import record_audit
from app.modules.ingestion.pipeline import process_ingestion_job

router = APIRouter(tags=["documents"])


async def _get_or_create_upload_source(db: AsyncSession) -> LegalSource:
    src = await db.scalar(select(LegalSource).where(LegalSource.code == "USER_UPLOAD"))
    if not src:
        src = LegalSource(
            code="USER_UPLOAD",
            name="User Upload",
            source_type="USER_UPLOAD",
            usage_flags={"bulk_download": False, "redistribution": False, "attribution_required": False},
        )
        db.add(src)
        await db.flush()
    return src


@router.post("/documents", status_code=status.HTTP_202_ACCEPTED)
async def upload_documents(
    background_tasks: BackgroundTasks,
    files: list[UploadFile] = File(...),
    document_type_hint: str = Form(default="judgment"),
    source_url: str | None = Form(default=None),
    user: User = Depends(get_current_user),
    workspace_id: UUID = Depends(get_workspace_id),
    _: WorkspaceMember = Depends(require_role("editor")),
    db: AsyncSession = Depends(get_db),
):
    settings = get_settings()
    if not files or len(files) > 20:
        raise ValidationError("Upload between 1 and 20 files")

    storage = get_storage()
    source = await _get_or_create_upload_source(db)
    results = []

    for f in files:
        raw = await f.read()
        if len(raw) > settings.max_upload_mb * 1024 * 1024:
            raise LexIntelError("PAYLOAD_TOO_LARGE", f"{f.filename} exceeds {settings.max_upload_mb} MB", 413)
        if not raw.startswith(b"%PDF-"):
            raise LexIntelError("UNSUPPORTED_MEDIA_TYPE", f"{f.filename} is not a valid PDF", 415)

        sha = hashlib.sha256(raw).hexdigest()
        existing_ver = await db.scalar(
            select(DocumentVersion)
            .join(LegalDocument, DocumentVersion.document_id == LegalDocument.id)
            .where(
                LegalDocument.workspace_id == workspace_id,
                LegalDocument.deleted_at.is_(None),
                DocumentVersion.sha256 == sha,
            )
        )
        if existing_ver:
            existing_job = await db.scalar(
                select(IngestionJob).where(IngestionJob.version_id == existing_ver.id)
            )
            results.append(
                {
                    "document_id": str(existing_ver.document_id),
                    "version_id": str(existing_ver.id),
                    "ingestion_job_id": str(existing_job.id) if existing_job else None,
                    "status": "COMPLETED",
                    "deduplicated": True,
                    "sha256": sha,
                }
            )
            continue

        doc = LegalDocument(
            workspace_id=workspace_id,
            visibility="WORKSPACE",
            uploaded_by=user.id,
            source_id=source.id,
            source_url=source_url,
            document_type=document_type_hint,
            title=f.filename or "Untitled Legal Document",
            ingestion_status="QUEUED",
        )
        db.add(doc)
        await db.flush()

        key = f"originals/{workspace_id}/{doc.id}/v1.pdf"
        storage.put_bytes(key, raw, "application/pdf")

        ver = DocumentVersion(
            document_id=doc.id,
            version_number=1,
            sha256=sha,
            storage_key_original=key,
            mime_type="application/pdf",
            file_size_bytes=len(raw),
        )
        db.add(ver)
        await db.flush()
        doc.current_version_id = ver.id

        job = IngestionJob(
            document_id=doc.id,
            version_id=ver.id,
            workspace_id=workspace_id,
            status="QUEUED",
        )
        db.add(job)
        await db.flush()

        await record_audit(
            db,
            action="DOCUMENT_UPLOADED",
            actor_user_id=user.id,
            workspace_id=workspace_id,
            resource_type="legal_document",
            resource_id=doc.id,
            details={"sha256": sha, "filename": f.filename},
        )
        await db.commit()

        # Run ingestion synchronously in background task (Celery task used in worker deployment)
        background_tasks.add_task(_run_ingestion_bg, job.id)
        results.append(
            {
                "document_id": str(doc.id),
                "version_id": str(ver.id),
                "ingestion_job_id": str(job.id),
                "status": "QUEUED",
                "deduplicated": False,
                "sha256": sha,
            }
        )

    return {"items": results}


async def _run_ingestion_bg(job_id: UUID) -> None:
    from app.core.db import get_session_factory

    async with get_session_factory()() as session:
        await process_ingestion_job(session, job_id)


@router.get("/ingestion-jobs/{job_id}")
async def get_ingestion_job(
    job_id: UUID,
    workspace_id: UUID = Depends(get_workspace_id),
    _: WorkspaceMember = Depends(require_role("viewer")),
    db: AsyncSession = Depends(get_db),
):
    job = await db.get(IngestionJob, job_id)
    if not job or job.workspace_id != workspace_id:
        raise NotFoundError("Ingestion job not found")
    return {
        "id": str(job.id),
        "document_id": str(job.document_id),
        "version_id": str(job.version_id),
        "status": job.status,
        "progress": job.progress,
        "stages": job.stages,
        "warnings": job.warnings,
        "error": job.error,
    }


@router.get("/documents")
async def list_documents(
    document_type: str | None = None,
    q: str | None = None,
    limit: int = 20,
    workspace_id: UUID = Depends(get_workspace_id),
    _: WorkspaceMember = Depends(require_role("viewer")),
    db: AsyncSession = Depends(get_db),
):
    stmt = (
        select(LegalDocument, LegalSource)
        .join(LegalSource, LegalDocument.source_id == LegalSource.id)
        .where(
            LegalDocument.deleted_at.is_(None),
            (LegalDocument.workspace_id == workspace_id) | (LegalDocument.visibility == "GLOBAL"),
        )
        .order_by(LegalDocument.created_at.desc())
        .limit(min(limit, 100))
    )
    if document_type:
        stmt = stmt.where(LegalDocument.document_type == document_type)
    if q:
        stmt = stmt.where(LegalDocument.title.ilike(f"%{q}%"))
    rows = (await db.execute(stmt)).all()
    return {
        "items": [
            {
                "id": str(doc.id),
                "title": doc.title,
                "document_type": doc.document_type,
                "jurisdiction": doc.jurisdiction,
                "judgment_date": doc.judgment_date.isoformat() if doc.judgment_date else None,
                "current_version_id": str(doc.current_version_id) if doc.current_version_id else None,
                "source": {"id": str(src.id), "name": src.name, "url": doc.source_url},
                "ingestion_status": doc.ingestion_status,
                "created_at": doc.created_at.isoformat(),
            }
            for doc, src in rows
        ],
        "next_cursor": None,
    }


@router.get("/documents/{document_id}")
async def get_document(
    document_id: UUID,
    workspace_id: UUID = Depends(get_workspace_id),
    _: WorkspaceMember = Depends(require_role("viewer")),
    db: AsyncSession = Depends(get_db),
):
    doc = await db.get(LegalDocument, document_id)
    if not doc or doc.deleted_at is not None or (doc.workspace_id != workspace_id and doc.visibility != "GLOBAL"):
        raise NotFoundError("Document not found")
    versions = list(
        await db.scalars(
            select(DocumentVersion)
            .where(DocumentVersion.document_id == doc.id)
            .order_by(DocumentVersion.version_number.desc())
        )
    )
    return {
        "id": str(doc.id),
        "title": doc.title,
        "document_type": doc.document_type,
        "jurisdiction": doc.jurisdiction,
        "ingestion_status": doc.ingestion_status,
        "metadata": doc.doc_metadata,
        "current_version_id": str(doc.current_version_id) if doc.current_version_id else None,
        "versions": [
            {
                "id": str(v.id),
                "version_number": v.version_number,
                "page_count": v.page_count,
                "ocr_pages": v.ocr_page_numbers,
                "ocr_mean_confidence": float(v.ocr_mean_confidence) if v.ocr_mean_confidence else None,
            }
            for v in versions
        ],
    }


@router.get("/documents/{document_id}/versions/{version_id}/paragraphs")
async def get_paragraphs(
    document_id: UUID,
    version_id: UUID,
    workspace_id: UUID = Depends(get_workspace_id),
    _: WorkspaceMember = Depends(require_role("viewer")),
    db: AsyncSession = Depends(get_db),
):
    doc = await db.get(LegalDocument, document_id)
    if not doc or doc.deleted_at is not None or (doc.workspace_id != workspace_id and doc.visibility != "GLOBAL"):
        raise NotFoundError("Document not found")
    chunks = list(
        await db.scalars(
            select(DocumentChunk)
            .where(DocumentChunk.document_version_id == version_id)
            .order_by(DocumentChunk.ordinal)
        )
    )
    return {
        "items": [
            {
                "paragraph_id": str(c.id),
                "labels": c.paragraph_labels,
                "is_official": c.paragraph_is_official,
                "page_start": c.page_start,
                "page_end": c.page_end,
                "char_start": c.char_start,
                "char_end": c.char_end,
                "text": c.text,
            }
            for c in chunks
        ]
    }


class PatchMetadataRequest(BaseModel):
    field: str = Field(pattern="^(title|case_name|court|judgment_date)$")
    value: str = Field(min_length=1, max_length=500)
    reason: str = Field(min_length=1, max_length=500)


@router.patch("/documents/{document_id}/metadata")
async def update_metadata(
    document_id: UUID,
    body: PatchMetadataRequest,
    user: User = Depends(get_current_user),
    workspace_id: UUID = Depends(get_workspace_id),
    _: WorkspaceMember = Depends(require_role("editor")),
    db: AsyncSession = Depends(get_db),
):
    doc = await db.get(LegalDocument, document_id)
    if not doc or doc.workspace_id != workspace_id or doc.deleted_at is not None:
        raise NotFoundError("Document not found")
    meta = dict(doc.doc_metadata or {})
    meta[body.field] = {"value": body.value, "method": "manual", "confidence": 1.0, "reason": body.reason}
    if body.field in ("title", "case_name"):
        doc.title = body.value
    doc.doc_metadata = meta
    await record_audit(
        db,
        action="METADATA_UPDATED",
        actor_user_id=user.id,
        workspace_id=workspace_id,
        resource_type="legal_document",
        resource_id=doc.id,
        details={"field": body.field, "value": body.value, "reason": body.reason},
    )
    await db.commit()
    return {"id": str(doc.id), "metadata": doc.doc_metadata}


@router.delete("/documents/{document_id}", status_code=status.HTTP_202_ACCEPTED)
async def delete_document(
    document_id: UUID,
    user: User = Depends(get_current_user),
    workspace_id: UUID = Depends(get_workspace_id),
    _: WorkspaceMember = Depends(require_role("editor")),
    db: AsyncSession = Depends(get_db),
):
    doc = await db.get(LegalDocument, document_id)
    if not doc or doc.workspace_id != workspace_id or doc.deleted_at is not None:
        raise NotFoundError("Document not found")
    doc.deleted_at = datetime.now(UTC)
    chunks = await db.scalars(select(DocumentChunk).where(DocumentChunk.document_id == doc.id))
    for c in chunks:
        c.is_active = False
    await record_audit(
        db,
        action="DOCUMENT_DELETED",
        actor_user_id=user.id,
        workspace_id=workspace_id,
        resource_type="legal_document",
        resource_id=doc.id,
    )
    await db.commit()
    return {"id": str(doc.id), "status": "DELETED"}

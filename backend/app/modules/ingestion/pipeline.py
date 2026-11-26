import io
import json
from datetime import UTC, datetime
from uuid import UUID

import pytesseract
from PIL import Image
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.ml import get_embedder
from app.core.storage import get_storage
from app.models.documents import DocumentChunk, DocumentVersion, IngestionJob, LegalDocument
from app.models.legal import Case, CaseCitation
from app.models.research import GraphOutbox
from app.modules.ingestion.parsers import (
    chunk_paragraphs,
    detect_paragraphs,
    extract_citations_from_text,
    extract_rule_metadata,
)


def extract_pdf_pages(pdf_bytes: bytes) -> tuple[list[tuple[int, str]], list[int], float | None, list[dict]]:
    """Extract per-page text with PyMuPDF (or pypdf fallback); Tesseract OCR on scanned pages."""
    settings = get_settings()
    try:
        import fitz  # PyMuPDF

        doc = fitz.open(stream=pdf_bytes, filetype="pdf")
        pages: list[tuple[int, str]] = []
        ocr_pages: list[int] = []
        ocr_confs: list[float] = []
        warnings: list[dict] = []

        for idx in range(len(doc)):
            page = doc[idx]
            page_num = idx + 1
            text = page.get_text("text").strip()
            if len(text) < settings.ocr_min_chars_per_page:
                pix = page.get_pixmap(dpi=200)
                img = Image.open(io.BytesIO(pix.tobytes("png")))
                try:
                    data = pytesseract.image_to_data(
                        img, lang=settings.ocr_languages, output_type=pytesseract.Output.DICT
                    )
                    words = [w for w in data.get("text", []) if w.strip()]
                    confs = [int(c) / 100.0 for c in data.get("conf", []) if str(c).isdigit() and int(c) >= 0]
                    text = " ".join(words)
                    ocr_pages.append(page_num)
                    if confs:
                        mean_c = sum(confs) / len(confs)
                        ocr_confs.append(mean_c)
                        if mean_c < settings.ocr_low_confidence_threshold:
                            warnings.append(
                                {
                                    "code": "LOW_OCR_CONFIDENCE",
                                    "pages": [page_num],
                                    "detail": f"mean conf {mean_c:.2f}",
                                }
                            )
                except Exception as exc:
                    warnings.append({"code": "OCR_FAILED", "pages": [page_num], "detail": str(exc)})
            pages.append((page_num, text))

        mean_ocr = (sum(ocr_confs) / len(ocr_confs)) if ocr_confs else None
        return pages, ocr_pages, mean_ocr, warnings
    except (ImportError, OSError):
        from pypdf import PdfReader

        reader = PdfReader(io.BytesIO(pdf_bytes))
        pages = [(idx + 1, (page.extract_text() or "").strip()) for idx, page in enumerate(reader.pages)]
        return pages, [], None, []


async def process_ingestion_job(db: AsyncSession, job_id: UUID) -> IngestionJob:
    job = await db.get(IngestionJob, job_id)
    if not job:
        raise ValueError(f"IngestionJob {job_id} not found")

    doc = await db.get(LegalDocument, job.document_id)
    version = await db.get(DocumentVersion, job.version_id)
    if not doc or not version:
        raise ValueError("Document or version missing")

    storage = get_storage()
    embedder = get_embedder()

    try:
        job.status = "EXTRACTING"
        doc.ingestion_status = "EXTRACTING"
        await db.flush()

        pdf_bytes = storage.get_bytes(version.storage_key_original)
        pages, ocr_pages, mean_ocr, warnings = extract_pdf_pages(pdf_bytes)

        version.page_count = len(pages)
        version.ocr_page_numbers = ocr_pages
        version.ocr_mean_confidence = mean_ocr
        version.extraction_tool_versions = {"extractor": "pymupdf/pypdf", "ocr": get_settings().ocr_engine}

        full_text = "\n\n".join(t for _, t in pages)
        text_key = f"derived/{doc.id}/{version.id}/extracted.json"
        storage.put_bytes(
            text_key,
            json.dumps({"pages": [{"page": p, "text": t} for p, t in pages]}).encode("utf-8"),
            "application/json",
        )
        version.storage_key_text = text_key

        job.status = "METADATA"
        meta = extract_rule_metadata(full_text)
        if "case_name" in meta and doc.document_type == "judgment":
            doc.title = meta["case_name"]["value"]
        doc.doc_metadata = meta

        # Create/update Case record for judgments
        case_row: Case | None = None
        if doc.document_type in ("judgment", "order"):
            case_name = meta.get("case_name", {}).get("value") or doc.title
            neutral = meta.get("neutral_citation", {}).get("value")
            aliases = [c["normalized"] for c in meta.get("citations", [])]
            case_row = Case(
                document_id=doc.id,
                workspace_id=doc.workspace_id,
                case_name=case_name,
                case_name_normalized=case_name.lower(),
                neutral_citation=neutral,
                citation_aliases=aliases,
            )
            db.add(case_row)
            await db.flush()
            db.add(
                GraphOutbox(
                    aggregate_type="Case",
                    aggregate_id=case_row.id,
                    operation="UPSERT",
                    payload={"name": case_row.case_name, "neutral_citation": neutral},
                )
            )

        job.status = "CHUNKING"
        paragraphs = detect_paragraphs(pages, doc.document_type)
        chunk_dicts = chunk_paragraphs(paragraphs)

        # Deactivate prior version chunks
        old_chunks = await db.scalars(
            select(DocumentChunk).where(
                DocumentChunk.document_id == doc.id, DocumentChunk.document_version_id != version.id
            )
        )
        for oc in old_chunks:
            oc.is_active = False

        texts_to_embed = [c["text"] for c in chunk_dicts]
        vectors = embedder.embed_texts(texts_to_embed) if texts_to_embed else []
        now = datetime.now(UTC)

        created_chunks: list[DocumentChunk] = []
        for idx, c in enumerate(chunk_dicts):
            chunk = DocumentChunk(
                document_version_id=version.id,
                document_id=doc.id,
                workspace_id=doc.workspace_id,
                visibility=doc.visibility,
                chunk_level=c["chunk_level"],
                ordinal=c["ordinal"],
                structure_path=c["structure_path"],
                paragraph_labels=c["paragraph_labels"],
                paragraph_is_official=c["paragraph_is_official"],
                page_start=c["page_start"],
                page_end=c["page_end"],
                char_start=c["char_start"],
                char_end=c["char_end"],
                text=c["text"],
                text_normalized_hash=c["text_normalized_hash"],
                token_count=c["token_count"],
                document_type=doc.document_type,
                jurisdiction=doc.jurisdiction,
                fts=c["text"],
                embedding=vectors[idx] if idx < len(vectors) else None,
                embedding_model=embedder.model_name,
                embedding_model_revision=embedder.revision,
                embedding_dim=embedder.dim,
                embedded_at=now,
                ocr_confidence=mean_ocr,
                is_active=True,
            )
            db.add(chunk)
            created_chunks.append(chunk)
        await db.flush()

        # Extract citations per chunk if this is a case
        if case_row:
            for chunk in created_chunks:
                for cit in extract_citations_from_text(chunk.text):
                    # Try resolving against existing cases
                    target = await db.scalar(select(Case).where(Case.neutral_citation == cit.raw_text))
                    cc = CaseCitation(
                        citing_case_id=case_row.id,
                        citing_document_version_id=version.id,
                        cited_case_id=target.id if target else None,
                        raw_text=cit.raw_text,
                        normalized_citation=cit.normalized,
                        citation_type=cit.citation_type,
                        chunk_id=chunk.id,
                        page=chunk.page_start,
                        paragraph_label=chunk.paragraph_labels[0] if chunk.paragraph_labels else None,
                        char_start=cit.char_start,
                        char_end=cit.char_end,
                        resolution_status="RESOLVED" if target else "UNRESOLVED",
                        resolution_method="ALIAS_EXACT" if target else None,
                        resolution_confidence=1.0 if target else None,
                    )
                    db.add(cc)

        job.warnings = warnings
        job.progress = {"pages_total": len(pages), "pages_done": len(pages), "chunks": len(created_chunks)}
        job.status = "PARTIAL" if any(w["code"] == "OCR_FAILED" for w in warnings) else "COMPLETED"
        doc.ingestion_status = job.status
        await db.commit()
        return job

    except Exception as exc:
        job.status = "FAILED"
        job.error = {"message": str(exc)}
        doc.ingestion_status = "FAILED"
        await db.commit()
        return job

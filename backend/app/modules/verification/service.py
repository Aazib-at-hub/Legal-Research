import re
import unicodedata
from datetime import UTC, datetime
from uuid import UUID

from rapidfuzz import fuzz
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.models.documents import DocumentChunk, LegalDocument
from app.models.legal import Case
from app.models.research import CitationVerification
from app.modules.ingestion.parsers import normalize_citation

VERIFIER_VERSION = "1.0.0"


def normalize_for_quote_comparison(text: str) -> str:
    text = unicodedata.normalize("NFKC", text)
    text = (
        text.replace("\u2018", "'")
        .replace("\u2019", "'")
        .replace("\u201c", '"')
        .replace("\u201d", '"')
        .replace("\u2013", "-")
        .replace("\u2014", "-")
    )
    text = re.sub(r"-\s*\n\s*", "", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def normalize_case_name(name: str) -> str:
    s = name.lower()
    s = re.sub(r"\b(v\.?|vs\.?|versus|state of|union of)\b", " ", s)
    s = re.sub(r"[^a-z0-9\s]", " ", s)
    return " ".join(s.split())


def check_quotation(quotation: str, corpus_text: str) -> dict:
    if quotation in corpus_text:
        return {"passed": True, "method": "EXACT", "similarity": 1.0, "diff": None}

    norm_q = normalize_for_quote_comparison(quotation)
    norm_c = normalize_for_quote_comparison(corpus_text)
    if norm_q in norm_c:
        return {"passed": True, "method": "NORMALIZED_EXACT", "similarity": 1.0, "diff": None}

    # Ellipsis handling: split into segments and verify ordered appearance
    if "..." in norm_q or "…" in norm_q:
        parts = [p.strip() for p in re.split(r"\.\.\.|…", norm_q) if p.strip()]
        pos = 0
        all_found = True
        for part in parts:
            idx = norm_c.find(part, pos)
            if idx == -1:
                all_found = False
                break
            pos = idx + len(part)
        if all_found and parts:
            return {"passed": True, "method": "ELLIPSIS_SEGMENTS", "similarity": 0.99, "diff": None}

    ratio = fuzz.partial_ratio(norm_q, norm_c) / 100.0
    if ratio >= 0.98:
        return {"passed": True, "method": "FUZZY_PUNCT", "similarity": round(ratio, 4), "diff": None}
    return {
        "passed": False,
        "method": "FUZZY_MISMATCH",
        "similarity": round(ratio, 4),
        "diff": f"Best fuzzy similarity {ratio:.2f} below threshold 0.98",
    }


async def verify_single_citation(
    db: AsyncSession,
    *,
    workspace_id: UUID,
    citation_text: str,
    case_name: str | None = None,
    pinpoint_paragraph: str | None = None,
    pinpoint_page: int | None = None,
    quotation: str | None = None,
    expected_document_version_id: UUID | None = None,
    report_id: UUID | None = None,
    research_run_id: UUID | None = None,
) -> CitationVerification:
    settings = get_settings()
    norm_cit, _ = normalize_citation(citation_text)

    # 1. Resolve citation in visible scope (GLOBAL + current workspace)
    stmt = (
        select(Case, LegalDocument)
        .join(LegalDocument, Case.document_id == LegalDocument.id)
        .where((LegalDocument.workspace_id == workspace_id) | (LegalDocument.visibility == "GLOBAL"))
    )
    rows = (await db.execute(stmt)).all()

    candidates: list[tuple[Case, LegalDocument]] = []
    for c, d in rows:
        aliases = c.citation_aliases or []
        if (norm_cit and norm_cit in aliases) or (c.neutral_citation and c.neutral_citation.strip() == citation_text.strip()):
            candidates.append((c, d))

    # Fallback: case name fuzzy match
    if not candidates and case_name:
        target_norm = normalize_case_name(case_name)
        for c, d in rows:
            score = fuzz.token_set_ratio(target_norm, normalize_case_name(c.case_name)) / 100.0
            if score >= 0.85:
                candidates.append((c, d))

    now = datetime.now(UTC)

    if not candidates:
        rec = CitationVerification(
            workspace_id=workspace_id,
            report_id=report_id,
            research_run_id=research_run_id,
            original_citation=citation_text,
            original_case_name=case_name,
            pinpoint={"paragraph": pinpoint_paragraph, "page": pinpoint_page},
            quotation=quotation,
            status="SOURCE_NOT_FOUND",
            checks={"citation_resolved": False},
            verifier_version=VERIFIER_VERSION,
            verified_at=now,
        )
        db.add(rec)
        await db.flush()
        return rec

    if len(candidates) > 1:
        rec = CitationVerification(
            workspace_id=workspace_id,
            report_id=report_id,
            research_run_id=research_run_id,
            original_citation=citation_text,
            original_case_name=case_name,
            pinpoint={"paragraph": pinpoint_paragraph, "page": pinpoint_page},
            quotation=quotation,
            status="CONFLICTING_SOURCE",
            checks={"citation_resolved": False, "conflict": "Multiple matching cases"},
            candidate_matches=[{"case_id": str(c.id), "case_name": c.case_name} for c, _ in candidates],
            verifier_version=VERIFIER_VERSION,
            verified_at=now,
        )
        db.add(rec)
        await db.flush()
        return rec

    case_obj, doc_obj = candidates[0]
    version_id = expected_document_version_id or doc_obj.current_version_id
    is_current = version_id == doc_obj.current_version_id

    # Case name check
    name_check = {"passed": True, "score": 1.0}
    if case_name:
        score = fuzz.token_set_ratio(normalize_case_name(case_name), normalize_case_name(case_obj.case_name)) / 100.0
        name_check = {"passed": score >= 0.85, "partial": 0.70 <= score < 0.85, "score": round(score, 4)}
        if score < 0.70:
            rec = CitationVerification(
                workspace_id=workspace_id,
                report_id=report_id,
                research_run_id=research_run_id,
                original_citation=citation_text,
                original_case_name=case_name,
                pinpoint={"paragraph": pinpoint_paragraph, "page": pinpoint_page},
                quotation=quotation,
                resolved_case_id=case_obj.id,
                resolved_document_version_id=version_id,
                is_current_version=is_current,
                status="CONFLICTING_SOURCE",
                checks={"citation_resolved": True, "case_name_match": name_check},
                verifier_version=VERIFIER_VERSION,
                verified_at=now,
            )
            db.add(rec)
            await db.flush()
            return rec

    # Load chunks for version
    chunks = list(
        await db.scalars(
            select(DocumentChunk)
            .where(DocumentChunk.document_version_id == version_id)
            .order_by(DocumentChunk.ordinal)
        )
    )

    # Pinpoint check
    pinpoint_passed = True
    scoped_chunks = chunks
    if pinpoint_paragraph or pinpoint_page:
        matched = [
            ch
            for ch in chunks
            if (not pinpoint_paragraph or pinpoint_paragraph in (ch.paragraph_labels or []))
            and (not pinpoint_page or (ch.page_start <= pinpoint_page <= ch.page_end))
        ]
        if matched:
            scoped_chunks = matched
        else:
            pinpoint_passed = False

    # Quotation check
    quote_check = None
    if quotation:
        scoped_text = "\n".join(ch.text for ch in scoped_chunks)
        quote_check = check_quotation(quotation, scoped_text)
        if not quote_check["passed"] and not pinpoint_passed:
            # Try full document if pinpoint missed
            full_text = "\n".join(ch.text for ch in chunks)
            quote_check = check_quotation(quotation, full_text)

    ocr_low = any(
        ch.ocr_confidence is not None and float(ch.ocr_confidence) < settings.ocr_low_confidence_threshold
        for ch in scoped_chunks
    )

    # Aggregate final status (SRS §21.3)
    if quote_check and not quote_check["passed"]:
        status = "QUOTATION_MISMATCH"
    elif (
        not pinpoint_passed
        or ocr_low
        or name_check.get("partial", False)
        or not is_current
    ):
        status = "PARTIALLY_VERIFIED"
    else:
        status = "VERIFIED"

    rec = CitationVerification(
        workspace_id=workspace_id,
        report_id=report_id,
        research_run_id=research_run_id,
        original_citation=citation_text,
        original_case_name=case_name,
        pinpoint={"paragraph": pinpoint_paragraph, "page": pinpoint_page},
        quotation=quotation,
        resolved_case_id=case_obj.id,
        resolved_document_version_id=version_id,
        is_current_version=is_current,
        status=status,
        checks={
            "citation_resolved": True,
            "case_name_match": name_check,
            "pinpoint_located": {"passed": pinpoint_passed, "paragraph": pinpoint_paragraph, "page": pinpoint_page},
            "quotation": quote_check,
            "ocr_low_confidence": ocr_low,
        },
        verifier_version=VERIFIER_VERSION,
        verified_at=now,
    )
    db.add(rec)
    await db.flush()
    return rec

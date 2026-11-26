import hashlib
import re
from dataclasses import dataclass

# Deterministic Indian legal citation patterns (SRS §16.2, §18.2)
NEUTRAL_INSC_RE = re.compile(r"\b((?:19|20)\d{2})\s+INSC\s+(\d+)\b")
SCC_RE = re.compile(r"\((\d{4})\)\s+(\d+)\s+SCC\s+(\d+)")
AIR_RE = re.compile(r"\bAIR\s+((?:19|20)\d{2})\s+(SC|[A-Z]{2,5})\s+(\d+)\b")
SCR_RE = re.compile(r"\((\d{4})\)\s+(\d+)\s+SCR\s+(\d+)")
SCALE_RE = re.compile(r"\((\d{4})\)\s+(\d+)\s+SCALE\s+(\d+)")
CRI_LJ_RE = re.compile(r"\b((?:19|20)\d{2})\s+Cri\.?\s*L\.?J\.?\s+(\d+)\b", re.I)

CASE_NAME_RE = re.compile(
    r"([A-Z][A-Za-z0-9\s.,&'()-]{2,80}\s+(?:v\.?|vs\.?|versus)\s+[A-Z][A-Za-z0-9\s.,&'()-]{2,80})"
)
DATE_RE = re.compile(
    r"\b(\d{1,2}[./-]\d{1,2}[./-](?:19|20)\d{2}|\d{1,2}\s+(?:January|February|March|April|May|June|July|August|September|October|November|December)\s+(?:19|20)\d{2})\b",
    re.I,
)
PARA_NUMBER_RE = re.compile(r"^\s*(?:(\d{1,4})\.|\[(\d{1,4})\]|\((\d{1,4})\))\s+(.+)$")
SECTION_RE = re.compile(r"^\s*(?:Section|Sec\.|Article|Art\.)\s+(\d+[A-Z]?)\b[.:—-]?\s*(.*)$", re.I)

COURT_ALIASES = {
    "supreme court of india": "Supreme Court of India",
    "in the supreme court of india": "Supreme Court of India",
    "high court of delhi": "High Court of Delhi",
    "delhi high court": "High Court of Delhi",
    "high court of judicature at bombay": "Bombay High Court",
    "bombay high court": "Bombay High Court",
    "high court of judicature at madras": "Madras High Court",
    "calcutta high court": "Calcutta High Court",
    "karnataka high court": "Karnataka High Court",
}


@dataclass
class ExtractedCitation:
    raw_text: str
    normalized: str
    citation_type: str
    char_start: int
    char_end: int


@dataclass
class DetectedParagraph:
    label: str
    is_official: bool
    text: str
    page_start: int
    page_end: int
    char_start: int
    char_end: int
    structure_path: list[str]


def normalize_citation(raw: str) -> tuple[str | None, str]:
    raw_clean = " ".join(raw.split())
    if m := NEUTRAL_INSC_RE.search(raw_clean):
        return f"INSC|{m.group(1)}|{m.group(2)}", "NEUTRAL"
    if m := SCC_RE.search(raw_clean):
        return f"SCC|{m.group(1)}|{m.group(2)}|{m.group(3)}", "REPORTER"
    if m := AIR_RE.search(raw_clean):
        return f"AIR|{m.group(1)}|{m.group(2).upper()}|{m.group(3)}", "REPORTER"
    if m := SCR_RE.search(raw_clean):
        return f"SCR|{m.group(1)}|{m.group(2)}|{m.group(3)}", "REPORTER"
    if m := SCALE_RE.search(raw_clean):
        return f"SCALE|{m.group(1)}|{m.group(2)}|{m.group(3)}", "REPORTER"
    if m := CRI_LJ_RE.search(raw_clean):
        return f"CRILJ|{m.group(1)}|{m.group(2)}", "REPORTER"
    return None, "CASE_NAME_ONLY"


def extract_citations_from_text(text: str) -> list[ExtractedCitation]:
    results: list[ExtractedCitation] = []
    seen_spans: set[tuple[int, int]] = set()
    for pattern in (NEUTRAL_INSC_RE, SCC_RE, AIR_RE, SCR_RE, SCALE_RE, CRI_LJ_RE):
        for m in pattern.finditer(text):
            span = (m.start(), m.end())
            if span in seen_spans:
                continue
            seen_spans.add(span)
            raw = m.group(0)
            norm, ctype = normalize_citation(raw)
            if norm:
                results.append(
                    ExtractedCitation(
                        raw_text=raw,
                        normalized=norm,
                        citation_type=ctype,
                        char_start=m.start(),
                        char_end=m.end(),
                    )
                )
    results.sort(key=lambda x: x.char_start)
    return results


def extract_rule_metadata(text: str) -> dict:
    head = text[:4000]
    meta: dict = {}

    lower_head = head.lower()
    for alias, canonical in COURT_ALIASES.items():
        if alias in lower_head:
            meta["court"] = {"value": canonical, "method": "rule", "confidence": 0.95}
            break

    if m := CASE_NAME_RE.search(head):
        meta["case_name"] = {"value": " ".join(m.group(1).split()), "method": "rule", "confidence": 0.85}

    if m := DATE_RE.search(head):
        meta["judgment_date_raw"] = {"value": m.group(1), "method": "rule", "confidence": 0.85}

    citations = extract_citations_from_text(head)
    if citations:
        neutral = [c for c in citations if c.citation_type == "NEUTRAL"]
        if neutral:
            meta["neutral_citation"] = {"value": neutral[0].raw_text, "method": "rule", "confidence": 0.98}
        meta["citations"] = [
            {"raw": c.raw_text, "normalized": c.normalized, "type": c.citation_type} for c in citations
        ]

    return meta


def detect_paragraphs(pages: list[tuple[int, str]], doc_type: str = "judgment") -> list[DetectedParagraph]:
    """Identify official numbered paragraphs or statutory sections; fallback to system labels."""
    paragraphs: list[DetectedParagraph] = []
    char_cursor = 0
    system_idx = 1
    last_official = 0
    current_section = "Judgment" if doc_type != "statute" else "Statute"

    for page_num, page_text in pages:
        blocks = [b.strip() for b in re.split(r"\n\s*\n", page_text) if b.strip()]
        for block in blocks:
            start = char_cursor
            end = start + len(block)
            char_cursor = end + 2

            if doc_type == "statute":
                if sm := SECTION_RE.match(block):
                    sec_label = sm.group(1)
                    current_section = f"Section {sec_label}"
                    paragraphs.append(
                        DetectedParagraph(
                            label=sec_label,
                            is_official=True,
                            text=block,
                            page_start=page_num,
                            page_end=page_num,
                            char_start=start,
                            char_end=end,
                            structure_path=[current_section],
                        )
                    )
                    continue

            if pm := PARA_NUMBER_RE.match(block):
                num_str = pm.group(1) or pm.group(2) or pm.group(3)
                num_val = int(num_str)
                if num_val >= last_official and (last_official == 0 or num_val - last_official <= 5):
                    last_official = num_val
                    paragraphs.append(
                        DetectedParagraph(
                            label=num_str,
                            is_official=True,
                            text=block,
                            page_start=page_num,
                            page_end=page_num,
                            char_start=start,
                            char_end=end,
                            structure_path=[current_section, f"Para {num_str}"],
                        )
                    )
                    continue

            label = f"S{system_idx}"
            system_idx += 1
            paragraphs.append(
                DetectedParagraph(
                    label=label,
                    is_official=False,
                    text=block,
                    page_start=page_num,
                    page_end=page_num,
                    char_start=start,
                    char_end=end,
                    structure_path=[current_section, f"System {label}"],
                )
            )
    return paragraphs


def chunk_paragraphs(paragraphs: list[DetectedParagraph], max_tokens: int = 450, min_tokens: int = 60) -> list[dict]:
    """Legal-aware chunking preserving paragraph boundaries and provenance (SRS §16.8)."""
    chunks: list[dict] = []
    ordinal = 0
    i = 0
    while i < len(paragraphs):
        p = paragraphs[i]
        words = p.text.split()
        tok_est = int(len(words) * 1.3)

        # Merge very short adjacent paragraphs if same official status
        if tok_est < min_tokens and i + 1 < len(paragraphs) and paragraphs[i + 1].is_official == p.is_official:
            nxt = paragraphs[i + 1]
            merged_text = f"{p.text}\n\n{nxt.text}"
            chunks.append(
                {
                    "ordinal": ordinal,
                    "chunk_level": "PARAGRAPH",
                    "structure_path": p.structure_path,
                    "paragraph_labels": [p.label, nxt.label],
                    "paragraph_is_official": p.is_official,
                    "page_start": p.page_start,
                    "page_end": nxt.page_end,
                    "char_start": p.char_start,
                    "char_end": nxt.char_end,
                    "text": merged_text,
                    "text_normalized_hash": hashlib.sha256(" ".join(merged_text.split()).encode()).hexdigest(),
                    "token_count": int(len(merged_text.split()) * 1.3),
                }
            )
            ordinal += 1
            i += 2
            continue

        if tok_est <= max_tokens:
            chunks.append(
                {
                    "ordinal": ordinal,
                    "chunk_level": "PARAGRAPH",
                    "structure_path": p.structure_path,
                    "paragraph_labels": [p.label],
                    "paragraph_is_official": p.is_official,
                    "page_start": p.page_start,
                    "page_end": p.page_end,
                    "char_start": p.char_start,
                    "char_end": p.char_end,
                    "text": p.text,
                    "text_normalized_hash": hashlib.sha256(" ".join(p.text.split()).encode()).hexdigest(),
                    "token_count": max(tok_est, 1),
                }
            )
            ordinal += 1
        else:
            # Split long paragraph at sentence boundaries
            sentences = re.split(r"(?<=[.!?])\s+", p.text)
            buf: list[str] = []
            buf_tok = 0
            offset = p.char_start
            for sent in sentences:
                s_tok = max(int(len(sent.split()) * 1.3), 1)
                if buf and buf_tok + s_tok > max_tokens:
                    sub_text = " ".join(buf)
                    chunks.append(
                        {
                            "ordinal": ordinal,
                            "chunk_level": "SUBPARAGRAPH",
                            "structure_path": p.structure_path,
                            "paragraph_labels": [p.label],
                            "paragraph_is_official": p.is_official,
                            "page_start": p.page_start,
                            "page_end": p.page_end,
                            "char_start": offset,
                            "char_end": offset + len(sub_text),
                            "text": sub_text,
                            "text_normalized_hash": hashlib.sha256(" ".join(sub_text.split()).encode()).hexdigest(),
                            "token_count": buf_tok,
                        }
                    )
                    ordinal += 1
                    offset += len(sub_text) + 1
                    buf = [sent]
                    buf_tok = s_tok
                else:
                    buf.append(sent)
                    buf_tok += s_tok
            if buf:
                sub_text = " ".join(buf)
                chunks.append(
                    {
                        "ordinal": ordinal,
                        "chunk_level": "SUBPARAGRAPH",
                        "structure_path": p.structure_path,
                        "paragraph_labels": [p.label],
                        "paragraph_is_official": p.is_official,
                        "page_start": p.page_start,
                        "page_end": p.page_end,
                        "char_start": offset,
                        "char_end": p.char_end,
                        "text": sub_text,
                        "text_normalized_hash": hashlib.sha256(" ".join(sub_text.split()).encode()).hexdigest(),
                        "token_count": max(buf_tok, 1),
                    }
                )
                ordinal += 1
        i += 1
    return chunks

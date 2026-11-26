# LexIntel AI — Product Requirements Document (PRD)

> **Status:** DRAFT v0.1 — pre-implementation. The repository contained no source code, configuration, or scripts at the time of writing. Everything described here is **PLANNED** unless explicitly marked otherwise. No feature is implemented.

---

## 1. Document Control

| Field | Value |
|---|---|
| Product | LexIntel AI |
| Document | Product Requirements Document |
| Version | 0.1 (Draft) |
| Date | 2026-11-26 |
| Status | Draft — pending human review |
| Owner | TBD (Product Owner) |
| Reviewers | TBD: Engineering Lead, AI/RAG Lead, Legal Domain Advisor (qualified Indian advocate), Security Lead |
| Companion documents | [SRS.md](./SRS.md), [../README.md](../README.md) |
| Initial jurisdiction | India |

### 1.1 Revision History

| Version | Date | Author | Change |
|---|---|---|---|
| 0.1 | 2026-11-26 | Documentation draft | Initial draft from architecture brief; repository empty |

### 1.2 Requirement ID Conventions

| Prefix | Meaning | Defined in |
|---|---|---|
| `PRD-G-xx` | Product goal | This document |
| `PRD-M-xx` | Success metric | This document |
| `US-xxx` | User story | This document |
| `PRD-F-xxx` | Product feature | This document |
| `FR-xxx` | Functional requirement | SRS |
| `NFR-xxx` | Non-functional requirement | SRS |
| `SEC-xxx` | Security requirement | SRS |
| `LEG-xxx` | Legal data integrity requirement | SRS |

Every `PRD-F` maps to one or more SRS requirements (see §17 and SRS §28).

---

## 2. Executive Summary

LexIntel AI is a planned **evidence-grounded legal research and document intelligence platform**, initially for Indian law. It helps legal researchers, law students, advocates, and legal professionals find, read, compare, and analyse judgments and legislation.

It is **not** a general-purpose legal chatbot. Its central design principle is **provenance**: every legal authority, quotation, paragraph reference, and statutory provision shown to a user must trace to a specific indexed source document, version, page, and paragraph. AI-generated analysis is visually and structurally separated from retrieved source text, and every citation passes through a deterministic verification step before a report is finalised.

Core capabilities:

1. **Legal Document Intelligence** — PDF ingestion (text and scanned/OCR), metadata extraction (case name, citation, court, date, judges), paragraph and provision detection, versioning, original preservation.
2. **Advanced Legal RAG** — legal-aware chunking, hybrid dense + lexical retrieval, Reciprocal Rank Fusion, cross-encoder reranking, metadata filtering, grounded generation.
3. **Legal Knowledge Graph** — Neo4j-derived index of cases, courts, judges, statutes, provisions, principles; extracted citation edges kept distinct from verified treatment edges.
4. **Agentic Research** — LangGraph workflow of five bounded agents (Planner, Case Research, Precedent Analysis, Legal Reasoning, Citation Auditor).
5. **Citation Verification** — deterministic resolution of citations and quotations against indexed sources with explicit statuses.
6. **Research Workspace** — projects, library, viewer, search, comparison, graph view, history, reports.

Architecture: Python/FastAPI modular monolith with background workers; PostgreSQL + pgvector as source of truth; Neo4j as a derived graph index; Redis; S3-compatible storage; React/TypeScript frontend.

---

## 3. Product Vision

> Make Indian legal research faster and more trustworthy by giving every researcher an assistant whose every claim can be checked against the primary source in one click.

## 4. Product Mission

Build a research support tool that:
- retrieves relevant primary legal material that keyword search misses;
- never presents an AI-generated statement as if it were source text;
- never fabricates authorities, citations, paragraphs, sections, or quotations;
- exposes uncertainty, source gaps, and jurisdictional limits rather than hiding them;
- respects source licensing and the confidentiality of user documents.

---

## 5. Problem Statement

| # | Problem | Consequence |
|---|---|---|
| P1 | Legal corpora (judgments, Acts, rules, notifications) are large, heterogeneous, and often scanned. | Manual research is slow; relevant material is missed. |
| P2 | Keyword search depends on exact terms; courts express the same principle in varied language. | Semantically relevant precedents are missed. |
| P3 | General-purpose LLMs hallucinate case names, citations, paragraph numbers, and quotations. | Professional and ethical risk if relied upon; documented incidents of fabricated citations being filed in courts globally. |
| P4 | A case being cited by another does not reveal *how* (followed, distinguished, overruled). | Users may rely on weakened or overruled precedent. |
| P5 | Legislation is amended, substituted, and repealed (e.g., replacement of IPC/CrPC/Evidence Act by BNS/BNSS/BSA effective 1 July 2024). | Risk of citing outdated provisions without temporal context. |
| P6 | Research notes, sources, and reasoning are scattered across tools. | Poor reproducibility and auditability. |

---

## 6. Market and User Context

- Indian legal research currently relies on a mix of free public sources (India Code, Indian Kanoon, court websites, eCourts) and commercial databases. (No market-size figures are asserted here; **OPEN QUESTION OQ-P01:** commission market research.)
- Users already work with PDFs of judgments, certified copies, and their own drafts.
- Trust is the primary adoption barrier for AI in legal work. The product's differentiator must be **verifiability**, not fluency.
- Bar Council of India rules restrict advertising/solicitation by advocates; the product must not be positioned as offering legal services or advice.

**Assumption A-P01:** Initial deployment is a self-hosted/single-organisation or small-team SaaS pilot, not a mass-market consumer product.

---

## 7. Target Audience

| Segment | Priority | Notes |
|---|---|---|
| Law students & academic researchers | Primary (MVP) | Tolerant of beta tooling, need explanations and sources. |
| Independent advocates / small chambers | Primary (V1) | Need speed, citation accuracy, confidentiality. |
| Legal researchers in firms / in-house teams | Secondary (V1+) | Need workspaces, sharing, audit. |
| Legal academics / policy researchers | Secondary | Statutory evolution, citation networks. |
| General public | **Not targeted** | Risk of treating output as legal advice. |

---

## 8. User Personas

### 8.1 Priya — Final-year LLB student
- **Goal:** Write a research paper on the right to privacy after a landmark constitutional judgment.
- **Behaviour:** Uses free search sites, copies paragraphs into notes.
- **Needs:** Find relevant judgments by concept; exact paragraph references for footnotes; understand how later cases treated the leading case.
- **Fear:** Citing a paragraph that doesn't exist.

### 8.2 Arjun — Advocate, 8 years practice, District & High Court
- **Goal:** Prepare written submissions on anticipatory bail under the new BNSS with references to precedents under the old CrPC.
- **Needs:** Map old CrPC sections to BNSS equivalents; find recent High Court judgments; verify every quotation before filing.
- **Fear:** Relying on an overruled or distinguished precedent; leaking client documents.

### 8.3 Meera — Senior legal researcher, mid-size firm
- **Goal:** Build a research memo for a partner on arbitration award challenges.
- **Needs:** Shared research projects, case comparison, report export, audit trail of sources.
- **Fear:** Unverifiable AI summaries; data leaving the firm's control.

### 8.4 Dr. Rao — Law professor
- **Goal:** Analyse how a Supreme Court principle propagated through High Courts.
- **Needs:** Citation network exploration, filtering by court/date, export of graph data.

### 8.5 Admin — Workspace / platform administrator
- **Goal:** Manage users, sources, ingestion jobs, retention, and audit logs.

---

## 9. User Pain Points

| ID | Pain point | Persona | Addressed by |
|---|---|---|---|
| PP-01 | Keyword search misses relevant cases | All | Hybrid retrieval (PRD-F-020..) |
| PP-02 | AI tools invent citations | Priya, Arjun | Citation verification (PRD-F-050..) |
| PP-03 | Hard to locate the exact paragraph | Priya, Meera | Paragraph indexing, viewer deep links |
| PP-04 | Unknown subsequent treatment of a case | Arjun, Dr. Rao | Knowledge graph, verified treatment edges |
| PP-05 | Scanned judgments unsearchable | Arjun | OCR pipeline |
| PP-06 | Old vs new criminal codes confusion | Arjun | Provision versioning, temporal flags |
| PP-07 | Research scattered, not reproducible | Meera | Projects, history, runs, reports |
| PP-08 | Confidentiality of uploads | Arjun, Meera | Workspace isolation, encryption, retention |

---

## 10. Product Goals

| ID | Goal |
|---|---|
| PRD-G-01 | Retrieve relevant Indian legal sources with higher recall than keyword-only search on the internal benchmark. |
| PRD-G-02 | Ensure zero fabricated authorities in finalised outputs: every cited authority resolves to an indexed document or is explicitly flagged. |
| PRD-G-03 | Make every claim traceable to document, version, page, and paragraph. |
| PRD-G-04 | Separate source text from AI analysis in all UI and exports. |
| PRD-G-05 | Distinguish extracted citations from verified legal treatment. |
| PRD-G-06 | Provide reproducible research runs (inputs, sources, model versions recorded). |
| PRD-G-07 | Protect confidentiality of user-uploaded documents through tenant isolation. |
| PRD-G-08 | Respect source licensing and access terms. |

---

## 11. Success Metrics

> All values below are **PROPOSED TARGETS**. **No measured results exist.** Targets must be revalidated after a baseline is measured on the benchmark (SRS §27.6).

| ID | Metric | Definition | Proposed target (MVP) | Proposed target (V1) | Measured |
|---|---|---|---|---|---|
| PRD-M-01 | Recall@10 (case discovery) | Fraction of gold relevant docs in top 10 | ≥ 0.70 | ≥ 0.80 | Not measured |
| PRD-M-02 | nDCG@10 | Graded relevance ranking quality | ≥ 0.60 | ≥ 0.70 | Not measured |
| PRD-M-03 | Citation resolution rate | Citations in outputs resolved to indexed docs | ≥ 0.95 | ≥ 0.98 | Not measured |
| PRD-M-04 | Exact quotation match rate | Quotations in final reports matching source (normalised) | 1.00 for quotations marked VERIFIED | 1.00 | Not measured |
| PRD-M-05 | Unsupported claim rate | Claims without supporting evidence (human-judged) | ≤ 0.10 | ≤ 0.05 | Not measured |
| PRD-M-06 | Fabricated authority rate in finalised reports | Authorities with no source and not flagged | 0 | 0 | Not measured |
| PRD-M-07 | Hybrid search p95 latency | API latency, excluding LLM generation | ≤ 2.5 s | ≤ 1.5 s | Not measured |
| PRD-M-08 | Agent workflow completion rate | Runs reaching COMPLETED or NEEDS_REVIEW without system error | ≥ 0.90 | ≥ 0.95 | Not measured |
| PRD-M-09 | OCR ingestion success | Scanned docs producing usable text | ≥ 0.90 | ≥ 0.95 | Not measured |
| PRD-M-10 | User-rated usefulness | Post-task survey (1–5) | ≥ 3.5 | ≥ 4.0 | Not measured |

---

## 12. Scope

### 12.1 MVP Scope (Release 0.x)
- Email/password authentication; single workspace per user plus invite-only shared workspace.
- Upload of PDFs (text and scanned) by users; manual import of public-domain legislation text from India Code where permitted.
- Ingestion pipeline: validation, PyMuPDF extraction, OCR fallback, metadata extraction (case name, neutral/reporter citation strings, court, date, judges), paragraph detection, legal-aware chunking, embeddings (BGE), pgvector + PostgreSQL FTS indexing.
- Hybrid search with filters (court, date range, document type, statute), RRF, cross-encoder reranking.
- Document viewer with paragraph/page deep links and highlight.
- Case details page (metadata, extracted citations, cited-by within corpus).
- Grounded Q&A with inline evidence and citation verification.
- Agentic research workflow (Planner → Case Research → Legal Reasoning → Citation Auditor); Precedent Analysis limited to extracted citations.
- Deterministic citation verifier with six statuses.
- Research projects, saved documents, research history.
- Markdown/HTML report view (no PDF/DOCX export).
- Neo4j derived graph: Case, Court, Judge, Statute, Provision, Citation; `CITES`, `DECIDED_BY`, `AUTHORED_BY`, `HAS_PROVISION`, `INTERPRETS` (extracted, unverified).
- Basic graph visualisation (ego network of a case).
- Audit logging; Langfuse tracing.

### 12.2 V1 Scope
- Workspace RBAC (owner/editor/viewer), sharing.
- Verified treatment edges (`FOLLOWS`, `DISTINGUISHES`, `OVERRULES`, `APPLIES`) via human-in-the-loop review queue.
- Legal Principle and Legal Topic entities with `RELATES_TO`.
- Case comparison (side by side, up to 4 cases).
- Precedent Analysis Agent with treatment classification (proposed, requiring review).
- Statute version timeline; repealed/amended flags; IPC↔BNS, CrPC↔BNSS, IEA↔BSA correspondence tables (curated, reviewed).
- Source connectors for India Code and permitted official court sites (subject to terms review).
- PDF/DOCX export of reports.
- Evaluation dashboard (benchmark runs over time).
- SSO (OIDC).

### 12.3 Future Scope
- Additional jurisdictions; regional language judgments (Hindi and others) with multilingual embeddings.
- Tribunal orders (NCLT, ITAT, etc.).
- Drafting assistance (explicitly out of MVP/V1).
- Alerts on new judgments citing saved cases.
- Collaborative annotation.
- Fine-tuned legal embedding/reranker models.

---

## 13. Out-of-Scope Features

| Feature | Reason |
|---|---|
| Legal advice to the public; "will I win" predictions | Ethical/regulatory risk; not a legal service provider |
| Outcome prediction / judge analytics | Ethical risk, bias, regulatory sensitivity |
| Automated court filing | Out of product scope |
| Unrestricted crawling/bulk download of third-party sites | Licensing/terms; see §25 |
| Commercial redistribution of third-party content | Licensing |
| Contract drafting/negotiation | Different product |
| Automatic assertion of `OVERRULES`/`FOLLOWS` without verification | Legal integrity (LEG requirements) |
| Real-time court cause lists / case status | Different data domain |
| Mobile native apps | Future |

---

## 14. Core Product Modules

| Module | Responsibility | Release |
|---|---|---|
| M1 Identity & Workspaces | Auth, users, workspaces, membership, RBAC | MVP (RBAC V1) |
| M2 Source Registry | Legal sources, provenance, licence/terms metadata, connectors | MVP (manual) / V1 (connectors) |
| M3 Document Ingestion | Upload, validation, extraction, OCR, metadata, structure, chunking | MVP |
| M4 Indexing | Embeddings, pgvector, FTS, model versioning | MVP |
| M5 Retrieval | Query understanding, hybrid search, RRF, reranking, filters | MVP |
| M6 Knowledge Graph | Entity resolution, Neo4j sync, traversal APIs | MVP (basic) / V1 |
| M7 Agentic Research | LangGraph workflow, agents, state, HITL | MVP (subset) / V1 |
| M8 Citation Verification | Deterministic resolution and quote matching | MVP |
| M9 Research Workspace UI | Dashboard, library, viewer, search, case pages, graph, projects, reports | MVP / V1 |
| M10 Reporting | Report assembly, evidence appendix, export | MVP (view) / V1 (export) |
| M11 Observability & Evaluation | Logs, traces, metrics, benchmark harness | MVP |
| M12 Administration | Ingestion monitoring, source admin, audit, retention | MVP (basic) |

---

## 15. User Journeys

### 15.1 J1 — Concept search to paragraph (Priya)
1. Logs in → dashboard.
2. Types "privacy as a fundamental right under Article 21" in search; filters Court = Supreme Court.
3. Sees ranked results: each shows case name, court, date, matched paragraph snippet, page/para number, and source badge.
4. Clicks a result → viewer opens at the exact paragraph, highlighted.
5. Saves paragraph to project "Privacy Paper" with a note.

### 15.2 J2 — Agentic research memo (Arjun)
1. Creates project; enters question: "What are the conditions for grant of anticipatory bail and how do they apply under BNSS?"
2. Planner shows decomposed sub-questions; Arjun approves/edits (human checkpoint, optional in MVP).
3. Run progresses: status panel shows each agent's state.
4. Draft report shows: Summary (AI analysis, labelled), Authorities (each with verification badge), Statutory provisions (with "replaced/repealed" flags), Conflicts, Gaps.
5. Citation Auditor flags one quotation as `QUOTATION_MISMATCH`; Arjun opens source, sees diff.
6. Arjun marks the report reviewed; report finalised with run metadata.

### 15.3 J3 — Upload confidential document (Meera)
1. Uploads a scanned arbitration award to private workspace.
2. Ingestion status: queued → extracting → OCR → metadata → indexed. Low OCR confidence warning shown.
3. Reviews extracted metadata, corrects case name; correction creates audit entry.
4. Document searchable only within the workspace.

### 15.4 J4 — Citation network (Dr. Rao)
1. Opens case details → "Graph" tab.
2. Sees cases cited by and citing the judgment within the corpus; edges styled: dashed = extracted citation (unverified), solid coloured = verified treatment.
3. Filters by court and year; exports node/edge list (V1).

### 15.5 J5 — Verify a list of citations
1. User pastes text containing citations and quotations into Citation Verification tool.
2. System extracts citations, resolves each, compares quotations, returns status table with links to source paragraphs.

---

## 16. User Stories

| ID | As a… | I want to… | So that… | Priority | Release |
|---|---|---|---|---|---|
| US-001 | user | register and log in securely | my research is private | Must | MVP |
| US-002 | user | upload PDF judgments | I can search and analyse them | Must | MVP |
| US-003 | user | see ingestion progress and errors | I know when documents are usable | Must | MVP |
| US-004 | user | correct extracted metadata | errors don't propagate | Should | MVP |
| US-005 | researcher | search by concept, not just keywords | I find relevant cases | Must | MVP |
| US-006 | researcher | filter by court, date, document type, statute | results are focused | Must | MVP |
| US-007 | researcher | open a result at the exact paragraph | I can read context | Must | MVP |
| US-008 | researcher | see which cases a judgment cites and which cite it | I understand its network | Must | MVP |
| US-009 | researcher | ask a research question and get a sourced answer | I save time | Must | MVP |
| US-010 | researcher | see each citation's verification status | I know what to trust | Must | MVP |
| US-011 | researcher | see AI analysis visually separated from quotes | I don't confuse them | Must | MVP |
| US-012 | researcher | be told when evidence is insufficient | I don't rely on guesses | Must | MVP |
| US-013 | advocate | know if a provision has been repealed/replaced | I cite current law | Must | V1 (basic flag MVP) |
| US-014 | advocate | compare cases side by side | I can distinguish precedents | Should | V1 |
| US-015 | researcher | see verified treatment (followed/overruled) | I assess precedent strength | Should | V1 |
| US-016 | reviewer | approve/reject proposed treatment edges | the graph is reliable | Should | V1 |
| US-017 | user | organise work in projects and see history | research is reproducible | Must | MVP |
| US-018 | user | share a project with colleagues with roles | we collaborate | Should | V1 |
| US-019 | user | export reports to PDF/DOCX | I use them offline | Could | V1 |
| US-020 | user | paste text and verify citations/quotations in it | I check drafts | Should | MVP |
| US-021 | admin | view audit logs | I meet compliance needs | Must | MVP |
| US-022 | admin | configure sources with licence/terms metadata | usage is compliant | Must | MVP |
| US-023 | admin | set retention for uploads | confidentiality obligations are met | Should | V1 |
| US-024 | researcher | approve the research plan before execution | the run targets my intent | Should | MVP (optional) |
| US-025 | user | delete my uploaded documents | I control my data | Must | MVP |

---

## 17. Feature Prioritization (MoSCoW)

| ID | Feature | MoSCoW | Release | SRS trace |
|---|---|---|---|---|
| PRD-F-001 | Authentication (email/password, JWT) | Must | MVP | FR-001–FR-005, SEC-001–SEC-006 |
| PRD-F-002 | Workspaces & membership | Must | MVP | FR-006–FR-009, SEC-010 |
| PRD-F-003 | Workspace RBAC & sharing | Should | V1 | FR-008, SEC-011 |
| PRD-F-004 | SSO (OIDC) | Could | V1 | FR-005 |
| PRD-F-010 | PDF upload & validation | Must | MVP | FR-010–FR-012, SEC-020 |
| PRD-F-011 | Text extraction (PyMuPDF) | Must | MVP | FR-013 |
| PRD-F-012 | OCR for scanned PDFs | Must | MVP | FR-014 |
| PRD-F-013 | Metadata extraction | Must | MVP | FR-015, FR-016 |
| PRD-F-014 | Paragraph & structure detection | Must | MVP | FR-017, FR-018 |
| PRD-F-015 | Document versioning & original preservation | Must | MVP | FR-019, LEG-001–LEG-003 |
| PRD-F-016 | Metadata correction | Should | MVP | FR-020 |
| PRD-F-017 | Source connectors (India Code, courts) | Should | V1 | FR-021, LEG-010–LEG-013 |
| PRD-F-020 | Legal-aware chunking | Must | MVP | FR-022 |
| PRD-F-021 | Embeddings + pgvector | Must | MVP | FR-023, FR-024 |
| PRD-F-022 | Full-text (BM25-style) indexing | Must | MVP | FR-025 |
| PRD-F-023 | Hybrid search + RRF + reranking | Must | MVP | FR-026–FR-030 |
| PRD-F-024 | Metadata filters | Must | MVP | FR-028 |
| PRD-F-025 | Grounded Q&A | Must | MVP | FR-031–FR-033, LEG-020 |
| PRD-F-026 | Low-confidence / insufficient evidence handling | Must | MVP | FR-034 |
| PRD-F-030 | Knowledge graph (extracted edges) | Must | MVP | FR-040–FR-043 |
| PRD-F-031 | Verified treatment edges + review queue | Should | V1 | FR-044, FR-045, LEG-030–LEG-032 |
| PRD-F-032 | Principles & topics | Could | V1 | FR-046 |
| PRD-F-033 | Graph visualisation | Should | MVP (basic) | FR-047 |
| PRD-F-034 | Graph-enhanced retrieval | Should | V1 | FR-029 |
| PRD-F-040 | Agentic research workflow | Must | MVP | FR-050–FR-058 |
| PRD-F-041 | Precedent analysis with treatment proposals | Should | V1 | FR-054 |
| PRD-F-042 | Human review checkpoints | Should | MVP | FR-057 |
| PRD-F-050 | Deterministic citation verification | Must | MVP | FR-060–FR-066, LEG-040–LEG-044 |
| PRD-F-051 | Standalone citation check tool | Should | MVP | FR-067 |
| PRD-F-060 | Dashboard, library, viewer | Must | MVP | FR-070–FR-073 |
| PRD-F-061 | Case details page | Must | MVP | FR-074 |
| PRD-F-062 | Case comparison | Should | V1 | FR-075 |
| PRD-F-063 | Projects, saved docs, history | Must | MVP | FR-076–FR-078 |
| PRD-F-070 | Report generation (view) | Must | MVP | FR-080–FR-082 |
| PRD-F-071 | Report export PDF/DOCX | Could | V1 | FR-083 |
| PRD-F-080 | Audit logging | Must | MVP | FR-090, SEC-040 |
| PRD-F-081 | Observability & evaluation harness | Must | MVP | FR-091, FR-092, NFR-030–NFR-034 |
| PRD-F-082 | Retention policies | Should | V1 | FR-093, SEC-050 |
| PRD-F-083 | Statute versions & repeal/substitution flags | Must (flag) / Should (timeline) | MVP/V1 | FR-035, LEG-050–LEG-052 |
| PRD-F-090 | Multilingual support | Won't (this release) | Future | — |
| PRD-F-091 | Outcome prediction | Won't | — | — |

---

## 18. Legal Document Intelligence Requirements

| ID | Requirement |
|---|---|
| PRD-LDI-01 | Accept PDF uploads (MVP limit proposed: 100 MB, 2,000 pages; **OQ-P02**). |
| PRD-LDI-02 | Detect text-layer vs scanned pages per page; apply OCR only where needed. |
| PRD-LDI-03 | Use PyMuPDF for extraction, preserving page numbers and block coordinates for highlighting. |
| PRD-LDI-04 | OCR engine: Tesseract (with `eng`, optionally `hin`) as default MVP assumption; pluggable to cloud OCR (**OQ-P03**). Store per-page OCR confidence. |
| PRD-LDI-05 | Extract: case title, parties, court, bench/judges, judgment date, neutral citation (e.g., `2023 INSC 123` format) and reporter citations (SCC, AIR, SCR, etc.) **as strings**, case number, document type. |
| PRD-LDI-06 | Every extracted field carries method (rule/ML/LLM/manual), confidence, and source span. |
| PRD-LDI-07 | Identify numbered paragraphs as printed in the judgment; when absent, generate system paragraph IDs clearly marked as *system-assigned*, never presented as official paragraph numbers. |
| PRD-LDI-08 | Detect statutory structure (Part/Chapter/Section/Sub-section/Clause/Proviso/Explanation) in legislation. |
| PRD-LDI-09 | Classify document type: judgment, order, statute, rule, notification, user note, other. |
| PRD-LDI-10 | Preserve original file immutably (content hash SHA-256); new uploads of changed content create a new version. |
| PRD-LDI-11 | LLM-assisted extraction may propose metadata but cannot overwrite rule-extracted values silently; conflicts are flagged. |

## 19. Advanced RAG Requirements

| ID | Requirement |
|---|---|
| PRD-RAG-01 | Chunk on legal structure (paragraphs, sections) with token limits; never split mid-sentence where avoidable; keep parent/child hierarchy. |
| PRD-RAG-02 | Each chunk carries: document ID, title, case name, court, jurisdiction, judgment date, page(s), paragraph number(s), source URL, document version, character offsets. |
| PRD-RAG-03 | Dense retrieval with BGE embeddings in pgvector; lexical retrieval with PostgreSQL FTS (ts_rank_cd) as MVP BM25 approximation (**OQ-P04**: true BM25 via ParadeDB/pg_search or OpenSearch). |
| PRD-RAG-04 | Fuse with Reciprocal Rank Fusion; rerank top-N with a cross-encoder (BGE reranker). |
| PRD-RAG-05 | Support metadata filters as hard constraints applied before ranking. |
| PRD-RAG-06 | Grounded generation: LLM may only cite evidence IDs present in its context; post-validated. |
| PRD-RAG-07 | When retrieval confidence is low or evidence insufficient, say so and show what was searched. |
| PRD-RAG-08 | Record embedding model name, version, and dimension per chunk; support re-embedding. |
| PRD-RAG-09 | Retrieval evaluation harness with benchmark and metrics (§11). |

## 20. Knowledge Graph Requirements

| ID | Requirement |
|---|---|
| PRD-KG-01 | Neo4j is a **derived** index; PostgreSQL is authoritative. Every node/edge stores the PostgreSQL ID it derives from. |
| PRD-KG-02 | Entities: Case, Court, Judge, Statute, Provision, LegalPrinciple, LegalTopic, Citation. |
| PRD-KG-03 | Relationships: CITES, FOLLOWS, DISTINGUISHES, OVERRULES, APPLIES, INTERPRETS, DECIDED_BY, AUTHORED_BY, HAS_PROVISION, RELATES_TO. |
| PRD-KG-04 | `CITES` = extracted mention; carries no implication of approval. |
| PRD-KG-05 | Treatment edges (FOLLOWS, DISTINGUISHES, OVERRULES, APPLIES) require evidence (source paragraph) and verification status (PROPOSED, HUMAN_VERIFIED, REJECTED, AUTHORITATIVE_SOURCE). UI shows only verified edges by default. |
| PRD-KG-06 | Graph can be fully rebuilt from PostgreSQL. |
| PRD-KG-07 | Duplicate entity resolution (same case, multiple citations) with reviewable merge decisions. |

## 21. Multi-Agent Research Requirements

| ID | Requirement |
|---|---|
| PRD-AG-01 | LangGraph orchestrates Planner, Case Research, Precedent Analysis, Legal Reasoning, Citation Auditor. |
| PRD-AG-02 | Agents exchange typed (Pydantic) structured state; no free-form inter-agent chat. |
| PRD-AG-03 | Retrieval loops bounded (proposed max 3 iterations, max 8 sub-questions). |
| PRD-AG-04 | Tools are allow-listed per agent; agents cannot access other workspaces or the internet in MVP. |
| PRD-AG-05 | Citation Auditor runs before any report is marked final; failures flagged in output. |
| PRD-AG-06 | Optional human checkpoints: after plan, before finalisation. |
| PRD-AG-07 | Run status visible in real time (polling or SSE). |
| PRD-AG-08 | Each run records models, prompts version, retrieved evidence IDs, and timings. |

## 22. Citation Verification Requirements

| ID | Requirement |
|---|---|
| PRD-CV-01 | Deterministic (non-LLM) verification of citation → document resolution, case name match, version check, paragraph/page location, quotation comparison. |
| PRD-CV-02 | Statuses: VERIFIED, PARTIALLY_VERIFIED, UNVERIFIED, SOURCE_NOT_FOUND, QUOTATION_MISMATCH, CONFLICTING_SOURCE. |
| PRD-CV-03 | Original citation string preserved; verification timestamp and verifier version recorded. |
| PRD-CV-04 | UI explains: "VERIFIED means the text exists in the indexed source as cited. It does **not** mean the proposition is good law." |
| PRD-CV-05 | Quotation mismatches show a diff against source text. |

## 23. UX/UI Requirements

| ID | Requirement |
|---|---|
| PRD-UX-01 | Clear visual distinction: **Source text** (quote styling, source badge, link) vs **AI analysis** (labelled "AI-generated analysis — verify independently"). |
| PRD-UX-02 | Verification badges with colour + icon + text (not colour alone; accessibility). |
| PRD-UX-03 | Persistent disclaimer in research and report views. |
| PRD-UX-04 | Jurisdiction/source coverage indicator: which sources and date ranges are indexed. |
| PRD-UX-05 | Document viewer: PDF render with paragraph highlight, page nav, extracted-text toggle, OCR confidence indicator. |
| PRD-UX-06 | Search results: snippet with highlight, metadata, score explanation (dense/lexical rank) in an expandable panel. |
| PRD-UX-07 | Graph view: dashed edges for extracted citations, solid for verified treatment; legend always visible. |
| PRD-UX-08 | Agent run panel with step-by-step status, timings, and errors. |
| PRD-UX-09 | WCAG 2.1 AA target. |
| PRD-UX-10 | Statute provisions show status (in force / amended / repealed / substituted) with effective dates when known. |

## 24. Security and Privacy

- Tenant isolation per workspace enforced at API and query level (and PostgreSQL row-level security, V1 proposed).
- Encryption in transit (TLS 1.2+) and at rest (storage-level; object storage SSE).
- Passwords hashed with Argon2id.
- Uploaded documents never used to train models; LLM provider data-retention settings must be documented (**OQ-P05**: allowed LLM providers and data residency).
- Option to use a self-hosted/OpenAI-compatible local LLM for confidential workspaces (V1).
- Audit logs for access to documents, exports, metadata changes, verification overrides.
- Prompt injection: document text is treated as untrusted data; system instructions cannot be overridden by document content.
- Compliance consideration: India's Digital Personal Data Protection Act, 2023 and its Rules (**OQ-P06**: legal review of obligations).

## 25. Legal and Ethical Limitations

The product and all its outputs MUST state and respect:

1. LexIntel AI is a **legal research support platform, not a substitute for qualified legal advice**.
2. AI-generated legal interpretations require **independent professional review**.
3. All legal authorities must be **traceable to source documents**; untraceable authorities are flagged, never silently presented.
4. A case being cited **does not prove it remains good law**.
5. Legal treatment relationships (followed/overruled/etc.) require **authoritative or human verification**.
6. **Repealed, amended, and substituted legislation must be distinguished** from in-force provisions.
7. The system must expose **jurisdiction and source coverage limitations** (initially India; indexed corpus only).
8. Uploaded documents are handled under **confidentiality controls**.
9. External sources are used only in line with **licensing, access terms, robots directives, and applicable law**. No assumption of bulk download or redistribution rights for Indian Kanoon or any other source.
10. **Prompt injection** embedded in documents must not override system instructions.
11. Judgments may contain names of victims/minors subject to anonymity requirements; the system must not amplify such data and should support redaction flags (**OQ-P07**).

## 26. Performance Requirements

> Proposed targets; to be validated.

| Operation | Proposed target |
|---|---|
| Hybrid search (incl. rerank top-50) p95 | ≤ 2.5 s (MVP) |
| Case details page API p95 | ≤ 500 ms |
| Graph ego-network query (depth 2, ≤ 200 nodes) p95 | ≤ 1 s |
| Ingestion of 50-page text PDF | ≤ 2 min end-to-end on reference hardware |
| OCR throughput | ≥ 5 pages/min/worker on reference CPU (**assumption**) |
| Agent research run p95 | ≤ 5 min |
| Citation verification per citation | ≤ 300 ms (excluding ingestion) |
| Corpus size (MVP) | ≥ 100k documents, ≥ 10M chunks design ceiling for V1 |

## 27. Product Risks

| ID | Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|---|
| R-01 | LLM hallucinates authorities | High | Critical | Evidence-ID-constrained generation, deterministic verifier, finalisation gate |
| R-02 | Source terms prohibit intended use | Medium | High | Legal review per source; user-upload-first MVP; source registry with usage flags |
| R-03 | Poor OCR quality on old judgments | High | Medium | Confidence scores, warnings, manual correction |
| R-04 | Inaccurate treatment classification | High | High | Proposed-only by default; human verification; UI distinction |
| R-05 | Users treat output as legal advice | Medium | High | Disclaimers, audience targeting, no outcome prediction |
| R-06 | Confidential upload leakage | Low | Critical | Tenant isolation, encryption, LLM provider vetting, audit |
| R-07 | Outdated statutes cited | Medium | High | Provision status/effective dates; old↔new code mapping |
| R-08 | Latency of reranker/LLM | Medium | Medium | GPU option, caching, top-N limits |
| R-09 | Benchmark too small/biased | Medium | Medium | Domain-expert curation, stratified categories |
| R-10 | Citation format variety causes misses | High | Medium | Normalisation rules, alias table, fuzzy matching with thresholds |

## 28. Dependencies

| Dependency | Type | Notes |
|---|---|---|
| PostgreSQL 16 + pgvector | Infra | Source of truth |
| Neo4j 5.x | Infra | Derived graph; licence edition **OQ-P08** (Community vs Enterprise) |
| Redis 7 | Infra | Queue broker, cache |
| S3-compatible storage (MinIO for dev) | Infra | Originals, derived artefacts |
| LLM provider(s) (Gemini / OpenAI-compatible) | External | Cost, data policy |
| BGE embedding & reranker models | ML | Licences to confirm (BGE models are released under MIT per model cards — verify per model) |
| Tesseract OCR | Library | Apache-2.0 |
| PyMuPDF | Library | **AGPL-3.0 or commercial licence** — licensing decision required (**OQ-P09**) |
| Langfuse | Observability | Self-host or cloud |
| Legal domain advisors | People | Benchmark, treatment verification, review |
| Source access permissions | Legal | India Code, Indian Kanoon, court sites |

## 29. Release Strategy

| Phase | Audience | Entry criteria | Exit criteria |
|---|---|---|---|
| Alpha (internal) | Team + legal advisors | MVP features complete behind flags | Benchmark baseline measured; no P0 bugs |
| Closed Beta | 10–30 invited students/advocates | Alpha exit; security review | Usability feedback; PRD-M targets reviewed |
| V1 GA (limited) | Pilot organisations | Beta exit; legal/terms sign-off for sources | Acceptance criteria §31 met |

Feature flags for: agentic workflow, treatment edges, connectors, export.

## 30. Product Roadmap

```mermaid
flowchart LR
  A["Phase 0: Foundations<br/>repo, CI, infra, auth"] --> B["Phase 1: Ingestion<br/>PDF, OCR, metadata, versions"]
  B --> C["Phase 2: Retrieval<br/>chunking, embeddings, hybrid, rerank"]
  C --> D["Phase 3: Verification + Grounded QA"]
  D --> E["Phase 4: Agents MVP + Graph basic"]
  E --> F["MVP / Closed Beta"]
  F --> G["V1: RBAC, treatment review,<br/>comparison, connectors, export"]
  G --> H["Future: multilingual, tribunals,<br/>alerts, fine-tuned models"]
```

No dates are committed (**OQ-P10**: team size and timeline).

## 31. Acceptance Criteria (Product-level)

| ID | Criterion |
|---|---|
| AC-P01 | A user can upload a text PDF and a scanned PDF; both become searchable with page and paragraph references. |
| AC-P02 | Hybrid search returns results with full provenance fields (§19 PRD-RAG-02) and honours all filters. |
| AC-P03 | Every authority in a finalised report has a verification status; zero authorities lacking a resolved source are presented without a flag. |
| AC-P04 | AI-generated text and source quotations are visually and structurally distinct in UI and report data. |
| AC-P05 | Graph UI distinguishes extracted `CITES` from verified treatment edges; unverified treatment proposals hidden by default. |
| AC-P06 | Insufficient-evidence questions produce an explicit "insufficient evidence" response listing search scope. |
| AC-P07 | Documents in workspace A are never returned to users of workspace B (automated tests). |
| AC-P08 | Benchmark harness runs and reports metrics in §11; results recorded as measured values. |
| AC-P09 | Disclaimers present on research, report, and verification views. |
| AC-P10 | Repealed/substituted provisions display status when that status is recorded. |

## 32. Future Enhancements

- Multilingual retrieval (Hindi and regional languages), cross-lingual embeddings.
- Additional Indian courts/tribunals; other common-law jurisdictions.
- Citation alerts and subscriptions.
- Fine-tuned Indian-legal embedding and reranking models trained on licensed data.
- Collaborative annotations and review workflows.
- Argument mapping visualisation.
- Integration with document management systems.

---

## Assumptions

| ID | Assumption |
|---|---|
| A-P01 | Initial deployment is pilot-scale, single-region (India). |
| A-P02 | MVP corpus is user uploads plus permitted public legislation; third-party case-law ingestion awaits terms review. |
| A-P03 | English-language documents only in MVP. |
| A-P04 | Tesseract OCR is the default engine. |
| A-P05 | PostgreSQL FTS approximates BM25 in MVP. |
| A-P06 | BGE-M3 or bge-large-en-v1.5 embeddings (1024-dim) — final choice open. |

## Open Questions

| ID | Question |
|---|---|
| OQ-P01 | Market sizing and competitive analysis required? |
| OQ-P02 | Upload size/page limits. |
| OQ-P03 | OCR engine choice (Tesseract vs cloud OCR) given confidentiality. |
| OQ-P04 | True BM25 engine vs PostgreSQL FTS. |
| OQ-P05 | Approved LLM providers, data residency, zero-retention agreements. |
| OQ-P06 | DPDP Act obligations and applicability. |
| OQ-P07 | Handling of anonymity-protected names in judgments. |
| OQ-P08 | Neo4j edition and licensing. |
| OQ-P09 | PyMuPDF AGPL vs commercial licence. |
| OQ-P10 | Team size, timeline, budget. |
| OQ-P11 | Who is authorised to mark treatment edges HUMAN_VERIFIED (qualification policy)? |
| OQ-P12 | Indian Kanoon API usage terms and pricing for intended use. |

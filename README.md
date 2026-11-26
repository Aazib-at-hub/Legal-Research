# LexIntel AI

**Evidence-grounded legal research and document intelligence for Indian law.**

> [!NOTE]
> **Project status: MVP foundation implemented.** Core backend modules, FastAPI v1 APIs, LangGraph multi-agent workflow, deterministic citation verifier, React/TypeScript frontend, Docker Compose stack, and unit/API tests are implemented. V1 features (source connectors, OIDC SSO, PDF/DOCX export, human-reviewed benchmark) remain planned per [PRD.md](docs/PRD.md).

> [!IMPORTANT]
> LexIntel AI is a **legal research support tool, not a substitute for qualified legal advice**. AI-generated analysis requires independent professional review. A citation being present or verified does **not** mean the authority remains good law.

---

## Overview

LexIntel AI is a planned platform that helps law students, legal researchers, and advocates search, read, compare, and analyse Indian judgments and legislation. It combines legal-aware document parsing, hybrid retrieval (dense + lexical), a Neo4j legal knowledge graph, LangGraph multi-agent research workflows, and **deterministic citation verification**, so that every authority, paragraph reference, and quotation can be traced to a specific source document and version.

Detailed specifications:
- [Product Requirements Document](docs/PRD.md)
- [Software Requirements Specification](docs/SRS.md)

## Problem Statement

- Legal corpora are large, heterogeneous, and often scanned.
- Keyword search misses semantically relevant precedents.
- General-purpose LLMs fabricate case names, citations, paragraphs, and quotations.
- A citation alone does not reveal whether a precedent was followed, distinguished, or overruled.
- Legislation changes (e.g., IPC/CrPC/Evidence Act replaced by BNS/BNSS/BSA from 1 July 2024), creating risk of citing outdated provisions.

## Product Vision

Make Indian legal research faster and more trustworthy by ensuring every claim can be checked against its primary source in one click, while AI-generated analysis stays clearly separated from source text.

## Key Features (Planned)

| Feature | Release |
|---|---|
| PDF ingestion (text + OCR for scanned), metadata, paragraph & provision detection, versioning | MVP |
| Legal-aware chunking, BGE embeddings in pgvector, PostgreSQL full-text search | MVP |
| Hybrid retrieval with Reciprocal Rank Fusion and cross-encoder reranking | MVP |
| Grounded Q&A with explicit "insufficient evidence" handling | MVP |
| Deterministic citation & quotation verification (6 statuses) | MVP |
| Knowledge graph of extracted citations, courts, judges, statutes, provisions | MVP |
| LangGraph research workflow (Planner, Case Research, Precedent Analysis, Legal Reasoning, Citation Auditor) | MVP (subset) |
| Research projects, history, reports (view) | MVP |
| Verified treatment edges (follows/distinguishes/overrules/applies) with human review | V1 |
| Case comparison, statute version timeline, PDF/DOCX export, SSO, source connectors | V1 |
| Multilingual support, tribunals, alerts | Future |

## Architecture

```mermaid
flowchart LR
  FE["React + TypeScript SPA"] --> NG["Nginx"] --> API["FastAPI modular monolith"]
  API --> PG[("PostgreSQL + pgvector<br/>source of truth")]
  API --> RD[("Redis")]
  API --> S3[("S3-compatible storage")]
  API --> NJ[("Neo4j<br/>derived graph")]
  RD --> W["Workers: ingest / OCR / embed / graph sync / agents"]
  W --> PG & S3 & NJ
  W --> LLM["LLM provider<br/>(Gemini / OpenAI-compatible / self-hosted)"]
  API -.-> OBS["OpenTelemetry + Langfuse"]
```

PostgreSQL is authoritative. Neo4j is rebuilt from PostgreSQL via a transactional outbox and never holds the only copy of any citation or treatment.

## RAG Pipeline

```mermaid
flowchart LR
  Q["Query"] --> U["Query understanding<br/>(citations, sections, courts, dates)"]
  U --> F["Filters + tenant scope"]
  F --> D["Dense (pgvector)"] & L["Lexical (FTS)"]
  D & L --> R["RRF"] --> RR["Cross-encoder rerank"] --> C["Context selection"]
  C --> G["Grounded generation<br/>(evidence IDs only)"] --> V["Post-validation +<br/>citation verification"] --> O["Answer: AI analysis + verbatim quotes + provenance"]
```

Every chunk carries document ID, title, case name, court, jurisdiction, judgment date, page, paragraph (official vs system-assigned), source URL, document version, and character offsets.

## Multi-Agent Architecture

| Agent | Role |
|---|---|
| Legal Research Planner | Decomposes the question into ≤ 8 sub-questions; notes ambiguity and temporal context |
| Case Research Agent | Bounded hybrid retrieval per sub-question (parallel) |
| Precedent Analysis Agent | Reports extracted citation links and verified treatments; proposes treatments only with evidence (V1) |
| Legal Reasoning Agent | Synthesises claims typed as fact/argument/reasoning/holding/analysis; lists conflicts and gaps |
| Citation Auditor | Runs the deterministic verifier on every authority and quotation before finalisation |

Agents share a typed Pydantic state, use allow-listed tools, have bounded loops and budgets, and support human checkpoints (after planning, before finalisation).

## Knowledge Graph

Nodes: `Case`, `Court`, `Judge`, `Statute`, `Provision`, `LegalPrinciple`, `LegalTopic`, `Citation`.
Relationships: `CITES`, `FOLLOWS`, `DISTINGUISHES`, `OVERRULES`, `APPLIES`, `INTERPRETS`, `DECIDED_BY`, `AUTHORED_BY`, `HAS_PROVISION`, `RELATES_TO`.

- `CITES` = textual mention only (status `EXTRACTED`).
- Treatment edges require evidence and status `PROPOSED` → `HUMAN_VERIFIED` / `REJECTED` (or `AUTHORITATIVE_SOURCE`). Unverified proposals are hidden by default.

## Citation Verification

Deterministic (no LLM) checks: resolve citation → match case name → check document version → locate paragraph/page → compare quotation (exact → normalised → fuzzy with diff).

Statuses: `VERIFIED`, `PARTIALLY_VERIFIED`, `UNVERIFIED`, `SOURCE_NOT_FOUND`, `QUOTATION_MISMATCH`, `CONFLICTING_SOURCE`.

`VERIFIED` means the text exists in the indexed source as cited. It does not mean the proposition is correct or currently authoritative.

## Technology Stack

| Layer | Technology |
|---|---|
| Backend | Python 3.12+, FastAPI, Pydantic v2, SQLAlchemy 2, Alembic |
| Workers | Celery on Redis (assumption; open decision) |
| AI / RAG | LangGraph, Gemini / OpenAI-compatible LLM abstraction, Sentence Transformers, BGE embeddings, BGE reranker |
| Data | PostgreSQL 16 + pgvector, Neo4j 5, Redis 7, S3-compatible storage (MinIO for dev) |
| Documents | PyMuPDF, Tesseract OCR |
| Frontend | React, TypeScript, Vite, Tailwind CSS, Recharts, React Flow |
| Infra | Docker, Docker Compose, Nginx, GitHub Actions |
| Quality & Ops | Pytest, Playwright, Langfuse, OpenTelemetry |

## Repository Structure

```text
.
├── .env.example
├── .github/workflows/ci.yml
├── docker-compose.yml
├── README.md
├── docs/
│   ├── PRD.md
│   └── SRS.md
├── infra/
│   ├── docker/       # backend.Dockerfile, frontend.Dockerfile
│   ├── nginx/        # nginx.conf
│   └── postgres/     # init.sql (pgvector, pg_trgm, unaccent, citext)
├── backend/
│   ├── alembic.ini
│   ├── alembic/
│   ├── pyproject.toml
│   ├── app/
│   │   ├── main.py
│   │   ├── api/      # deps.py + v1 routers (auth, workspaces, documents, search, cases, graph, research, citations, reports, admin)
│   │   ├── core/     # config, db, security, storage, llm, ml, telemetry, exceptions
│   │   ├── models/   # SQLAlchemy 2.0 models (identity, documents, legal, research)
│   │   ├── modules/  # identity, audit, ingestion, retrieval, graph, verification, agents, reporting
│   │   └── workers/  # celery_app.py
│   └── tests/
│       ├── conftest.py
│       └── unit/
└── frontend/
    ├── package.json
    ├── tsconfig.json
    ├── vite.config.ts
    └── src/
        ├── App.tsx
        ├── api/client.ts
        └── components/VerificationBadge.tsx
```

## Screenshots

> TODO: No UI exists yet. Screenshots will be added once implemented.

| View | Screenshot |
|---|---|
| Dashboard | _placeholder_ |
| Search results | _placeholder_ |
| Document viewer | _placeholder_ |
| Research run | _placeholder_ |
| Citation verification | _placeholder_ |
| Knowledge graph | _placeholder_ |

## Prerequisites (Planned)

- Docker 24+ and Docker Compose v2
- Python 3.12+ (local backend development)
- Node.js 20 LTS (frontend)
- Tesseract OCR 5 (if running workers outside Docker)
- Optional: CUDA GPU for embeddings/reranking
- An LLM API key or self-hosted OpenAI-compatible endpoint

## Environment Variables (Planned)

> TODO: `.env.example` does not exist yet. Proposed variables:

| Variable | Purpose |
|---|---|
| `DATABASE_URL` | PostgreSQL connection (asyncpg) |
| `REDIS_URL` | Redis broker/cache |
| `NEO4J_URI`, `NEO4J_USER`, `NEO4J_PASSWORD` | Neo4j connection |
| `S3_ENDPOINT_URL`, `S3_BUCKET`, `S3_ACCESS_KEY`, `S3_SECRET_KEY` | Object storage |
| `JWT_PRIVATE_KEY_PATH`, `JWT_PUBLIC_KEY_PATH` | Token signing keys |
| `LLM_PROVIDER` | `gemini` or `openai_compatible` |
| `LLM_MODEL`, `LLM_API_KEY`, `LLM_BASE_URL` | LLM configuration |
| `EMBEDDING_MODEL`, `EMBEDDING_MODEL_REVISION`, `EMBEDDING_DIM` | e.g. `BAAI/bge-m3`, pinned revision, `1024` |
| `RERANKER_MODEL` | e.g. `BAAI/bge-reranker-v2-m3` |
| `OCR_ENGINE`, `OCR_LANGUAGES` | `tesseract`, `eng` |
| `MAX_UPLOAD_MB`, `MAX_PAGES` | Upload limits |
| `LANGFUSE_HOST`, `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY` | Tracing |
| `OTEL_EXPORTER_OTLP_ENDPOINT` | OpenTelemetry |

## Installation

> TODO: Not yet available. Steps will be added when the backend and frontend are scaffolded.

## Docker Setup

```bash
cp .env.example .env
docker compose up --build
```

Services: `postgres` (pgvector), `neo4j`, `redis`, `minio`, `api` (port 8000), `worker`, `frontend` (port 5173), `nginx` (port 80).

## Local Development Setup

### Backend
```bash
cd backend
python -m venv .venv
# Activate venv, then:
pip install -e ".[dev]"
uvicorn app.main:app --reload --port 8000
```

### Frontend
```bash
cd frontend
npm install
npm run dev
```

## Testing

```bash
cd backend
ruff check app tests
mypy app
pytest -v
```

Frontend typecheck and build:
```bash
cd frontend
npm run build
```

## Database Migrations

> TODO: Alembic will manage all schema changes (see [SRS §15](docs/SRS.md)).

## Neo4j Setup

> TODO: Constraints on `pg_id` per label and a graph rebuild command are specified in [SRS §15.5–15.6](docs/SRS.md).

## Document Ingestion

> TODO: Planned via `POST /api/v1/documents` (multipart PDF) with job status at `GET /api/v1/ingestion-jobs/{id}`.

## Embedding Generation

> TODO: Performed by embedding workers after chunking; model name, revision, and dimension stored per chunk.

## Search and Retrieval

> TODO: Planned via `POST /api/v1/search` and `POST /api/v1/search/answer`.

## Agent Execution

> TODO: Planned via `POST /api/v1/research-projects/{id}/runs`; status at `GET /api/v1/research-runs/{id}` and SSE events.

## Citation Verification

> TODO: Planned via `POST /api/v1/citations/verify`.

## API Documentation

Contracts are specified in [SRS §14](docs/SRS.md). Once implemented, FastAPI will serve OpenAPI at `/api/v1/openapi.json`.

## Testing

> TODO: Planned: pytest (unit/integration with testcontainers), schemathesis contract tests, Playwright E2E. See [SRS §27](docs/SRS.md).

## Evaluation

A human-reviewed Indian legal research benchmark is planned (case discovery, statutory retrieval, precedent comparison, citation verification, conflicting judgments, outdated legislation, insufficient evidence, ambiguous questions). Metrics: Recall@K, Precision@K, MRR@K, nDCG@K, latency, faithfulness, answer relevance, citation resolution rate, exact quotation match rate, evidence coverage, unsupported claim rate, agent completion rate.

**No evaluation results have been measured.** Proposed targets are listed in [PRD §11](docs/PRD.md).

## Legal Data Source Acknowledgments

Planned sources (subject to their terms):
- [India Code](https://www.indiacode.nic.in/) — legislation (Government of India).
- [Indian Kanoon](https://indiankanoon.org/) — case-law discovery, only via permitted access under its terms.
- Supreme Court and High Court official websites — where permitted.
- User-uploaded documents.

## Licensing and Data-Use Considerations

- No unrestricted crawling, bulk downloading, or commercial redistribution rights are assumed for any source.
- Each source is registered with licence summary, terms URL, review date, and usage flags before automated acquisition.
- Source attribution is shown on every result and report.
- PyMuPDF is AGPL-3.0 or commercially licensed — licensing decision required before distribution.
- Model licences (BGE embeddings/reranker) must be confirmed per model card.

## Security and Privacy

- Workspace-level tenant isolation; RBAC; audit logs.
- Argon2id password hashing; short-lived JWTs; rotating refresh tokens.
- Encryption in transit and at rest; short-lived pre-signed URLs.
- Uploaded documents are never used for model training; optional self-hosted LLM profile for confidential workspaces (V1).
- Document text is treated as untrusted data; prompt injection inside documents must not override system instructions.

## Known Limitations

- Not implemented yet.
- Initial scope: Indian law, English-language documents, indexed corpus only.
- OCR quality on old scanned judgments may limit verification (capped at `PARTIALLY_VERIFIED`).
- Treatment classification (followed/overruled) requires human verification; the system does not determine whether law is current.
- PostgreSQL FTS approximates BM25 in MVP.

## Roadmap

1. Foundations: repo scaffolding, CI, Docker Compose, auth.
2. Ingestion: PDF, OCR, metadata, versioning.
3. Retrieval: chunking, embeddings, hybrid search, reranking.
4. Verification and grounded Q&A.
5. Agents MVP and basic graph → closed beta.
6. V1: RBAC, treatment review, comparison, connectors, export.

## Contributing

> TODO: `CONTRIBUTING.md` to be added. Expected: feature branches, Conventional Commits, PRs with tests, requirement IDs (FR/NFR/SEC/LEG) referenced in PR descriptions.

## License

> TODO: License not yet chosen. Note PyMuPDF AGPL implications.

## Contact

> TODO: Maintainer contact to be added.

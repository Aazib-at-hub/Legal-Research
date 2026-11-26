import hashlib
from datetime import UTC, datetime
from typing import Any, Literal
from uuid import UUID

from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.llm import get_llm_client
from app.models.research import AgentRun, EvidenceItem, ResearchRun
from app.modules.graph.service import query_graph
from app.modules.retrieval.service import hybrid_search
from app.modules.verification.service import verify_single_citation


class SubQuestion(BaseModel):
    id: str
    text: str
    objective: str
    status: Literal["PENDING", "RETRIEVED", "INSUFFICIENT", "DONE"] = "PENDING"
    iterations: int = 0


class AgentEvidenceRef(BaseModel):
    evidence_key: str
    chunk_id: str
    document_version_id: str
    case_name: str | None = None
    citation: str | None = None
    page_start: int
    paragraph_labels: list[str] = []
    quote: str
    subquestion_ids: list[str] = []


class AgentClaim(BaseModel):
    id: str
    text: str
    kind: Literal["FACT", "ARGUMENT", "REASONING", "HOLDING", "ANALYSIS"] = "ANALYSIS"
    evidence_keys: list[str] = []
    support: Literal["SUPPORTED", "PARTIAL", "UNSUPPORTED"] = "SUPPORTED"


class AgentAuthority(BaseModel):
    citation_text: str
    case_name: str | None = None
    evidence_keys: list[str] = []
    quotation: str | None = None
    pinpoint_paragraph: str | None = None
    pinpoint_page: int | None = None
    verification_id: str | None = None
    verification_status: str | None = None


class ResearchWorkflowState(BaseModel):
    run_id: str
    workspace_id: str
    question: str
    scope: dict[str, Any] = Field(default_factory=dict)
    plan: list[SubQuestion] = Field(default_factory=list)
    evidence: dict[str, AgentEvidenceRef] = Field(default_factory=dict)
    citation_edges: list[dict[str, Any]] = Field(default_factory=list)
    claims: list[AgentClaim] = Field(default_factory=list)
    authorities: list[AgentAuthority] = Field(default_factory=list)
    conflicts: list[str] = Field(default_factory=list)
    gaps: list[str] = Field(default_factory=list)
    verification_summary: dict[str, int] = Field(default_factory=dict)
    status: str = "PLANNING"
    max_subquestions: int = 8
    max_iterations: int = 3


class PlannerOutput(BaseModel):
    subquestions: list[SubQuestion]
    gaps: list[str] = []


class ReasoningOutput(BaseModel):
    claims: list[AgentClaim]
    conflicts: list[str] = []
    gaps: list[str] = []


async def execute_research_workflow(db: AsyncSession, run_id: UUID) -> ResearchRun:
    run = await db.get(ResearchRun, run_id)
    if not run:
        raise ValueError(f"ResearchRun {run_id} not found")

    settings = get_settings()
    run.status = "PLANNING"
    run.started_at = datetime.now(UTC)
    await db.flush()

    from app.models.research import ResearchQuery

    rq = await db.get(ResearchQuery, run.research_query_id)
    question = rq.query_text if rq else ""

    async def planner_node(state: ResearchWorkflowState) -> dict:
        ar = AgentRun(
            research_run_id=run.id,
            agent_name="planner",
            status="RUNNING",
            started_at=datetime.now(UTC),
            input_data={"question": state.question},
        )
        db.add(ar)
        await db.flush()

        llm = get_llm_client()
        try:
            out = await llm.generate_structured(
                [
                    {
                        "role": "system",
                        "content": (
                            f"Decompose the Indian legal research question into 1 to {state.max_subquestions} "
                            "focused subquestions with ids sq1, sq2, ... Do not answer the question."
                        ),
                    },
                    {"role": "user", "content": state.question},
                ],
                PlannerOutput,
            )
            sqs = out.subquestions[: state.max_subquestions]
        except Exception:
            sqs = [SubQuestion(id="sq1", text=state.question, objective="Direct legal retrieval")]

        ar.status = "COMPLETED"
        ar.finished_at = datetime.now(UTC)
        ar.output_data = {"subquestions": [s.model_dump() for s in sqs]}
        return {"plan": sqs, "status": "RESEARCHING"}

    async def case_research_node(state: ResearchWorkflowState) -> dict:
        ar = AgentRun(
            research_run_id=run.id,
            agent_name="case_research",
            status="RUNNING",
            started_at=datetime.now(UTC),
            input_data={"subquestions": [s.id for s in state.plan]},
        )
        db.add(ar)
        await db.flush()

        evidence = dict(state.evidence)
        ev_counter = len(evidence)
        updated_plan: list[SubQuestion] = []

        for sq in state.plan:
            res = await hybrid_search(
                db,
                workspace_id=UUID(state.workspace_id),
                query=sq.text,
                filters=state.scope.get("filters"),
                top_k=5,
            )
            items = res["results"]
            if not items:
                sq.status = "INSUFFICIENT"
            else:
                sq.status = "RETRIEVED"
                for item in items:
                    ev_counter += 1
                    key = f"ev_{ev_counter}"
                    prov = item["provenance"]
                    ref = AgentEvidenceRef(
                        evidence_key=key,
                        chunk_id=item["chunk_id"],
                        document_version_id=prov["document_version_id"],
                        case_name=prov.get("case_name"),
                        citation=prov.get("case_name") or prov.get("document_title"),
                        page_start=prov["page_start"],
                        paragraph_labels=prov.get("paragraph_labels", []),
                        quote=item["text"][:500],
                        subquestion_ids=[sq.id],
                    )
                    evidence[key] = ref
                    db.add(
                        EvidenceItem(
                            research_run_id=run.id,
                            evidence_key=key,
                            chunk_id=UUID(item["chunk_id"]),
                            document_version_id=UUID(prov["document_version_id"]),
                            quote_text=ref.quote,
                            quote_hash=hashlib.sha256(ref.quote.encode()).hexdigest(),
                            subquestion_ids=[sq.id],
                            retrieval_scores=item["scores"],
                            selected_by="case_research",
                        )
                    )
            sq.iterations += 1
            updated_plan.append(sq)

        ar.status = "COMPLETED"
        ar.finished_at = datetime.now(UTC)
        ar.output_data = {"evidence_count": len(evidence)}
        return {"plan": updated_plan, "evidence": evidence, "status": "ANALYZING"}

    async def precedent_analysis_node(state: ResearchWorkflowState) -> dict:
        ar = AgentRun(
            research_run_id=run.id,
            agent_name="precedent_analysis",
            status="RUNNING",
            started_at=datetime.now(UTC),
        )
        db.add(ar)
        await db.flush()

        edges: list[dict[str, Any]] = []
        # Query graph for distinct cases if available
        seen_docs = {ev.document_version_id for ev in state.evidence.values()}
        if seen_docs:
            _ = await query_graph(db, workspace_id=UUID(state.workspace_id), query_name="case_ego_network", params={})

        ar.status = "COMPLETED"
        ar.finished_at = datetime.now(UTC)
        ar.output_data = {"edges": len(edges)}
        return {"citation_edges": edges, "status": "REASONING"}

    async def legal_reasoning_node(state: ResearchWorkflowState) -> dict:
        ar = AgentRun(
            research_run_id=run.id,
            agent_name="legal_reasoning",
            status="RUNNING",
            started_at=datetime.now(UTC),
        )
        db.add(ar)
        await db.flush()

        if not state.evidence:
            ar.status = "COMPLETED"
            ar.finished_at = datetime.now(UTC)
            return {
                "claims": [],
                "gaps": ["No indexed evidence matched the research sub-questions."],
                "status": "AUDITING",
            }

        llm = get_llm_client()
        ev_text = "\n".join(
            f'<evidence id="{k}" case="{v.case_name or ""}" page="{v.page_start}">\n{v.quote}\n</evidence>'
            for k, v in state.evidence.items()
        )
        try:
            out = await llm.generate_structured(
                [
                    {
                        "role": "system",
                        "content": (
                            "Synthesise legal findings using ONLY the provided evidence IDs. "
                            "Distinguish FACT, ARGUMENT, REASONING, HOLDING, ANALYSIS. "
                            "Never invent citations or quotations."
                        ),
                    },
                    {"role": "user", "content": f"Question: {state.question}\n\n{ev_text}"},
                ],
                ReasoningOutput,
            )
            claims = out.claims
            conflicts = out.conflicts
            gaps = out.gaps
        except Exception:
            first_key = next(iter(state.evidence.keys()))
            claims = [
                AgentClaim(
                    id="cl_1",
                    text=f"Retrieved evidence [{first_key}] relates to: {state.question}",
                    kind="ANALYSIS",
                    evidence_keys=[first_key],
                    support="SUPPORTED",
                )
            ]
            conflicts = []
            gaps = []

        # Validate evidence keys
        valid_claims = []
        for c in claims:
            valid_keys = [ek for ek in c.evidence_keys if ek in state.evidence]
            c.evidence_keys = valid_keys
            c.support = "SUPPORTED" if valid_keys else "UNSUPPORTED"
            if valid_keys:
                valid_claims.append(c)

        authorities = [
            AgentAuthority(
                citation_text=ev.citation or ev.case_name or "Indexed Document",
                case_name=ev.case_name,
                evidence_keys=[k],
                quotation=ev.quote[:250],
                pinpoint_paragraph=ev.paragraph_labels[0] if ev.paragraph_labels else None,
                pinpoint_page=ev.page_start,
            )
            for k, ev in state.evidence.items()
        ]

        ar.status = "COMPLETED"
        ar.finished_at = datetime.now(UTC)
        ar.output_data = {"claims": len(valid_claims), "authorities": len(authorities)}
        return {
            "claims": valid_claims,
            "authorities": authorities,
            "conflicts": conflicts,
            "gaps": gaps,
            "status": "AUDITING",
        }

    async def citation_auditor_node(state: ResearchWorkflowState) -> dict:
        ar = AgentRun(
            research_run_id=run.id,
            agent_name="citation_auditor",
            status="RUNNING",
            started_at=datetime.now(UTC),
        )
        db.add(ar)
        await db.flush()

        summary: dict[str, int] = {}
        audited_authorities: list[AgentAuthority] = []
        for auth in state.authorities:
            ver = await verify_single_citation(
                db,
                workspace_id=UUID(state.workspace_id),
                citation_text=auth.citation_text,
                case_name=auth.case_name,
                pinpoint_paragraph=auth.pinpoint_paragraph,
                pinpoint_page=auth.pinpoint_page,
                quotation=auth.quotation,
                research_run_id=run.id,
            )
            auth.verification_id = str(ver.id)
            auth.verification_status = ver.status
            summary[ver.status] = summary.get(ver.status, 0) + 1
            audited_authorities.append(auth)

        non_verified = sum(cnt for st, cnt in summary.items() if st != "VERIFIED")
        final_status = "NEEDS_REVIEW" if (non_verified > 0 or not audited_authorities) else "COMPLETED"

        ar.status = "COMPLETED"
        ar.finished_at = datetime.now(UTC)
        ar.output_data = {"verification_summary": summary}
        return {
            "authorities": audited_authorities,
            "verification_summary": summary,
            "status": final_status,
        }

    graph_builder = StateGraph(ResearchWorkflowState)
    graph_builder.add_node("planner", planner_node)
    graph_builder.add_node("case_research", case_research_node)
    graph_builder.add_node("precedent_analysis", precedent_analysis_node)
    graph_builder.add_node("legal_reasoning", legal_reasoning_node)
    graph_builder.add_node("citation_auditor", citation_auditor_node)

    graph_builder.add_edge(START, "planner")
    graph_builder.add_edge("planner", "case_research")
    graph_builder.add_edge("case_research", "precedent_analysis")
    graph_builder.add_edge("precedent_analysis", "legal_reasoning")
    graph_builder.add_edge("legal_reasoning", "citation_auditor")
    graph_builder.add_edge("citation_auditor", END)

    compiled = graph_builder.compile()
    initial = ResearchWorkflowState(
        run_id=str(run.id),
        workspace_id=str(run.workspace_id),
        question=question,
        scope=rq.filters if rq else {},
        max_subquestions=settings.agent_max_subquestions,
        max_iterations=settings.agent_max_iterations,
    )
    final_state = await compiled.ainvoke(initial)

    run.plan = {"subquestions": [s.model_dump() for s in final_state["plan"]]}
    run.state_snapshot = {
        "claims": [c.model_dump() for c in final_state["claims"]],
        "authorities": [a.model_dump() for a in final_state["authorities"]],
        "conflicts": final_state["conflicts"],
        "gaps": final_state["gaps"],
        "verification_summary": final_state["verification_summary"],
    }
    run.status = final_state["status"]
    run.finished_at = datetime.now(UTC)
    await db.commit()
    return run

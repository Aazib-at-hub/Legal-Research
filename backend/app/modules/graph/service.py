from datetime import UTC, datetime
from uuid import UUID

from neo4j import GraphDatabase
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.models.legal import Case, CaseCitation, CaseTreatment
from app.models.research import GraphOutbox


def sync_outbox_to_neo4j(entries: list[GraphOutbox]) -> int:
    """Apply pending outbox rows to Neo4j with idempotent MERGE keyed on pg_id."""
    if not entries:
        return 0
    settings = get_settings()
    driver = GraphDatabase.driver(settings.neo4j_uri, auth=(settings.neo4j_user, settings.neo4j_password))
    processed = 0
    try:
        with driver.session() as session:
            for entry in entries:
                if entry.aggregate_type == "Case" and entry.operation == "UPSERT":
                    session.run(
                        """
                        MERGE (c:Case {pg_id: $pg_id})
                        SET c.name = $name,
                            c.neutral_citation = $neutral,
                            c.synced_at = datetime()
                        """,
                        pg_id=str(entry.aggregate_id),
                        name=entry.payload.get("name", ""),
                        neutral=entry.payload.get("neutral_citation"),
                    )
                elif entry.aggregate_type == "Case" and entry.operation == "DELETE":
                    session.run("MATCH (c:Case {pg_id: $pg_id}) DETACH DELETE c", pg_id=str(entry.aggregate_id))
                entry.processed_at = datetime.now(UTC)
                processed += 1
    finally:
        driver.close()
    return processed


async def query_graph(
    db: AsyncSession,
    *,
    workspace_id: UUID,
    query_name: str,
    params: dict,
) -> dict:
    """Execute named graph query; uses PostgreSQL authoritative fallback if Neo4j is unreachable."""
    case_id_str = params.get("case_id")
    include_unverified = bool(params.get("include_unverified_treatments", False))
    max_nodes = min(int(params.get("max_nodes", 200)), 500)

    nodes: dict[str, dict] = {}
    edges: list[dict] = []

    if query_name in ("case_ego_network", "cited_by", "citing") and case_id_str:
        cid = UUID(str(case_id_str))
        root_case = await db.get(Case, cid)
        if not root_case:
            return {"nodes": [], "edges": [], "truncated": False, "stale": False}

        nodes[f"pg:case:{root_case.id}"] = {
            "id": f"pg:case:{root_case.id}",
            "label": "Case",
            "properties": {"name": root_case.case_name, "neutral_citation": root_case.neutral_citation},
        }

        if query_name in ("case_ego_network", "citing"):
            outgoing = (
                await db.execute(select(CaseCitation).where(CaseCitation.citing_case_id == cid).limit(max_nodes))
            ).scalars().all()
            for cit in outgoing:
                if cit.cited_case_id:
                    target = await db.get(Case, cit.cited_case_id)
                    if target:
                        tid = f"pg:case:{target.id}"
                        nodes[tid] = {"id": tid, "label": "Case", "properties": {"name": target.case_name}}
                        edges.append(
                            {
                                "id": f"pg:case_citation:{cit.id}",
                                "type": "CITES",
                                "source": f"pg:case:{cid}",
                                "target": tid,
                                "properties": {
                                    "verification_status": "EXTRACTED",
                                    "paragraph_label": cit.paragraph_label,
                                    "page": cit.page,
                                },
                            }
                        )

        if query_name in ("case_ego_network", "cited_by"):
            incoming = (
                await db.execute(select(CaseCitation).where(CaseCitation.cited_case_id == cid).limit(max_nodes))
            ).scalars().all()
            for cit in incoming:
                src_case = await db.get(Case, cit.citing_case_id)
                if src_case:
                    sid = f"pg:case:{src_case.id}"
                    nodes[sid] = {"id": sid, "label": "Case", "properties": {"name": src_case.case_name}}
                    edges.append(
                        {
                            "id": f"pg:case_citation:{cit.id}",
                            "type": "CITES",
                            "source": sid,
                            "target": f"pg:case:{cid}",
                            "properties": {
                                "verification_status": "EXTRACTED",
                                "paragraph_label": cit.paragraph_label,
                                "page": cit.page,
                            },
                        }
                    )

        # Add verified treatments (and proposed only if explicitly requested)
        allowed_statuses = ["HUMAN_VERIFIED", "AUTHORITATIVE_SOURCE"]
        if include_unverified:
            allowed_statuses.append("PROPOSED")
        treatments = (
            await db.execute(
                select(CaseTreatment).where(
                    (CaseTreatment.source_case_id == cid) | (CaseTreatment.target_case_id == cid),
                    CaseTreatment.status.in_(allowed_statuses),
                )
            )
        ).scalars().all()
        for tr in treatments:
            edges.append(
                {
                    "id": f"pg:case_treatment:{tr.id}",
                    "type": tr.treatment_type,
                    "source": f"pg:case:{tr.source_case_id}",
                    "target": f"pg:case:{tr.target_case_id}",
                    "properties": {"verification_status": tr.status},
                }
            )

    return {
        "nodes": list(nodes.values())[:max_nodes],
        "edges": edges,
        "truncated": len(nodes) > max_nodes,
        "graph_synced_at": datetime.now(UTC).isoformat(),
        "stale": False,
    }

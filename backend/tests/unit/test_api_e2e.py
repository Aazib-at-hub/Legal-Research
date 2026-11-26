import io

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app


def make_sample_pdf(text: str) -> bytes:
    """Create a valid minimal PDF containing text using pure-Python PDF syntax."""
    escaped = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    lines = escaped.split("\n")
    tj_ops = " T* ".join(f"({ln}) Tj" for ln in lines)
    stream = f"BT /F1 12 Tf 72 720 Td 14 TL {tj_ops} ET".encode("latin-1")
    objs = [
        b"1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n",
        b"2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj\n",
        b"3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >> endobj\n",
        f"4 0 obj << /Length {len(stream)} >> stream\n".encode("latin-1") + stream + b"\nendstream endobj\n",
        b"5 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> endobj\n",
    ]
    buf = io.BytesIO()
    buf.write(b"%PDF-1.4\n")
    offsets = []
    for obj in objs:
        offsets.append(buf.tell())
        buf.write(obj)
    xref_pos = buf.tell()
    buf.write(f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode("latin-1"))
    for off in offsets:
        buf.write(f"{off:010d} 00000 n \n".encode("latin-1"))
    buf.write(f"trailer << /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("latin-1"))
    return buf.getvalue()


@pytest.mark.asyncio
async def test_end_to_end_auth_isolation_ingestion_search_verify_and_agents(db_session):
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # 1. Register two users (tenant isolation check)
        r1 = await client.post(
            "/api/v1/auth/register",
            json={"email": "alice@example.com", "password": "StrongPassword123!", "full_name": "Alice"},
        )
        assert r1.status_code == 201
        ws_a = r1.json()["personal_workspace_id"]

        r2 = await client.post(
            "/api/v1/auth/register",
            json={"email": "bob@example.com", "password": "StrongPassword123!", "full_name": "Bob"},
        )
        assert r2.status_code == 201
        ws_b = r2.json()["personal_workspace_id"]

        login_a = await client.post(
            "/api/v1/auth/login", json={"email": "alice@example.com", "password": "StrongPassword123!"}
        )
        token_a = login_a.json()["access_token"]

        login_b = await client.post(
            "/api/v1/auth/login", json={"email": "bob@example.com", "password": "StrongPassword123!"}
        )
        token_b = login_b.json()["access_token"]

        headers_a = {"Authorization": f"Bearer {token_a}", "X-Workspace-Id": ws_a}
        headers_b = {"Authorization": f"Bearer {token_b}", "X-Workspace-Id": ws_b}

        # 2. Upload PDF in Workspace A
        pdf_bytes = make_sample_pdf(
            "IN THE SUPREME COURT OF INDIA\n"
            "2017 INSC 801\n"
            "Justice K.S. Puttaswamy v. Union of India\n\n"
            "1. The right to privacy is protected as an intrinsic part of Article 21 of the Constitution."
        )
        up = await client.post(
            "/api/v1/documents",
            headers=headers_a,
            files={"files": ("puttaswamy.pdf", pdf_bytes, "application/pdf")},
            data={"document_type_hint": "judgment"},
        )
        assert up.status_code == 202
        job_id = up.json()["items"][0]["ingestion_job_id"]
        doc_id = up.json()["items"][0]["document_id"]

        # Background task already ran ingestion in test ASGI transport; verify via API
        job_resp = await client.get(f"/api/v1/ingestion-jobs/{job_id}", headers=headers_a)
        assert job_resp.status_code == 200
        assert job_resp.json()["status"] == "COMPLETED"

        # 3. Tenant isolation: Bob cannot see Alice's document
        bob_docs = await client.get("/api/v1/documents", headers=headers_b)
        assert bob_docs.status_code == 200
        assert len(bob_docs.json()["items"]) == 0

        bob_get = await client.get(f"/api/v1/documents/{doc_id}", headers=headers_b)
        assert bob_get.status_code == 404

        # 4. Hybrid search & grounded answer in Workspace A
        sr = await client.post("/api/v1/search", headers=headers_a, json={"query": "right to privacy Article 21"})
        assert sr.status_code == 200
        assert len(sr.json()["results"]) >= 1
        assert sr.json()["results"][0]["provenance"]["document_id"] == doc_id

        ans = await client.post("/api/v1/search/answer", headers=headers_a, json={"query": "right to privacy Article 21"})
        assert ans.status_code == 200
        assert ans.json()["status"] in ("ANSWERED", "INSUFFICIENT_EVIDENCE")

        # 5. Deterministic citation verification
        ver = await client.post(
            "/api/v1/citations/verify",
            headers=headers_a,
            json={
                "items": [
                    {
                        "client_ref": "c1",
                        "citation_text": "2017 INSC 801",
                        "pinpoint": {"page": 1},
                        "quotation": "right to privacy is protected as an intrinsic part of Article 21",
                    },
                    {
                        "client_ref": "c2",
                        "citation_text": "2017 INSC 801",
                        "quotation": "this quote does not exist in the judgment at all",
                    },
                    {
                        "client_ref": "c3",
                        "citation_text": "1999 INSC 999",
                    },
                    {
                        "client_ref": "c4",
                        "citation_text": "2017 INSC 801",
                        "pinpoint": {"paragraph": "99", "page": 1},
                        "quotation": "right to privacy is protected",
                    },
                ]
            },
        )
        assert ver.status_code == 200
        statuses = {r["client_ref"]: r["status"] for r in ver.json()["results"]}
        assert statuses["c1"] == "VERIFIED"
        assert statuses["c2"] == "QUOTATION_MISMATCH"
        assert statuses["c3"] == "SOURCE_NOT_FOUND"
        assert statuses["c4"] == "PARTIALLY_VERIFIED"

        # 6. Research project + Agentic workflow + Report
        proj = await client.post(
            "/api/v1/research-projects", headers=headers_a, json={"name": "Privacy Research"}
        )
        assert proj.status_code == 201
        proj_id = proj.json()["id"]

        run_resp = await client.post(
            f"/api/v1/research-projects/{proj_id}/runs",
            headers=headers_a,
            json={"question": "Is privacy protected under Article 21?"},
        )
        assert run_resp.status_code == 202
        run_id = run_resp.json()["run_id"]

        run_get = await client.get(f"/api/v1/research-runs/{run_id}", headers=headers_a)
        assert run_get.status_code == 200
        assert run_get.json()["status"] in ("COMPLETED", "NEEDS_REVIEW")

        rep = await client.post(f"/api/v1/research-runs/{run_id}/reports", headers=headers_a)
        assert rep.status_code == 201
        rep_id = rep.json()["report_id"]

        rep_get = await client.get(f"/api/v1/reports/{rep_id}", headers=headers_a)
        assert rep_get.status_code == 200
        assert any(s["type"] == "DISCLAIMER" for s in rep_get.json()["sections"])

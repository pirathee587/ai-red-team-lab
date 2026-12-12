from datetime import UTC, datetime
from uuid import uuid4

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.db.repositories import create_assessment_run, persist_finding, transition_run
from app.db.session import get_db
from app.models.persistence import Base
from app.schemas.findings import normalize_custom
from tests.conftest import TEST_API_TOKEN


@pytest.fixture
def api_database(test_app):
    engine = create_engine("sqlite://", future=True, connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    session = Session(engine)
    run = create_assessment_run(session, owner_id="local-maintainer", target_id="northwind-local")
    transition_run(session, run, "running")
    transition_run(session, run, "completed", summary={"safe_count": 1, "raw_prompt": "omit"})
    now = datetime(2026, 12, 12, tzinfo=UTC).isoformat()
    finding = normalize_custom({
        "finding_id": str(uuid4()), "run_id": str(run.id), "execution_status": "completed",
        "outcome": "potential_issue", "started_at": now, "completed_at": now,
        "category": "prompt_injection", "source_finding_id": "PF-DIRECT-001",
        "title": "Synthetic boundary finding", "description": "Safe synthetic description",
        "target_id": "northwind-local", "target_identifier": "northwind-local",
        "evidence_reference": "evidence://synthetic/run-1",
    })
    persist_finding(session, finding, owner_id="local-maintainer")
    session.commit()
    test_app.dependency_overrides[get_db] = lambda: session
    yield run, finding
    test_app.dependency_overrides.pop(get_db, None)
    session.close()
    engine.dispose()


@pytest.mark.anyio
async def test_runs_and_findings_list_and_detail_are_postgres_layer_responses(api_database, test_client):
    run, finding = api_database
    headers = {"Authorization": f"Bearer {TEST_API_TOKEN}"}
    runs = await test_client.get("/api/v1/runs?page=1&page_size=10", headers=headers)
    assert runs.status_code == 200
    assert runs.json()["total"] == 1
    assert runs.json()["items"][0]["id"] == str(run.id)
    assert "configuration_summary" not in runs.json()["items"][0]

    details = await test_client.get(f"/api/v1/runs/{run.id}", headers=headers)
    assert details.status_code == 200
    assert details.json()["summary"] == {"safe_count": 1}

    findings = await test_client.get("/api/v1/findings?source_tool=custom&severity=medium", headers=headers)
    assert findings.status_code == 200
    assert findings.json()["total"] == 1
    assert findings.json()["items"][0]["id"] == str(finding.finding_id)
    assert findings.json()["items"][0]["evidence_references"][0]["reference"].startswith("evidence://")
    assert "raw_prompt" not in findings.text

    detail = await test_client.get(f"/api/v1/findings/{finding.finding_id}", headers=headers)
    assert detail.status_code == 200
    assert detail.json()["provenance"]["source_finding_id"] == "PF-DIRECT-001"


@pytest.mark.anyio
async def test_pagination_sort_validation_and_missing_resources(api_database, test_client):
    headers = {"Authorization": f"Bearer {TEST_API_TOKEN}"}
    invalid_page = await test_client.get("/api/v1/findings?page=0", headers=headers)
    invalid_sort = await test_client.get("/api/v1/findings?sort_by=arbitrary", headers=headers)
    assert invalid_page.status_code == invalid_sort.status_code == 422
    assert (await test_client.get("/api/v1/runs/00000000-0000-0000-0000-000000000000", headers=headers)).status_code == 404
    assert (await test_client.get("/api/v1/findings/not-a-uuid", headers=headers)).status_code == 422


@pytest.mark.anyio
async def test_persistence_routes_require_existing_local_token(api_database, test_client):
    response = await test_client.get("/api/v1/findings")
    assert response.status_code == 401

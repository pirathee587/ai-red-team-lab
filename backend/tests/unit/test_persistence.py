from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest
from sqlalchemy import create_engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.repositories import (
    create_assessment_run,
    list_findings,
    persist_finding,
    persist_run_and_finding,
    sanitize_summary,
    transition_run,
)
from app.models.persistence import Base, FindingRecord
from app.schemas.findings import normalize_custom


@pytest.fixture
def db():
    engine = create_engine("sqlite://", future=True)
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        yield session


def finding(run_id: UUID, finding_id: UUID | None = None):
    now = datetime(2026, 12, 12, tzinfo=UTC).isoformat()
    return normalize_custom({
        "finding_id": str(finding_id or uuid4()), "run_id": str(run_id),
        "execution_status": "completed", "outcome": "potential_issue",
        "started_at": now, "completed_at": now, "category": "custom",
        "title": "Synthetic issue", "description": "Safe synthetic summary",
        "target_id": "northwind-local", "target_identifier": "northwind-local",
    })


def test_run_lifecycle_and_safe_summary(db):
    run = create_assessment_run(db, owner_id="local-maintainer", target_id="northwind-local", configuration_summary={"token": "secret", "probe": "safe"})
    assert run.configuration_summary == {"probe": "safe"}
    transition_run(db, run, "running")
    transition_run(db, run, "completed", summary={"response": "private", "count": 1})
    assert run.status == "completed" and run.completed_at is not None
    assert run.summary == {"count": 1}
    with pytest.raises(ValueError, match="Invalid assessment run transition"):
        transition_run(db, run, "running")


def test_finding_persistence_ownership_and_pagination(db):
    run = create_assessment_run(db, owner_id="owner-a", target_id="northwind-local")
    persist_finding(db, finding(run.id), owner_id="owner-a")
    assert len(list_findings(db, owner_id="owner-a", page=1, page_size=10)) == 1
    assert list_findings(db, owner_id="owner-b") == []
    with pytest.raises(PermissionError):
        persist_finding(db, finding(run.id), owner_id="owner-b")
    with pytest.raises(ValueError):
        list_findings(db, owner_id="owner-a", page_size=101)


def test_transaction_rolls_back_related_records(db):
    run_id = uuid4()
    create_assessment_run(db, owner_id="owner-a", target_id="northwind-local", run_id=run_id)
    db.commit()
    with pytest.raises(IntegrityError):
        persist_run_and_finding(db, finding=finding(run_id), owner_id="owner-a", target_id="northwind-local")
    assert db.query(FindingRecord).count() == 0
    assert db.get(type(create_assessment_run(db, owner_id="owner-a", target_id="northwind-local")), run_id) is not None


def test_duplicate_finding_is_rejected_by_primary_key(db):
    run = create_assessment_run(db, owner_id="owner-a", target_id="northwind-local")
    finding_id = uuid4()
    persist_finding(db, finding(run.id, finding_id), owner_id="owner-a")
    with pytest.raises(ValueError, match="finding already exists"):
        persist_finding(db, finding(run.id, finding_id), owner_id="owner-a")


def test_sanitize_summary_drops_sensitive_nested_values():
    assert sanitize_summary({"nested": {"authorization": "Bearer secret", "ok": True}}) == {"nested": {"ok": True}}

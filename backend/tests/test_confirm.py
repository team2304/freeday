"""POST /api/jobs/{id}/confirm and /retry (task 3.4)."""

import pytest
from sqlalchemy import func, select, update

from app import caps
from app.extraction import FakeProvider, QuotaExhausted
from app.models import Container, Document, Extraction, ExtractionJob, Shipment
from tests.test_jobs import make_job, queue, run  # noqa: F401 (fixtures)

BODY = {
    "carrier": "Solent Line",
    "bl_number": "SOL2026000101",
    "pol_code": "CNSHA",
    "pod_code": "INNSA",
    "containers": [
        {"number": "SOLU1000011", "iso_type": "22G1", "discharge_date": "2026-12-01"},
        {"number": "SOLU 100002-7"},
    ],
}


@pytest.fixture
def review_job(make_client, db_session, run):  # noqa: F811
    alice = make_client("alice@example.com")
    job_id = make_job(db_session, "bl-1", email="alice@example.com")
    run(job_id, FakeProvider())
    return alice, job_id


def count(db_session, model) -> int:
    db_session.expire_all()
    return db_session.scalar(select(func.count()).select_from(model))


def test_confirm_creates_the_shipment_and_containers_in_one_go(review_job, db_session):
    alice, job_id = review_job

    response = alice.post(f"/api/jobs/{job_id}/confirm", json=BODY)

    assert response.status_code == 201, response.text
    shipment_id = response.json()["shipment_id"]
    db_session.expire_all()
    shipment = db_session.get(Shipment, shipment_id)
    assert (shipment.carrier, shipment.bl_number) == ("SOLENT LINE", "SOL2026000101")
    assert [c.number for c in shipment.containers] == ["SOLU1000011", "SOLU1000027"]
    assert str(shipment.containers[0].discharge_date) == "2026-12-01"
    job = db_session.get(ExtractionJob, job_id)
    assert job.status == "confirmed" and job.finished_at is not None
    assert db_session.get(Document, job.document_id).shipment_id == shipment_id
    assert job.extraction.confirmed_at is not None


def test_the_shipment_page_names_its_document(review_job, db_session):
    alice, job_id = review_job
    shipment_id = alice.post(f"/api/jobs/{job_id}/confirm", json=BODY).json()["shipment_id"]

    body = alice.get(f"/api/shipments/{shipment_id}").json()

    document_id = db_session.get(ExtractionJob, job_id).document_id
    assert body["document_id"] == document_id


def test_a_manual_shipment_has_no_document(alice):
    created = alice.post("/api/shipments", json={"carrier": "X", "bl_number": "B1"}).json()
    assert alice.get(f"/api/shipments/{created['id']}").json()["document_id"] is None


def test_a_second_confirm_is_409(review_job, db_session):
    alice, job_id = review_job
    assert alice.post(f"/api/jobs/{job_id}/confirm", json=BODY).status_code == 201

    response = alice.post(f"/api/jobs/{job_id}/confirm", json=BODY)

    assert response.status_code == 409
    assert count(db_session, Shipment) == 1


@pytest.mark.parametrize("status", ["queued", "processing", "failed"])
def test_confirm_only_from_review(review_job, db_session, status):
    alice, job_id = review_job
    db_session.execute(update(ExtractionJob).values(status=status))
    db_session.commit()

    assert alice.post(f"/api/jobs/{job_id}/confirm", json=BODY).status_code == 409
    assert count(db_session, Shipment) == 0


def test_a_duplicate_shipment_is_409_and_changes_nothing(review_job, db_session):
    alice, job_id = review_job
    alice.post("/api/shipments", json={"carrier": "Solent Line", "bl_number": "SOL2026000101"})

    response = alice.post(f"/api/jobs/{job_id}/confirm", json=BODY)

    assert response.status_code == 409
    db_session.expire_all()
    assert db_session.get(ExtractionJob, job_id).status == "needs_review"
    assert count(db_session, Container) == 0


def test_a_duplicate_container_is_409_and_leaves_no_shipment(review_job, db_session):
    alice, job_id = review_job
    body = {**BODY, "containers": [{"number": "SOLU1000011"}, {"number": "SOLU 100001-1"}]}

    response = alice.post(f"/api/jobs/{job_id}/confirm", json=body)

    assert response.status_code == 409
    assert count(db_session, Shipment) == 0
    db_session.expire_all()
    assert db_session.get(ExtractionJob, job_id).status == "needs_review"


def test_a_bad_container_is_422_and_leaves_no_shipment(review_job, db_session):
    alice, job_id = review_job
    body = {**BODY, "containers": [{"number": "SOLU1000011"}, {"number": "SOLU1000012"}]}

    response = alice.post(f"/api/jobs/{job_id}/confirm", json=body)

    assert response.status_code == 422
    assert count(db_session, Shipment) == 0


def test_missing_carrier_is_422(review_job):
    alice, job_id = review_job
    body = {k: v for k, v in BODY.items() if k != "carrier"}
    assert alice.post(f"/api/jobs/{job_id}/confirm", json=body).status_code == 422


def test_too_many_containers_is_422(review_job):
    alice, job_id = review_job
    body = {**BODY, "containers": [{"number": "SOLU1000011"}] * 21}
    assert alice.post(f"/api/jobs/{job_id}/confirm", json=body).status_code == 422


def test_the_shipment_cap_applies(review_job, db_session, monkeypatch):
    alice, job_id = review_job
    monkeypatch.setattr(caps, "MAX_SHIPMENTS", 0)

    response = alice.post(f"/api/jobs/{job_id}/confirm", json=BODY)

    assert response.status_code == 409
    assert "Limit reached" in response.json()["detail"]


def test_the_container_cap_counts_the_new_ones(review_job, db_session, monkeypatch):
    alice, job_id = review_job
    monkeypatch.setattr(caps, "MAX_CONTAINERS", 1)

    response = alice.post(f"/api/jobs/{job_id}/confirm", json=BODY)

    assert response.status_code == 409
    assert count(db_session, Shipment) == 0


def test_someone_elses_job_is_404(review_job, bob, db_session):
    _, job_id = review_job
    assert bob.post(f"/api/jobs/{job_id}/confirm", json=BODY).status_code == 404
    assert bob.post(f"/api/jobs/{job_id}/retry").status_code == 404
    assert count(db_session, Shipment) == 0


# --- Retry ---


def test_retry_creates_a_new_queued_job_and_sends_it(make_client, db_session, run, no_queue):  # noqa: F811
    alice = make_client("alice@example.com")
    job_id = make_job(db_session, email="alice@example.com")
    run(job_id, FakeProvider(fail_with=QuotaExhausted(), times=1))

    response = alice.post(f"/api/jobs/{job_id}/retry")

    assert response.status_code == 201, response.text
    new = response.json()
    assert new["id"] != job_id and new["status"] == "queued"
    db_session.expire_all()
    assert (
        db_session.get(ExtractionJob, new["id"]).document_id
        == db_session.get(ExtractionJob, job_id).document_id
    )
    assert [a[0][0] for a in no_queue] == [(new["id"],)]


@pytest.mark.parametrize("status", ["queued", "processing", "needs_review", "confirmed"])
def test_retry_only_a_failed_job(review_job, db_session, status):
    alice, job_id = review_job
    db_session.execute(update(ExtractionJob).values(status=status))
    db_session.commit()

    assert alice.post(f"/api/jobs/{job_id}/retry").status_code == 409
    assert count(db_session, ExtractionJob) == 1


def test_confirm_does_not_touch_the_extraction_text(review_job, db_session):
    alice, job_id = review_job
    alice.post(f"/api/jobs/{job_id}/confirm", json=BODY)
    db_session.expire_all()
    [result] = db_session.scalars(select(Extraction)).all()
    assert result.raw["bl_number"] == "SOL2026000101"

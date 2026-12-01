"""Contact-form submissions are saved with every field, request details, and outcomes."""

import importlib.util
import logging
from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import patch

import pytest
from sqlalchemy.orm import sessionmaker

from backend.models.contact_submission import ContactSubmission
from backend.tests.conftest import login_as_admin

_VALID = {
    "name": "Jane Doe",
    "email": "Jane@Example.com",
    "company": "Acme Corp",
    "message": "We need help with cloud migration.\nSecond line.",
    "phone": "555-0100",
    "industry": "Financial Services",
    "role": "CIO / CTO",
}


@pytest.fixture
def bound_sessions(db_session):
    factory = sessionmaker(autocommit=False, autoflush=False, bind=db_session.bind)
    with patch("backend.services.contact_submissions.SessionLocal", factory):
        yield factory


def _only_row(db_session) -> ContactSubmission:
    db_session.expire_all()
    rows = db_session.query(ContactSubmission).all()
    assert len(rows) == 1
    return rows[0]


def test_contact_saves_every_field_and_request_details(client, db_session, bound_sessions):
    with patch("backend.routers.public.send_contact_form_notification", return_value=(True, None)):
        res = client.post(
            "/api/contact",
            json=_VALID,
            headers={
                "User-Agent": "Mozilla/5.0 Test",
                "Referer": "https://pulseone.com/contact",
                "Origin": "https://pulseone.com",
            },
        )
    assert res.status_code == 201
    row = _only_row(db_session)
    assert row.source == "contact_form"
    assert row.name == "Jane Doe"
    assert row.email == "jane@example.com"
    assert row.company == "Acme Corp"
    assert row.message == "We need help with cloud migration.\nSecond line."
    assert row.phone == "555-0100"
    assert row.industry == "Financial Services"
    assert row.role == "CIO / CTO"
    assert row.user_agent == "Mozilla/5.0 Test"
    assert row.referer == "https://pulseone.com/contact"
    assert row.origin == "https://pulseone.com"
    assert row.client_ip
    assert row.notification_sent is True
    assert row.notification_error is None


def test_contact_records_failed_notification(client, db_session, bound_sessions):
    with patch(
        "backend.routers.public.send_contact_form_notification",
        return_value=(False, "SendGrid not configured"),
    ):
        client.post("/api/contact", json=_VALID)
    row = _only_row(db_session)
    assert row.notification_sent is False
    assert row.notification_error == "SendGrid not configured"


def test_contact_passes_submission_id_to_hubspot(client, db_session, bound_sessions):
    with (
        patch("backend.routers.public.send_contact_form_notification", return_value=(True, None)),
        patch("backend.routers.public.submit_contact_form_to_hubspot") as mock_hs,
    ):
        client.post("/api/contact", json=_VALID)
    row = _only_row(db_session)
    assert mock_hs.call_args.kwargs["submission_id"] == row.id


def test_hubspot_outcome_is_recorded_on_the_submission(db_session, bound_sessions, monkeypatch):
    from backend.config import settings
    from backend.services import contact_submissions
    from backend.services.hubspot_contact_deals import submit_contact_form_to_hubspot

    monkeypatch.setattr(settings, "hubspot_api_key", "")
    submission_id = contact_submissions.create_contact_submission(
        name="Jane Doe", email="jane@example.com", company="Acme", message="Hello"
    )
    with patch("backend.services.hubspot_sync._persist_sync_log"):
        submit_contact_form_to_hubspot(
            name="Jane Doe",
            email="jane@example.com",
            company="Acme",
            message="Hello",
            submission_id=submission_id,
        )
    row = _only_row(db_session)
    assert row.hubspot_operation == "skipped"
    assert row.hubspot_success is False
    assert row.hubspot_error == "HUBSPOT_API_KEY is not set"


def test_contact_still_sends_email_when_save_fails(client):
    def boom():
        raise RuntimeError("db down")

    with (
        patch("backend.services.contact_submissions.SessionLocal", boom),
        patch(
            "backend.routers.public.send_contact_form_notification", return_value=(True, None)
        ) as mock_send,
        patch("backend.routers.public.submit_contact_form_to_hubspot") as mock_hs,
    ):
        res = client.post("/api/contact", json=_VALID)
    assert res.status_code == 201
    mock_send.assert_called_once()
    assert mock_hs.call_args.kwargs["submission_id"] is None


def test_contact_log_line_has_submission_id_but_not_message(
    client, db_session, bound_sessions, caplog
):
    with (
        patch("backend.routers.public.send_contact_form_notification", return_value=(True, None)),
        caplog.at_level(logging.INFO, logger="backend.routers.public"),
    ):
        client.post("/api/contact", json=_VALID)
    row = _only_row(db_session)
    line = next(r.getMessage() for r in caplog.records if "[contact] inbound" in r.getMessage())
    assert f"submission_id={row.id}" in line
    assert "cloud migration" not in line


def test_admin_lists_and_searches_contact_submissions(client, db_session):
    db_session.add_all(
        [
            ContactSubmission(
                name="Marlin Howell",
                email="howell.marlin@lookalike.org",
                company="Wenatchee School District",
                message="Please send a quote for laptops.",
                created_at=datetime(2026, 11, 24, 1, 5, tzinfo=UTC),
            ),
            ContactSubmission(
                name="Alexis Larson",
                email="alexis@pargoai.com",
                company="ParGo Ai",
                message="Interested in managed IT.",
                created_at=datetime(2026, 11, 24, 18, 36, tzinfo=UTC),
            ),
        ]
    )
    db_session.commit()
    login_as_admin(client)

    res = client.get("/api/admin/hubspot/contact-submissions")
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["total"] == 2
    assert [s["name"] for s in body["submissions"]] == ["Alexis Larson", "Marlin Howell"]
    assert body["submissions"][1]["message"] == "Please send a quote for laptops."

    res = client.get("/api/admin/hubspot/contact-submissions", params={"q": "laptops"})
    assert [s["name"] for s in res.json()["submissions"]] == ["Marlin Howell"]


def test_admin_contact_submissions_require_login(client):
    assert client.get("/api/admin/hubspot/contact-submissions").status_code == 401


def _load_migration():
    path = (
        Path(__file__).resolve().parents[1]
        / "alembic"
        / "versions"
        / "20261130_contact_submissions.py"
    )
    spec = importlib.util.spec_from_file_location("contact_submissions_migration", path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def test_backfill_reads_message_and_fields_from_hubspot_sync_log():
    migration = _load_migration()
    when = datetime(2026, 11, 24, 18, 36, tzinfo=UTC)
    values = migration.submission_from_sync_log(
        {
            "created_at": when,
            "email": "alexis@pargoai.com",
            "operation": "deal_skipped_no_pipeline",
            "success": False,
            "hubspot_contact_id": "265254775988",
            "hubspot_company_id": None,
            "hubspot_deal_id": None,
            "error_message": "HUBSPOT_CONTACT_DEAL_PIPELINE_ID is not set",
            "payload": {
                "contact": {
                    "email": "alexis@pargoai.com",
                    "company": "ParGo Ai",
                    "firstname": "Alexis",
                    "lastname": "Larson",
                    "phone": "6122275514",
                    "industry": "Technology",
                    "jobtitle": "Operations",
                },
                "deal": {
                    "description": (
                        "Website contact form\nEmail: alexis@pargoai.com\nPhone: 6122275514\n"
                        "Role: Operations\nIndustry: Technology\n\nFirst line.\n\nSecond paragraph."
                    )
                },
            },
        }
    )
    assert values is not None
    assert values["created_at"] == when
    assert values["source"] == "hubspot_log_backfill"
    assert values["name"] == "Alexis Larson"
    assert values["company"] == "ParGo Ai"
    assert values["phone"] == "6122275514"
    assert values["industry"] == "Technology"
    assert values["role"] == "Operations"
    assert values["message"] == "First line.\n\nSecond paragraph."
    assert values["hubspot_operation"] == "deal_skipped_no_pipeline"
    assert values["hubspot_contact_id"] == "265254775988"

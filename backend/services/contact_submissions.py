"""Durable record of public `/contact` submissions and what happened to each one."""

from __future__ import annotations

import logging
from typing import Any

from ..database import SessionLocal
from ..models.contact_submission import ContactSubmission

logger = logging.getLogger(__name__)


def _cap(value: str | None, limit: int) -> str | None:
    if value is None:
        return None
    text = value.strip()
    return text[:limit] if text else None


def create_contact_submission(
    *,
    name: str,
    email: str,
    company: str,
    message: str,
    phone: str | None = None,
    industry: str | None = None,
    role: str | None = None,
    client_ip: str | None = None,
    user_agent: str | None = None,
    referer: str | None = None,
    origin: str | None = None,
) -> int | None:
    """Save the submission and return its id. Never raises; email and HubSpot still run on failure."""
    db = None
    try:
        db = SessionLocal()
        row = ContactSubmission(
            name=name,
            email=(email or "").strip().lower()[:320],
            company=company,
            message=message,
            phone=_cap(phone, 64),
            industry=_cap(industry, 200),
            role=_cap(role, 200),
            client_ip=_cap(client_ip, 64),
            user_agent=_cap(user_agent, 512),
            referer=_cap(referer, 1024),
            origin=_cap(origin, 255),
        )
        db.add(row)
        db.commit()
        return row.id
    except Exception:
        logger.exception("[contact] failed to save submission for %s", email)
        if db is not None:
            db.rollback()
        return None
    finally:
        if db is not None:
            db.close()


def _update(submission_id: int | None, values: dict[str, Any]) -> None:
    if submission_id is None:
        return
    db = None
    try:
        db = SessionLocal()
        row = db.get(ContactSubmission, submission_id)
        if row is None:
            return
        for key, value in values.items():
            setattr(row, key, value)
        db.commit()
    except Exception:
        logger.warning("[contact] failed to update submission %s", submission_id, exc_info=True)
        if db is not None:
            db.rollback()
    finally:
        if db is not None:
            db.close()


def record_contact_notification(submission_id: int | None, sent: bool, error: str | None) -> None:
    _update(submission_id, {"notification_sent": sent, "notification_error": error})


def record_contact_hubspot_outcome(
    submission_id: int | None,
    *,
    operation: str,
    success: bool,
    contact_id: str | None,
    company_id: str | None,
    deal_id: str | None,
    error_message: str | None,
) -> None:
    _update(
        submission_id,
        {
            "hubspot_operation": operation,
            "hubspot_success": success,
            "hubspot_contact_id": contact_id,
            "hubspot_company_id": company_id,
            "hubspot_deal_id": deal_id,
            "hubspot_error": error_message,
        },
    )

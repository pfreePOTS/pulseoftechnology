"""contact_submissions table for every public contact-form submission

Backfills earlier submissions from hubspot_sync_logs (source=contact_form), whose payload
carries the contact fields and the deal description holding the message text.

Revision ID: 20261130_contact_submissions
Revises: 20261113_hs_deal_ids
"""

from collections.abc import Sequence
from typing import Any

import sqlalchemy as sa
from alembic import op

revision: str = "20261130_contact_submissions"
down_revision: str | None = "20261113_hs_deal_ids"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

BACKFILL_SOURCE = "hubspot_log_backfill"


def _text(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def submission_from_sync_log(row: dict[str, Any]) -> dict[str, Any] | None:
    """Map one contact_form hubspot_sync_logs row to contact_submissions values."""
    payload = row.get("payload") if isinstance(row.get("payload"), dict) else {}
    contact = payload.get("contact") if isinstance(payload.get("contact"), dict) else {}
    deal = payload.get("deal") if isinstance(payload.get("deal"), dict) else {}

    description = str(deal.get("description") or "")
    message = description.split("\n\n", 1)[1].strip() if "\n\n" in description else ""
    name = " ".join(
        part for part in (_text(contact.get("firstname")), _text(contact.get("lastname"))) if part
    )
    email = _text(contact.get("email")) or _text(row.get("email"))
    if not email:
        return None
    return {
        "created_at": row.get("created_at"),
        "source": BACKFILL_SOURCE,
        "name": name,
        "email": email.lower(),
        "company": _text(contact.get("company")) or "",
        "phone": _text(contact.get("phone")),
        "industry": _text(contact.get("industry")),
        "role": _text(contact.get("jobtitle")),
        "message": message,
        "hubspot_operation": row.get("operation"),
        "hubspot_success": row.get("success"),
        "hubspot_contact_id": row.get("hubspot_contact_id"),
        "hubspot_company_id": row.get("hubspot_company_id"),
        "hubspot_deal_id": row.get("hubspot_deal_id"),
        "hubspot_error": row.get("error_message"),
    }


def upgrade() -> None:
    contact_submissions = op.create_table(
        "contact_submissions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("source", sa.String(length=32), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("email", sa.String(length=320), nullable=False),
        sa.Column("company", sa.Text(), nullable=False),
        sa.Column("phone", sa.String(length=64), nullable=True),
        sa.Column("industry", sa.String(length=200), nullable=True),
        sa.Column("role", sa.String(length=200), nullable=True),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("client_ip", sa.String(length=64), nullable=True),
        sa.Column("user_agent", sa.String(length=512), nullable=True),
        sa.Column("referer", sa.String(length=1024), nullable=True),
        sa.Column("origin", sa.String(length=255), nullable=True),
        sa.Column("notification_sent", sa.Boolean(), nullable=True),
        sa.Column("notification_error", sa.Text(), nullable=True),
        sa.Column("hubspot_operation", sa.String(length=32), nullable=True),
        sa.Column("hubspot_success", sa.Boolean(), nullable=True),
        sa.Column("hubspot_contact_id", sa.String(length=64), nullable=True),
        sa.Column("hubspot_company_id", sa.String(length=64), nullable=True),
        sa.Column("hubspot_deal_id", sa.String(length=64), nullable=True),
        sa.Column("hubspot_error", sa.Text(), nullable=True),
    )
    op.create_index("ix_contact_submissions_created_at", "contact_submissions", ["created_at"])
    op.create_index("ix_contact_submissions_email", "contact_submissions", ["email"])

    sync_logs = sa.table(
        "hubspot_sync_logs",
        sa.column("created_at", sa.DateTime(timezone=True)),
        sa.column("email", sa.String()),
        sa.column("source", sa.String()),
        sa.column("operation", sa.String()),
        sa.column("success", sa.Boolean()),
        sa.column("hubspot_contact_id", sa.String()),
        sa.column("hubspot_company_id", sa.String()),
        sa.column("hubspot_deal_id", sa.String()),
        sa.column("payload", sa.JSON()),
        sa.column("error_message", sa.Text()),
    )
    bind = op.get_bind()
    rows = bind.execute(
        sa.select(sync_logs)
        .where(sync_logs.c.source == "contact_form")
        .order_by(sync_logs.c.created_at)
    ).mappings()
    values = [v for v in (submission_from_sync_log(dict(r)) for r in rows) if v]
    if values:
        op.bulk_insert(contact_submissions, values)


def downgrade() -> None:
    op.drop_index("ix_contact_submissions_email", table_name="contact_submissions")
    op.drop_index("ix_contact_submissions_created_at", table_name="contact_submissions")
    op.drop_table("contact_submissions")

from datetime import UTC, datetime

from sqlalchemy import Boolean, DateTime, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from ..database import Base


class ContactSubmission(Base):
    """One row per public `/contact` form submission, written before email and HubSpot run."""

    __tablename__ = "contact_submissions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
        index=True,
    )
    source: Mapped[str] = mapped_column(String(32), nullable=False, default="contact_form")

    name: Mapped[str] = mapped_column(Text, nullable=False)
    email: Mapped[str] = mapped_column(String(320), nullable=False, index=True)
    company: Mapped[str] = mapped_column(Text, nullable=False)
    phone: Mapped[str | None] = mapped_column(String(64), nullable=True)
    industry: Mapped[str | None] = mapped_column(String(200), nullable=True)
    role: Mapped[str | None] = mapped_column(String(200), nullable=True)
    message: Mapped[str] = mapped_column(Text, nullable=False)

    client_ip: Mapped[str | None] = mapped_column(String(64), nullable=True)
    user_agent: Mapped[str | None] = mapped_column(String(512), nullable=True)
    referer: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    origin: Mapped[str | None] = mapped_column(String(255), nullable=True)

    notification_sent: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    notification_error: Mapped[str | None] = mapped_column(Text, nullable=True)

    hubspot_operation: Mapped[str | None] = mapped_column(String(32), nullable=True)
    hubspot_success: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    hubspot_contact_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    hubspot_company_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    hubspot_deal_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    hubspot_error: Mapped[str | None] = mapped_column(Text, nullable=True)

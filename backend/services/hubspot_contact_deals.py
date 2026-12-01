"""Push a public contact-form submission to HubSpot as a contact, company, deal, and note.

Subscriber newsletter sync stays in ``hubspot_sync``. This path never sets
``pulse_*`` properties and never adds the person to the newsletter list.
"""

from __future__ import annotations

import html
import logging
import re
import time
from typing import Any

from hubspot.crm.companies import PublicObjectSearchRequest as CompanySearchRequest
from hubspot.crm.companies import SimplePublicObjectInputForCreate as CompanyCreate
from hubspot.crm.contacts import (
    PublicObjectSearchRequest,
    SimplePublicObjectInput,
    SimplePublicObjectInputForCreate,
)
from hubspot.crm.deals import SimplePublicObjectInputForCreate as DealCreate
from hubspot.crm.objects.notes import (
    AssociationSpec,
    PublicAssociationsForObject,
    PublicObjectId,
)
from hubspot.crm.objects.notes import SimplePublicObjectInputForCreate as NoteCreate

from ..config import settings
from ..log_events import kv
from . import hubspot_sync
from .contact_submissions import record_contact_hubspot_outcome

logger = logging.getLogger(__name__)

_DEAL_NAME_MAX = 200
_PUBLIC_EMAIL_DOMAINS = frozenset(
    {
        "gmail.com",
        "yahoo.com",
        "hotmail.com",
        "outlook.com",
        "live.com",
        "msn.com",
        "icloud.com",
        "aol.com",
        "proton.me",
        "protonmail.com",
    }
)


def _clean(value: str | None) -> str | None:
    if value is None:
        return None
    text = value.strip()
    return text or None


def _split_name(name: str) -> tuple[str, str | None]:
    parts = name.split(None, 1)
    if not parts:
        return "", None
    if len(parts) == 1:
        return parts[0], None
    return parts[0], parts[1]


def _company_domain(email: str) -> str | None:
    domain = email.rsplit("@", 1)[-1].strip().lower()
    if not domain or "." not in domain or domain in _PUBLIC_EMAIL_DOMAINS:
        return None
    return domain


def _contact_properties(
    *,
    name: str,
    email: str,
    company: str,
    phone: str | None,
    industry: str | None,
    role: str | None,
) -> dict[str, str]:
    first, last = _split_name(name)
    props: dict[str, str] = {"email": email, "company": company}
    if first:
        props["firstname"] = first
    if last:
        props["lastname"] = last
    if phone:
        props["phone"] = phone
    if industry:
        props["industry"] = industry
    if role:
        props["jobtitle"] = role
    return props


def _company_properties(
    *,
    company: str,
    email: str,
    phone: str | None,
) -> dict[str, str]:
    props: dict[str, str] = {"name": company}
    if phone:
        props["phone"] = phone
    domain = _company_domain(email)
    if domain:
        props["domain"] = domain
    return props


def _deal_name(company: str, name: str) -> str:
    raw = f"{company} — {name}".strip()
    if len(raw) <= _DEAL_NAME_MAX:
        return raw
    return raw[:_DEAL_NAME_MAX].rstrip()


def _deal_description(
    *,
    email: str,
    phone: str | None,
    role: str | None,
    industry: str | None,
    message: str,
) -> str:
    lines = ["Website contact form", f"Email: {email}"]
    if phone:
        lines.append(f"Phone: {phone}")
    if role:
        lines.append(f"Role: {role}")
    if industry:
        lines.append(f"Industry: {industry}")
    lines.append("")
    lines.append(message)
    return "\n".join(lines)


def _deal_properties(
    *,
    company: str,
    name: str,
    email: str,
    phone: str | None,
    role: str | None,
    industry: str | None,
    message: str,
    pipeline_id: str,
    stage_id: str,
) -> dict[str, str]:
    props = {
        "dealname": _deal_name(company, name),
        "description": _deal_description(
            email=email,
            phone=phone,
            role=role,
            industry=industry,
            message=message,
        ),
    }
    if pipeline_id:
        props["pipeline"] = pipeline_id
    if stage_id:
        props["dealstage"] = stage_id
    return props


def _eq_filter(property_name: str, value: str) -> dict[str, Any]:
    return {
        "filters": [
            {
                "propertyName": property_name,
                "operator": "EQ",
                "value": value,
            }
        ]
    }


def _error_text(exc: Exception) -> str:
    return str(exc)[:2000]


def _is_bad_request(exc: Exception) -> bool:
    return getattr(exc, "status", None) == 400


def _new_contact_source_properties() -> dict[str, str]:
    pairs = (
        (
            settings.hubspot_new_contact_source_property,
            settings.hubspot_contact_form_source_value,
        ),
        (
            settings.hubspot_new_contact_campaign_property,
            settings.hubspot_new_contact_campaign_value,
        ),
    )
    return {
        name.strip(): value.strip()
        for name, value in pairs
        if (name or "").strip() and (value or "").strip()
    }


def _deal_engagement_source_properties() -> dict[str, str]:
    name = (settings.hubspot_deal_engagement_source_property or "").strip()
    value = (settings.hubspot_deal_engagement_source_value or "").strip()
    return {name: value} if name and value else {}


def _upsert_contact(
    client: Any,
    props: dict[str, str],
    new_contact_props: dict[str, str],
) -> tuple[str | None, str | None, str | None]:
    """Return (contact id, error, warning). Source fields go on brand-new contacts only."""
    try:
        found = client.crm.contacts.search_api.do_search(
            PublicObjectSearchRequest(
                filter_groups=[_eq_filter("email", props["email"])],
                properties=["email"],
                limit=1,
            )
        )
        if found.total > 0:
            contact_id = str(found.results[0].id)
            client.crm.contacts.basic_api.update(
                contact_id,
                SimplePublicObjectInput(properties=props),
            )
            return contact_id, None, None
        try:
            created = client.crm.contacts.basic_api.create(
                SimplePublicObjectInputForCreate(properties={**props, **new_contact_props})
            )
            return str(created.id), None, None
        except Exception as exc:
            if not new_contact_props or not _is_bad_request(exc):
                raise
            logger.warning("[hubspot] contact_form contact source rejected: %s", exc)
            warning = f"Contact source fields rejected: {_error_text(exc)}"
        created = client.crm.contacts.basic_api.create(
            SimplePublicObjectInputForCreate(properties=props)
        )
        return str(created.id), None, warning
    except Exception as exc:
        logger.warning("[hubspot] contact_form contact upsert failed: %s", exc)
        return None, _error_text(exc), None


def _find_or_create_company(
    client: Any,
    props: dict[str, str],
) -> tuple[str | None, str | None]:
    try:
        found = client.crm.companies.search_api.do_search(
            CompanySearchRequest(
                filter_groups=[_eq_filter("name", props["name"])],
                properties=["name"],
                limit=1,
            )
        )
        if found.total > 0:
            return str(found.results[0].id), None
        created = client.crm.companies.basic_api.create(CompanyCreate(properties=props))
        return str(created.id), None
    except Exception as exc:
        logger.warning("[hubspot] contact_form company upsert failed: %s", exc)
        return None, _error_text(exc)


def _create_deal(
    client: Any,
    props: dict[str, str],
    optional_props: dict[str, str],
) -> tuple[str | None, str | None, str | None]:
    """Return (deal id, error, warning). Drops ``optional_props`` from ``props`` if HubSpot rejects them."""
    try:
        try:
            created = client.crm.deals.basic_api.create(DealCreate(properties=props))
            return str(created.id), None, None
        except Exception as exc:
            if not optional_props or not _is_bad_request(exc):
                raise
            logger.warning("[hubspot] contact_form deal engagement source rejected: %s", exc)
            warning = f"Deal engagement source rejected: {_error_text(exc)}"
        for key in optional_props:
            props.pop(key, None)
        created = client.crm.deals.basic_api.create(DealCreate(properties=props))
        return str(created.id), None, warning
    except Exception as exc:
        logger.warning("[hubspot] contact_form deal create failed: %s", exc)
        return None, _error_text(exc), None


def _label_key(label: str | None) -> str:
    return re.sub(r"[^a-z0-9]", "", (label or "").lower())


def _resolve_deal_pipeline(client: Any) -> tuple[str, str, str | None]:
    """Return (pipeline id, stage id, error). Configured ids win; otherwise match by label."""
    pipeline_id = (settings.hubspot_contact_deal_pipeline_id or "").strip()
    stage_id = (settings.hubspot_contact_deal_stage_id or "").strip()
    if pipeline_id and stage_id:
        return pipeline_id, stage_id, None

    pipeline_name = (settings.hubspot_contact_deal_pipeline_name or "").strip()
    stage_name = (settings.hubspot_contact_deal_stage_name or "").strip()
    if not pipeline_name or not stage_name:
        return (
            "",
            "",
            (
                "Set HUBSPOT_CONTACT_DEAL_PIPELINE_ID and HUBSPOT_CONTACT_DEAL_STAGE_ID, "
                "or the pipeline and stage names"
            ),
        )
    try:
        pipelines = list(client.crm.pipelines.pipelines_api.get_all("deals").results or [])
    except Exception as exc:
        logger.warning("[hubspot] contact_form pipeline lookup failed: %s", exc)
        return "", "", f"Could not read deal pipelines: {_error_text(exc)}"

    wanted = _label_key(pipeline_name)
    for pipeline in pipelines:
        if _label_key(pipeline.label) not in (wanted, wanted + "pipeline"):
            continue
        stages = list(pipeline.stages or [])
        for stage in stages:
            if _label_key(stage.label) == _label_key(stage_name):
                return str(pipeline.id), str(stage.id), None
        found = ", ".join(str(s.label) for s in stages)
        return "", "", f"Stage '{stage_name}' not found in '{pipeline.label}' (stages: {found})"
    found = ", ".join(str(p.label) for p in pipelines)
    return "", "", f"Deal pipeline '{pipeline_name}' not found (pipelines: {found})"


_NOTE_TO_CONTACT = 202
_NOTE_TO_DEAL = 214


def _note_body(
    *,
    name: str,
    email: str,
    company: str,
    phone: str | None,
    industry: str | None,
    role: str | None,
    message: str,
) -> str:
    rows = [("Name", name), ("Email", email), ("Company", company)]
    rows += [
        (label, value)
        for label, value in (("Phone", phone), ("Industry", industry), ("Role", role))
        if value
    ]
    details = "<br>".join(f"{label}: {html.escape(value)}" for label, value in rows)
    text = html.escape(message).replace("\n", "<br>")
    return f"<p><strong>Website contact form submission</strong></p><p>{details}</p><p>{text}</p>"


def _create_form_note(
    client: Any,
    *,
    deal_id: str,
    contact_id: str,
    body: str,
) -> str | None:
    """Attach the form text as a note on the deal and contact. Returns an error, or None."""

    def target(object_id: str, type_id: int) -> PublicAssociationsForObject:
        return PublicAssociationsForObject(
            to=PublicObjectId(id=object_id),
            types=[
                AssociationSpec(
                    association_category="HUBSPOT_DEFINED",
                    association_type_id=type_id,
                )
            ],
        )

    try:
        client.crm.objects.notes.basic_api.create(
            NoteCreate(
                properties={
                    "hs_timestamp": str(int(time.time() * 1000)),
                    "hs_note_body": body,
                },
                associations=[
                    target(deal_id, _NOTE_TO_DEAL),
                    target(contact_id, _NOTE_TO_CONTACT),
                ],
            )
        )
        return None
    except Exception as exc:
        logger.warning("[hubspot] contact_form note create failed: %s", exc)
        return f"Form note not created: {_error_text(exc)}"


def _associate(
    client: Any,
    from_type: str,
    from_id: str,
    to_type: str,
    to_id: str,
) -> str | None:
    try:
        client.crm.associations.v4.basic_api.create_default(from_type, from_id, to_type, to_id)
        return None
    except Exception as exc:
        logger.warning(
            "[hubspot] contact_form association %s→%s failed: %s",
            from_type,
            to_type,
            exc,
        )
        return _error_text(exc)


def _record(
    *,
    email: str,
    source: str,
    operation: str,
    success: bool,
    hubspot_contact_id: str | None,
    hubspot_company_id: str | None,
    hubspot_deal_id: str | None,
    payload: dict[str, Any],
    error_message: str | None,
) -> None:
    logger.info(
        "[hubspot] contact_form %s",
        kv(
            email=email,
            operation=operation,
            hubspot_contact_id=hubspot_contact_id or "",
            hubspot_company_id=hubspot_company_id or "",
            hubspot_deal_id=hubspot_deal_id or "",
        ),
    )
    hubspot_sync._persist_sync_log(
        subscriber_id=None,
        email=email,
        source=source,
        operation=operation,
        success=success,
        hubspot_contact_id=hubspot_contact_id,
        hubspot_company_id=hubspot_company_id,
        hubspot_deal_id=hubspot_deal_id,
        payload=payload,
        error_message=error_message,
    )


def submit_contact_form_to_hubspot(
    *,
    name: str,
    email: str,
    company: str,
    message: str,
    phone: str | None = None,
    industry: str | None = None,
    role: str | None = None,
    source: str = "contact_form",
    submission_id: int | None = None,
) -> bool:
    """Create a contact, a company, a new deal, and a note with the form text.

    Returns True only when the deal lands. Rejected source fields and a failed note are
    reported in the log row's error text without failing the deal.
    """
    email = (email or "").strip().lower()
    name = (name or "").strip()
    company_name = (company or "").strip()
    message = (message or "").strip()
    phone = _clean(phone)
    industry = _clean(industry)
    role = _clean(role)

    new_contact_props = _new_contact_source_properties()
    engagement_props = _deal_engagement_source_properties()
    warnings: list[str] = []
    contact_props = _contact_properties(
        name=name,
        email=email,
        company=company_name,
        phone=phone,
        industry=industry,
        role=role,
    )
    company_props = (
        _company_properties(company=company_name, email=email, phone=phone) if company_name else {}
    )
    deal_props = _deal_properties(
        company=company_name,
        name=name,
        email=email,
        phone=phone,
        role=role,
        industry=industry,
        message=message,
        pipeline_id="",
        stage_id="",
    )
    payload: dict[str, Any] = {
        "contact": contact_props,
        "new_contact_only": new_contact_props,
        "company": company_props,
        "deal": deal_props,
    }

    def finish(
        operation: str,
        *,
        success: bool,
        contact_id: str | None = None,
        company_id: str | None = None,
        deal_id: str | None = None,
        error_message: str | None = None,
    ) -> bool:
        error_message = "; ".join(part for part in (error_message, *warnings) if part) or None
        _record(
            email=email,
            source=source,
            operation=operation,
            success=success,
            hubspot_contact_id=contact_id,
            hubspot_company_id=company_id,
            hubspot_deal_id=deal_id,
            payload=payload,
            error_message=error_message,
        )
        record_contact_hubspot_outcome(
            submission_id,
            operation=operation,
            success=success,
            contact_id=contact_id,
            company_id=company_id,
            deal_id=deal_id,
            error_message=error_message,
        )
        return success

    if not (settings.hubspot_api_key or "").strip():
        return finish(
            "skipped",
            success=False,
            error_message="HUBSPOT_API_KEY is not set",
        )

    client = hubspot_sync._get_hs_client()
    contact_id, contact_error, contact_warning = _upsert_contact(
        client, contact_props, new_contact_props
    )
    if contact_warning:
        warnings.append(contact_warning)
    if contact_error or not contact_id:
        return finish(
            "error_contact",
            success=False,
            error_message=contact_error or "HubSpot contact id missing",
        )

    company_id: str | None = None
    company_error: str | None = None
    if company_props:
        company_id, company_error = _find_or_create_company(client, company_props)
        if company_id and not company_error:
            assoc_error = _associate(client, "contacts", contact_id, "companies", company_id)
            if assoc_error:
                company_error = assoc_error
    else:
        company_error = "Company name is empty"

    pipeline_id, stage_id, pipeline_error = _resolve_deal_pipeline(client)
    if pipeline_error:
        skip_message = pipeline_error
        if company_error:
            skip_message = f"{skip_message}; {company_error}"
        return finish(
            "deal_skipped_no_pipeline",
            success=False,
            contact_id=contact_id,
            company_id=company_id,
            error_message=skip_message,
        )
    deal_props["pipeline"] = pipeline_id
    deal_props["dealstage"] = stage_id
    deal_props.update(engagement_props)

    deal_id, deal_error, deal_warning = _create_deal(client, deal_props, engagement_props)
    if deal_warning:
        warnings.append(deal_warning)
    if deal_error or not deal_id:
        parts = [part for part in (company_error, deal_error or "HubSpot deal id missing") if part]
        return finish(
            "error_deal",
            success=False,
            contact_id=contact_id,
            company_id=company_id,
            error_message="; ".join(parts),
        )

    link_error = _associate(client, "deals", deal_id, "contacts", contact_id)
    if link_error:
        parts = [part for part in (company_error, link_error) if part]
        return finish(
            "error_deal",
            success=False,
            contact_id=contact_id,
            company_id=company_id,
            deal_id=deal_id,
            error_message="; ".join(parts),
        )

    note_error = _create_form_note(
        client,
        deal_id=deal_id,
        contact_id=contact_id,
        body=_note_body(
            name=name,
            email=email,
            company=company_name,
            phone=phone,
            industry=industry,
            role=role,
            message=message,
        ),
    )
    if note_error:
        warnings.append(note_error)

    if company_id:
        company_link_error = _associate(client, "deals", deal_id, "companies", company_id)
        if company_link_error:
            company_error = company_link_error

    if company_error:
        return finish(
            "deal_created_company_failed",
            success=False,
            contact_id=contact_id,
            company_id=company_id,
            deal_id=deal_id,
            error_message=company_error,
        )

    return finish(
        "deal_created",
        success=True,
        contact_id=contact_id,
        company_id=company_id,
        deal_id=deal_id,
    )

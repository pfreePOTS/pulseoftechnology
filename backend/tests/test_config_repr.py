"""PULSE-047: secrets must never appear when the settings object is printed."""

from __future__ import annotations

from backend.config import Settings

SECRET_FIELDS = (
    "database_url",
    "admin_jwt_secret",
    "subscriber_token_secret",
    "deepseek_api_key",
    "openai_api_key",
    "anthropic_api_key",
    "sendgrid_api_key",
    "turnstile_secret_key",
    "hubspot_api_key",
    "pinecone_api_key",
    "admin_password",
    "admin_password_hash",
    "admin_mfa_dev_code",
)


def test_settings_repr_and_str_hide_secret_values():
    values = {name: f"canary-{name}-value" for name in SECRET_FIELDS}
    values["database_url"] = "postgresql://u:canary-db-password@db:5432/x"
    s = Settings(**values)

    printed = repr(s) + str(s)
    assert "canary-" not in printed
    assert "sendgrid_from_email" in printed  # non-secret fields still print


def test_secret_values_remain_readable_as_plain_strings():
    s = Settings(sendgrid_api_key="canary-sg")
    assert s.sendgrid_api_key == "canary-sg"

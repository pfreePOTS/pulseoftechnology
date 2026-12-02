"""Site timezone setting exposed to the public frontend."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from backend.config import Settings, settings


def test_site_timezone_defaults_to_new_york():
    assert Settings.model_fields["site_timezone"].default == "America/New_York"


def test_site_timezone_rejects_unknown_zone():
    with pytest.raises(ValidationError):
        Settings(site_timezone="Mars/Olympus_Mons")


def test_public_site_settings_returns_timezone(client, monkeypatch):
    monkeypatch.setattr(settings, "site_timezone", "America/Chicago")
    res = client.get("/api/public/site-settings")
    assert res.status_code == 200
    assert res.json() == {"timezone": "America/Chicago"}

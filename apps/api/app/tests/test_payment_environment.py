"""Payment environment guards (no database).

Without RazorpayX credentials payouts run in mock mode: rows are written and no
external call is made. Mock mode releases payment runs only in development, so
a payslip outside development is always backed by a configured provider. The
development-only gateway test mode is gone and has no route.
"""

from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import HTTPException

from app.core.config import settings
from app.main import app
from app.schemas.payment_runs import RunAction
from app.services import payment_runs as runs


def _credentials(monkeypatch, key_id="", secret=""):
    monkeypatch.setattr(settings, "RAZORPAY_KEY_ID", key_id)
    monkeypatch.setattr(settings, "RAZORPAY_KEY_SECRET", secret)


@pytest.mark.parametrize(
    ("key_id", "mode"), [("", "mock"), ("rzp_test_example", "test"), ("rzp_live_example", "live")]
)
def test_provider_mode_follows_the_credentials(monkeypatch, key_id, mode):
    _credentials(monkeypatch, key_id, "example-secret" if key_id else "")
    assert runs.provider_mode() == mode


def test_mock_mode_releases_only_in_development(monkeypatch):
    _credentials(monkeypatch)
    monkeypatch.setattr(settings, "FINANCE_RUNS_LIVE_RELEASE", True)
    monkeypatch.setattr(settings, "ENV", "development")
    assert runs.release_enabled() is True
    monkeypatch.setattr(settings, "ENV", "production")
    assert runs.release_enabled() is False


class _RunWithoutItems:
    async def scalars(self, _statement):
        return SimpleNamespace(all=lambda: [])


@pytest.mark.asyncio
async def test_mock_mode_cannot_approve_a_run_outside_development(monkeypatch):
    _credentials(monkeypatch)
    monkeypatch.setattr(settings, "ENV", "production")
    run = SimpleNamespace(id=uuid4(), version=3, state="submitted", owner_id=uuid4(), history=[])
    checker = SimpleNamespace(id=uuid4(), role="admin")
    with pytest.raises(HTTPException) as refused:
        await runs.change(_RunWithoutItems(), run, checker, "approve", RunAction(version=3))
    assert refused.value.status_code == 409
    assert refused.value.detail == "A configured payout provider is required outside development."
    assert run.state == "submitted"


def test_payout_routes_offer_no_gateway_test_mode():
    payout_actions = {
        path for path in app.openapi()["paths"] if path.startswith("/api/v1/payouts/{payout_id}/")
    }
    assert "/api/v1/payouts/{payout_id}/approve" in payout_actions
    assert not [path for path in payout_actions if path.endswith("-gateway")]

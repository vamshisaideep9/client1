"""Payment environment guards (no database).

Without RazorpayX credentials payouts run in mock mode: rows are written and no
external call is made. Mock mode settles payouts and releases payment runs only
in development, so a paid ledger row or payslip outside development is always
backed by a configured provider. The
development-only gateway test mode is gone and has no route. RazorpayX test keys
(the dev sandbox) are a provider mode of their own; the production boot guard
and the go-live checklist are covered at the end.
"""

from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from app.core.config import Settings, settings
from app.main import app
from app.models.payout import PayoutProvider
from app.schemas.payment_runs import RunAction
from app.services import payment_runs as runs
from app.services import payments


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


@pytest.mark.parametrize(
    ("env", "allowed"),
    [("development", True), ("staging", False), ("production", False), ("test", False)],
)
def test_mock_settlement_is_allowed_only_in_development(monkeypatch, env, allowed):
    """Without keys an online payout can only settle as a mock, which writes a
    paid ledger row while no money moves: legitimate in development alone."""
    _credentials(monkeypatch)
    monkeypatch.setattr(settings, "ENV", env)
    assert payments.mock_settlement_allowed() is allowed
    assert payments.online_payouts_enabled() is allowed
    if allowed:
        payments._require_online_gateway()
    else:
        with pytest.raises(payments.PayoutGatewayNotConfigured) as refused:
            payments._require_online_gateway()
        assert str(refused.value) == payments.GATEWAY_UNCONFIGURED


@pytest.mark.parametrize("env", ["development", "staging", "production"])
@pytest.mark.parametrize("key_id", ["rzp_test_example", "rzp_live_example"])
def test_gateway_keys_send_online_payouts_in_every_environment(monkeypatch, env, key_id):
    _credentials(monkeypatch, key_id, "example-secret")
    monkeypatch.setattr(settings, "ENV", env)
    assert payments.online_payouts_enabled() is True
    payments._require_online_gateway()


@pytest.mark.parametrize(
    ("key_id", "env", "live_release", "released"),
    [
        ("", "development", False, True),
        ("", "staging", True, False),
        ("", "production", True, False),
        ("rzp_test_example", "development", False, True),
        ("rzp_test_example", "staging", True, False),
        ("rzp_test_example", "production", True, False),
        ("rzp_live_example", "development", False, False),
        ("rzp_live_example", "production", False, False),
        ("rzp_live_example", "production", True, True),
    ],
)
def test_payment_run_release_rule_is_unchanged(monkeypatch, key_id, env, live_release, released):
    """Payment runs keep their gate: live mode follows FINANCE_RUNS_LIVE_RELEASE,
    mock and Test Mode release only in development."""
    _credentials(monkeypatch, key_id, "example-secret" if key_id else "")
    monkeypatch.setattr(settings, "ENV", env)
    monkeypatch.setattr(settings, "FINANCE_RUNS_LIVE_RELEASE", live_release)
    assert runs.release_enabled() is released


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


# Production boot guard (core/config.py::_guard_live_payments) and the go-live
# checklist (docs/payments-go-live.md): the guard is unchanged, and everything
# except the four gateway values can be set before go-live.
_PRODUCTION = {
    "ENV": "production",
    "SECRET_KEY": "x" * 48,
    "SPACES_ENDPOINT_URL": "https://nyc3.digitaloceanspaces.com",
    "SPACES_ACCESS_KEY": "real-access-key",
    "SPACES_SECRET_KEY": "real-secret-key",
    "PUBLIC_WEB_ORIGIN": "https://app.example.com",
    "MEDIA_MALWARE_SCAN_MODE": "clamav",
    "MEDIA_VIDEO_PROCESSOR_URL": "http://media-runtime:8080",
}
_SET_IN_ADVANCE = {
    "PAYOUT_MAX_AMOUNT_PAISE": 5_000_000,
    "PAYOUT_DAILY_CAP_PAISE": 50_000_000,
    "FINANCE_RUNS_LIVE_RELEASE": True,
}
_NO_GATEWAY = {
    "RAZORPAY_KEY_ID": "",
    "RAZORPAY_KEY_SECRET": "",
    "RAZORPAY_WEBHOOK_SECRET": "",
    "RAZORPAYX_ACCOUNT_NUMBER": "",
}
_LIVE_GATEWAY = {
    "RAZORPAY_KEY_ID": "rzp_live_example",
    "RAZORPAY_KEY_SECRET": "example-key-secret",
    "RAZORPAY_WEBHOOK_SECRET": "example-webhook-secret",
    "RAZORPAYX_ACCOUNT_NUMBER": "2323230000000001",
}


def _apply(monkeypatch, configured: Settings) -> None:
    for name in (*_SET_IN_ADVANCE, *_NO_GATEWAY, "ENV"):
        monkeypatch.setattr(settings, name, getattr(configured, name))


def test_production_boots_with_go_live_settings_ahead_of_the_keys(monkeypatch):
    configured = Settings(**_PRODUCTION, **_SET_IN_ADVANCE, **_NO_GATEWAY)
    _apply(monkeypatch, configured)
    assert runs.provider_mode() == "mock"
    assert runs.release_enabled() is False  # live release waits for live keys
    # Standalone UPI and bank payouts wait for the keys too; cheques do not.
    assert payments.online_payouts_enabled() is False


def test_swapping_in_the_four_live_values_enables_live_release(monkeypatch):
    configured = Settings(**_PRODUCTION, **_SET_IN_ADVANCE, **_LIVE_GATEWAY)
    _apply(monkeypatch, configured)
    assert runs.provider_mode() == "live"
    assert runs.release_enabled() is True
    assert payments.online_payouts_enabled() is True


@pytest.mark.parametrize(
    ("missing", "unset"),
    [
        ("RAZORPAY_WEBHOOK_SECRET", ""),
        ("RAZORPAYX_ACCOUNT_NUMBER", ""),
        ("PAYOUT_MAX_AMOUNT_PAISE", 0),
        ("PAYOUT_DAILY_CAP_PAISE", 0),
    ],
)
def test_production_refuses_live_keys_without_the_safety_envelope(missing, unset):
    values = {**_SET_IN_ADVANCE, **_LIVE_GATEWAY, missing: unset}
    with pytest.raises(ValidationError) as refused:
        Settings(**_PRODUCTION, **values)
    assert missing in str(refused.value)


@pytest.mark.parametrize("only", ["RAZORPAY_KEY_ID", "RAZORPAY_KEY_SECRET"])
def test_production_refuses_half_a_key_pair(only):
    values = {**_SET_IN_ADVANCE, **_LIVE_GATEWAY, only: ""}
    with pytest.raises(ValidationError, match="must be set together"):
        Settings(**_PRODUCTION, **values)


def test_development_sandbox_keys_skip_the_production_guard(monkeypatch):
    configured = Settings(
        ENV="development",
        RAZORPAY_KEY_ID="rzp_test_example",
        RAZORPAY_KEY_SECRET="example-key-secret",
        RAZORPAY_WEBHOOK_SECRET="",
        RAZORPAYX_ACCOUNT_NUMBER="",
        PAYOUT_MAX_AMOUNT_PAISE=0,
        PAYOUT_DAILY_CAP_PAISE=0,
    )
    # Booting is allowed, which is why the droplet README lists every value as
    # required for sandbox mode. Payouts then fail closed on the unset caps.
    _apply(monkeypatch, configured)
    assert runs.provider_mode() == "test"
    assert payments._requires_configured_caps(PayoutProvider.RAZORPAYX) is True

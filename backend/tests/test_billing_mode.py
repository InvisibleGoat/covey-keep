"""CK-111 — BILLING_MODE: the plans hidden by a setting (THE DESIGN A;
Steven's ruling of 2026-12-03, the launch plan's row 9, option (b)).

`BILLING_MODE` is exactly `stripe` or `off`, in lower case, on the API's
Settings alone, and `stripe` by default — so the dev deploy, a local run and
this suite change nothing. Under `stripe` the four STRIPE_* settings are
required exactly as since CK-73, each missing one refusing to boot by its
name. Under `off` they are optional and nothing reads them; a value that IS
set is still shape-checked, so a live key boots nowhere. Under `off` the
Billing router's four routes answer the 404 an unknown path answers, before
anything else (no auth, no body), `GET /auth/me` says `plans_offered: false`,
and a deletion completes with no Stripe value set and no Stripe call.
"""

import pytest
import yaml
from pydantic import ValidationError

from app.config import BACKEND_DIR, Settings, WorkerSettings
from app.config import settings as live_settings
from app.services import billing
from tests.test_account_deletion import delete_account
from tests.test_gatherings import _signed_in_headers

REPO_ROOT = BACKEND_DIR.parent
FOUR = ("STRIPE_API_KEY", "STRIPE_WEBHOOK_SECRET", "STRIPE_PRICE_LOOKUP_100K", "STRIPE_PRICE_LOOKUP_300K")

# The four routes, each as a caller would reach it.
ROUTES = (
    ("GET", "/billing"),
    ("POST", "/billing/checkout"),
    ("POST", "/billing/portal"),
    ("POST", "/billing/stripe/webhook"),
)


def _without_the_four(monkeypatch):
    for name in FOUR:
        monkeypatch.delenv(name, raising=False)


@pytest.fixture
def billing_off(monkeypatch):
    """The API as production runs it: BILLING_MODE=off and no Stripe value."""
    monkeypatch.setattr(live_settings, "billing_mode", "off")
    for field in ("stripe_api_key", "stripe_webhook_secret", "stripe_price_lookup_100k", "stripe_price_lookup_300k"):
        monkeypatch.setattr(live_settings, field, None)

    def _no_stripe(*args, **kwargs):
        raise AssertionError("Stripe was called with BILLING_MODE=off")

    for name in ("client", "close_customer", "checkout_url", "portal_url", "fetch_subscription", "price_for", "verify_event"):
        monkeypatch.setattr(billing, name, _no_stripe)


# --- the setting, at boot ---------------------------------------------------------------


@pytest.mark.parametrize("bad", ["Off", "STRIPE", "none", "", "off ", "disabled"])
def test_a_misspelled_billing_mode_refuses_to_boot_naming_the_variable_and_never_the_value(bad):
    with pytest.raises(ValidationError) as excinfo:
        Settings(_env_file=None, billing_mode=bad)
    assert [tuple(err["loc"]) for err in excinfo.value.errors()] == [("billing_mode",)]
    rendered = str(excinfo.value) + repr(excinfo.value)
    assert "BILLING_MODE must be exactly stripe or off, in lower case" in rendered
    assert "input_value" not in rendered
    if bad.strip():
        assert repr(bad) not in rendered


def test_the_default_is_stripe():
    assert Settings(_env_file=None).billing_mode == "stripe"
    assert live_settings.billing_mode == "stripe"


def test_under_stripe_each_missing_stripe_value_refuses_to_boot_naming_its_variable(monkeypatch):
    _without_the_four(monkeypatch)
    with pytest.raises(ValidationError) as excinfo:
        Settings(_env_file=None, billing_mode="stripe")
    errors = excinfo.value.errors()
    assert {tuple(err["loc"])[0] for err in errors} == {name.lower() for name in FOUR}
    # The type stays "missing" (test_billing.py's CK-73 pin reads it), and
    # the message names the variable and the mode.
    assert {err["type"] for err in errors} == {"missing"}
    rendered = str(excinfo.value)
    for name in FOUR:
        assert f"{name} is required when BILLING_MODE is stripe" in rendered


def test_off_boots_with_no_stripe_value_and_a_set_value_is_still_shape_checked(monkeypatch):
    _without_the_four(monkeypatch)
    built = Settings(_env_file=None, billing_mode="off")
    assert built.billing_mode == "off"
    assert (
        built.stripe_api_key,
        built.stripe_webhook_secret,
        built.stripe_price_lookup_100k,
        built.stripe_price_lookup_300k,
    ) == (None, None, None, None)
    # A live key boots nowhere: set under off, it is refused by shape.
    live_key = "rk_" + "live_" + "0" * 24
    with pytest.raises(ValidationError) as excinfo:
        Settings(_env_file=None, billing_mode="off", stripe_api_key=live_key)
    assert [tuple(err["loc"]) for err in excinfo.value.errors()] == [("stripe_api_key",)]
    assert live_key not in str(excinfo.value)
    with pytest.raises(ValidationError):
        Settings(_env_file=None, billing_mode="off", stripe_webhook_secret="not-a-secret")
    # A good value set under off is kept, and read by nothing.
    good = "rk_" + "test_" + "1" * 24
    assert Settings(_env_file=None, billing_mode="off", stripe_api_key=good).stripe_api_key == good


def test_the_worker_has_no_billing_mode():
    assert "billing_mode" not in WorkerSettings.model_fields
    assert "billing_mode" in Settings.model_fields


def test_render_yaml_writes_the_dev_deploys_mode_as_a_plain_value():
    blueprint = yaml.safe_load((REPO_ROOT / "render.yaml").read_text(encoding="utf-8"))
    services = {service["name"]: service for service in blueprint["services"]}
    api = {var["key"]: var for var in services["covey-keep-api"]["envVars"]}
    assert api["BILLING_MODE"] == {"key": "BILLING_MODE", "value": "stripe"}
    worker = [var["key"] for var in services["covey-keep-worker"]["envVars"]]
    assert "BILLING_MODE" not in worker


# --- the routes under off ---------------------------------------------------------------


async def test_under_off_the_four_billing_routes_answer_the_unknown_paths_404_before_anything_else(
    client, capsys, billing_off
):
    unknown = await client.get("/no-such-path-anywhere")
    assert unknown.status_code == 404
    headers = await _signed_in_headers(client, capsys, "plans@example.com")
    for method, path in ROUTES:
        for with_headers in ({}, headers):
            response = await client.request(
                method, path, headers=with_headers, json={"plan": "photos_100k"} if method == "POST" else None
            )
            assert response.status_code == 404, (method, path, response.text)
            assert response.content == unknown.content, (method, path)


async def test_under_stripe_the_routes_still_answer(client, capsys):
    headers = await _signed_in_headers(client, capsys, "plans@example.com")
    assert (await client.get("/billing", headers=headers)).status_code == 200
    assert (await client.get("/billing")).status_code == 401


async def test_auth_me_says_whether_plans_are_offered(client, capsys, monkeypatch):
    headers = await _signed_in_headers(client, capsys, "plans@example.com")
    body = (await client.get("/auth/me", headers=headers)).json()
    assert body["plans_offered"] is True
    monkeypatch.setattr(live_settings, "billing_mode", "off")
    body = (await client.get("/auth/me", headers=headers)).json()
    assert body["plans_offered"] is False
    # terms_current since CK-112, the field the terms screen hangs on;
    # alerts_offered since CK-119, what the alerts' screens hang on.
    assert set(body) == {
        "id",
        "display_name",
        "email",
        "timezone",
        "account_id",
        "plans_offered",
        "terms_current",
        "alerts_offered",
    }


async def test_under_off_a_deletion_completes_with_no_stripe_value_and_no_stripe_call(
    client, capsys, billing_off
):
    headers = await _signed_in_headers(client, capsys, "leaving@example.com")
    response = await delete_account(client, headers)
    assert response.status_code == 204, response.text
    assert (await client.get("/auth/me", headers=headers)).status_code == 401

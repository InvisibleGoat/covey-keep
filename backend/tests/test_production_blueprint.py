"""CK-113 — the production blueprint (THE DESIGN A and B; Steven's answers of
2026-12-10, Q1 (a) and Q2 (a)).

Production is built by its OWN Render Blueprint, linked to `main`, reading
`render.production.yaml` at the repo root; the dev deploy keeps `render.yaml`
on `develop`. Render warns that no resource may belong to two Blueprints, so
production's three resources carry names of their own. A production setting
then changes only when it reaches `main`, after a phase is verified.

What this file pins, each a rule `render.yaml`'s comments state, restated for
production, or a value Steven decided:

- every production service on `main`, deploying on push;
- no resource named in both files, and every `fromDatabase` naming its own
  file's database;
- the API alone runs `alembic upgrade head` before a deploy; the worker never
  does (two migrations racing one database);
- no `R2_WORKER_*` on the API (read-write on both buckets, the combination the
  split prevents) and no `STRIPE_*` anywhere in the production file;
- `BILLING_MODE` exactly `off` (row 9: plans hidden on production);
- `ALLOWED_ORIGINS` exactly `APP_BASE_URL`, `WEBAUTHN_ORIGIN` equal to it, and
  `WEBAUTHN_RP_ID` the origin's host or a domain that host ends with
  (`coveykeep.com`, Q2 (a): a passkey is bound to it for good);
- every setting `Settings` and `WorkerSettings` require present on its
  service, and the two classes actually BOOTING from the file's values, a
  placeholder of the right shape standing in for every slot;
- the worker's application variables exactly its seven, `SWEEP_ENABLED` and
  the alerts' three (CK-119), and the backup bucket on the worker alone, in
  both files;
- alerts on, in both files, every key a slot and never a value, and the private
  one on the worker alone;
- no dev host in the production file's values, and no `coveykeep.com` address
  in the dev file's URLs, whose `ALLOWED_ORIGINS` is the `develop--` address
  alone since this phase (THE DESIGN C).

The file is read as data, never imported or executed; no Render call is made.
"""

from urllib.parse import urlsplit

import pytest
import yaml

from app.config import BACKEND_DIR, Settings, WorkerSettings
from app.services.push import new_pair

REPO_ROOT = BACKEND_DIR.parent
DEV_FILE = REPO_ROOT / "render.yaml"
PROD_FILE = REPO_ROOT / "render.production.yaml"

PROD_API = "covey-keep-api-prod"
PROD_WORKER = "covey-keep-worker-prod"
PROD_DB = "covey-keep-db-prod"

APP = "https://app.coveykeep.com"
API = "https://api.coveykeep.com"
RP_ID = "coveykeep.com"

# The worker's seven (WorkerSettings' required fields; the backup bucket's
# name the seventh since CK-114) and its one switch.
WORKER_SEVEN = frozenset(
    {
        "DATABASE_URL",
        "R2_ENDPOINT_URL",
        "R2_BUCKET_QUARANTINE",
        "R2_BUCKET_PUBLISHED",
        "R2_BUCKET_BACKUP",
        "R2_WORKER_ACCESS_KEY_ID",
        "R2_WORKER_SECRET_ACCESS_KEY",
    }
)
# The alerts' three, required while they are on (CK-119).
ALERTS = frozenset({"ALERTS_MODE", "ALERTS_PUBLIC_KEY", "ALERTS_PRIVATE_KEY"})
PUBLIC_KEY, PRIVATE_KEY = new_pair()

# The slots a person types into Render. Every other variable is a value the
# file writes, the database's connection string, or one Render generates.
API_SLOTS = frozenset(
    {
        "EMAIL_API_KEY",
        "R2_ENDPOINT_URL",
        "R2_UPLOAD_ACCESS_KEY_ID",
        "R2_UPLOAD_SECRET_ACCESS_KEY",
        "R2_SERVE_ACCESS_KEY_ID",
        "R2_SERVE_SECRET_ACCESS_KEY",
        "ALERTS_PUBLIC_KEY",
    }
)
WORKER_SLOTS = frozenset(
    {
        "R2_ENDPOINT_URL",
        "R2_WORKER_ACCESS_KEY_ID",
        "R2_WORKER_SECRET_ACCESS_KEY",
        "ALERTS_PUBLIC_KEY",
        "ALERTS_PRIVATE_KEY",
    }
)

# The variables whose values are addresses, on either file.
URL_KEYS = ("ALLOWED_ORIGINS", "APP_BASE_URL", "API_BASE_URL", "WEBAUTHN_RP_ID", "WEBAUTHN_ORIGIN")


def _load(path):
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def _services(blueprint):
    return {service["name"]: service for service in blueprint["services"]}


def _env(service):
    return {var["key"]: var for var in service["envVars"]}


def _value(service, key):
    return _env(service)[key]["value"]


def _strings(node):
    """Every string value in a parsed blueprint, keys and comments aside."""
    if isinstance(node, dict):
        for value in node.values():
            yield from _strings(value)
    elif isinstance(node, list):
        for item in node:
            yield from _strings(item)
    elif isinstance(node, str):
        yield node


@pytest.fixture(scope="module")
def prod():
    return _load(PROD_FILE)


@pytest.fixture(scope="module")
def dev():
    return _load(DEV_FILE)


# --- the resources ---------------------------------------------------------------------


def test_production_has_its_own_three_resources_by_name(prod):
    services = _services(prod)
    assert set(services) == {PROD_API, PROD_WORKER}
    assert services[PROD_API]["type"] == "web"
    assert services[PROD_WORKER]["type"] == "worker"
    assert [database["name"] for database in prod["databases"]] == [PROD_DB]


def test_every_production_service_tracks_main_and_deploys_on_push(prod):
    for name, service in _services(prod).items():
        assert service["branch"] == "main", name
        assert service["autoDeploy"] is True, name


def test_no_resource_is_named_in_both_blueprints(prod, dev):
    def names(blueprint):
        return {service["name"] for service in blueprint["services"]} | {
            database["name"] for database in blueprint.get("databases", [])
        }

    assert names(prod).isdisjoint(names(dev))
    assert len(names(prod)) == 3 and len(names(dev)) == 3


def test_every_from_database_names_its_own_files_database(prod, dev):
    for blueprint, own in ((prod, PROD_DB), (dev, "covey-keep-db-dev")):
        assert [database["name"] for database in blueprint["databases"]] == [own]
        for service in blueprint["services"]:
            database_url = _env(service)["DATABASE_URL"]
            assert database_url == {
                "key": "DATABASE_URL",
                "fromDatabase": {"name": own, "property": "connectionString"},
            }, service["name"]


def test_the_database_is_postgres_16_in_ohio_on_the_plan_steven_chose(prod):
    (database,) = prod["databases"]
    assert database["region"] == "ohio"
    assert database["postgresMajorVersion"] == "16"
    assert database["plan"] == "basic-256mb"


def test_productions_database_admits_no_connection_from_outside_render(prod, dev):
    # CK-113's fix-up. An empty list is the Blueprint spec's "Only allow
    # internal connections": services in the same region still connect over
    # the internal URL, the DATABASE_URL both services are given, and the
    # Web Shell runs in the API's own instance. Left out, Render allows every
    # address holding the password. The dev database keeps the workstation
    # route, so its file names no list.
    (database,) = prod["databases"]
    assert database["ipAllowList"] == []
    (dev_database,) = dev["databases"]
    assert "ipAllowList" not in dev_database


def test_the_services_are_built_and_run_as_the_dev_deploys_are(prod, dev):
    # Production runs the code dev ran, the same way: region, runtime, root,
    # instance type, build, start (the proxy flags with it), health check and
    # Python. A difference here is a deploy that was never tested.
    pairs = ((PROD_API, "covey-keep-api"), (PROD_WORKER, "covey-keep-worker"))
    prod_services, dev_services = _services(prod), _services(dev)
    for prod_name, dev_name in pairs:
        ours, theirs = prod_services[prod_name], dev_services[dev_name]
        for field in ("runtime", "region", "plan", "rootDir", "buildCommand", "startCommand"):
            assert ours[field] == theirs[field], (prod_name, field)
        assert ours.get("healthCheckPath") == theirs.get("healthCheckPath"), prod_name
        assert _value(ours, "PYTHON_VERSION") == _value(theirs, "PYTHON_VERSION"), prod_name
    assert prod_services[PROD_API]["healthCheckPath"] == "/health"
    assert "healthCheckPath" not in prod_services[PROD_WORKER]


# --- the migration ---------------------------------------------------------------------


def test_the_api_alone_migrates_and_the_worker_never_does(prod):
    services = _services(prod)
    assert services[PROD_API]["preDeployCommand"] == "alembic upgrade head"
    assert "preDeployCommand" not in services[PROD_WORKER]


# --- the credentials -------------------------------------------------------------------


def test_the_worker_credential_is_never_on_the_api(prod):
    api = _env(_services(prod)[PROD_API])
    assert not [key for key in api if key.startswith("R2_WORKER_")]


def test_no_stripe_variable_anywhere_in_the_production_file(prod):
    for service in prod["services"]:
        assert not [key for key in _env(service) if key.startswith("STRIPE_")], service["name"]


def test_plans_are_hidden_on_production(prod):
    api = _env(_services(prod)[PROD_API])
    assert api["BILLING_MODE"] == {"key": "BILLING_MODE", "value": "off"}
    worker = _env(_services(prod)[PROD_WORKER])
    assert "BILLING_MODE" not in worker


def test_the_slots_a_person_types_are_exactly_these(prod):
    # A `sync: false` slot is typed into Render by Steven and never written
    # in a file; nothing else is a slot. The runbook names these and only
    # these, each against its service (CK-113 STEP 5 checks it).
    services = _services(prod)
    for name, expected in ((PROD_API, API_SLOTS), (PROD_WORKER, WORKER_SLOTS)):
        env = _env(services[name])
        slots = {key for key, var in env.items() if var.get("sync") is False}
        assert slots == expected, name
        for key in slots:
            assert set(env[key]) == {"key", "sync"}, (name, key)


def test_the_session_secret_is_generated_by_render_and_never_typed(prod):
    api = _env(_services(prod)[PROD_API])
    assert api["SESSION_SECRET"] == {"key": "SESSION_SECRET", "generateValue": True}
    assert "SESSION_SECRET" not in _env(_services(prod)[PROD_WORKER])


def test_the_backup_bucket_is_each_workers_alone_and_productions_its_own(prod, dev):
    # CK-114, THE DESIGN A and H: each deploy's worker names its backup
    # bucket as a plain value, and NO API names it — not its name, not a key
    # (the API never sees the backup bucket), in either file.
    for blueprint, worker_name, api_name, bucket in (
        (prod, PROD_WORKER, PROD_API, "coveykeep-prod-backup"),
        (dev, "covey-keep-worker", "covey-keep-api", "coveykeep-dev-backup"),
    ):
        services = _services(blueprint)
        assert _env(services[worker_name])["R2_BUCKET_BACKUP"] == {"key": "R2_BUCKET_BACKUP", "value": bucket}
        api = _env(services[api_name])
        assert not [key for key in api if "BACKUP" in key], api_name
        assert not [value for value in _strings(services[api_name]) if "backup" in value.lower()], api_name


def test_alerts_are_on_and_the_private_key_is_the_workers_alone(prod, dev):
    """Both files: the mode written, `on` the string and not YAML's boolean,
    each key a slot, and the private half named nowhere on an API."""
    for blueprint, api_name, worker_name in (
        (prod, PROD_API, PROD_WORKER),
        (dev, "covey-keep-api", "covey-keep-worker"),
    ):
        services = _services(blueprint)
        api, worker = _env(services[api_name]), _env(services[worker_name])
        for env in (api, worker):
            assert env["ALERTS_MODE"] == {"key": "ALERTS_MODE", "value": "on"}
            assert env["ALERTS_PUBLIC_KEY"] == {"key": "ALERTS_PUBLIC_KEY", "sync": False}
        assert worker["ALERTS_PRIVATE_KEY"] == {"key": "ALERTS_PRIVATE_KEY", "sync": False}
        assert {key for key in api if key.startswith("ALERTS")} == ALERTS - {"ALERTS_PRIVATE_KEY"}


def test_productions_buckets_are_its_own_and_both_services_name_the_same(prod, dev):
    services = _services(prod)
    for name in (PROD_API, PROD_WORKER):
        assert _value(services[name], "R2_BUCKET_QUARANTINE") == "coveykeep-prod-quarantine", name
        assert _value(services[name], "R2_BUCKET_PUBLISHED") == "coveykeep-prod", name
    dev_api = _services(dev)["covey-keep-api"]
    assert _value(dev_api, "R2_BUCKET_QUARANTINE") != "coveykeep-prod-quarantine"
    assert _value(dev_api, "R2_BUCKET_PUBLISHED") != "coveykeep-prod"


# --- the addresses ---------------------------------------------------------------------


def test_the_addresses_are_the_production_domains(prod):
    api = _services(prod)[PROD_API]
    assert _value(api, "APP_BASE_URL") == APP
    assert _value(api, "API_BASE_URL") == API


def test_the_allowed_origin_and_the_passkey_origin_are_the_app_exactly(prod):
    api = _services(prod)[PROD_API]
    app = _value(api, "APP_BASE_URL")
    assert _value(api, "ALLOWED_ORIGINS") == app
    assert _value(api, "WEBAUTHN_ORIGIN") == app
    # An origin: a scheme and a host, no path, no trailing slash, no list.
    parts = urlsplit(app)
    assert parts.scheme == "https" and parts.netloc and not parts.path and "," not in app


def test_the_passkey_domain_is_the_origins_host_or_a_domain_it_ends_with(prod):
    api = _services(prod)[PROD_API]
    rp_id = _value(api, "WEBAUTHN_RP_ID")
    host = urlsplit(_value(api, "WEBAUTHN_ORIGIN")).hostname
    assert host == rp_id or host.endswith("." + rp_id)
    # Q2 (a): the domain itself, so a passkey made at app. keeps working if
    # the app moves to another coveykeep.com address.
    assert rp_id == RP_ID


def test_email_goes_through_the_provider_from_the_verified_sender(prod):
    api = _env(_services(prod)[PROD_API])
    assert api["EMAIL_MODE"] == {"key": "EMAIL_MODE", "value": "provider"}
    assert api["EMAIL_FROM"] == {"key": "EMAIL_FROM", "value": "hello@coveykeep.com"}
    assert api["EMAIL_API_KEY"] == {"key": "EMAIL_API_KEY", "sync": False}
    assert not [key for key in _env(_services(prod)[PROD_WORKER]) if key.startswith("EMAIL_")]


def test_no_dev_host_in_the_production_files_values(prod):
    for value in _strings(prod):
        assert "onrender.com" not in value, value
        assert "netlify.app" not in value, value
        assert "covey-keep-db-dev" not in value, value


def test_the_dev_files_addresses_are_the_dev_deploys_alone(dev):
    api = _services(dev)["covey-keep-api"]
    for key in URL_KEYS:
        assert "coveykeep.com" not in _value(api, key), key
    # THE DESIGN C: once `main` carries this phase, covey-keep.netlify.app
    # serves production's bundle, which talks to production's API.
    assert _value(api, "ALLOWED_ORIGINS") == "https://develop--covey-keep.netlify.app"


# --- the settings classes, from the file ----------------------------------------------


def _declared_as_something(var):
    return (
        "value" in var
        or "fromDatabase" in var
        or var.get("sync") is False
        or var.get("generateValue") is True
    )


def test_every_setting_the_api_requires_is_declared(prod):
    api = _env(_services(prod)[PROD_API])
    required = {name.upper() for name, field in Settings.model_fields.items() if field.is_required()}
    # Required by the mode the file writes: provider mode needs both (CK-100).
    required |= {"EMAIL_API_KEY", "EMAIL_FROM"}
    assert required <= set(api)
    for key in required:
        assert _declared_as_something(api[key]), key


def test_every_setting_the_worker_requires_is_declared_and_nothing_else(prod):
    worker = _env(_services(prod)[PROD_WORKER])
    required = {name.upper() for name, field in WorkerSettings.model_fields.items() if field.is_required()}
    assert required == WORKER_SEVEN
    assert set(worker) - {"PYTHON_VERSION"} == WORKER_SEVEN | {"SWEEP_ENABLED"} | ALERTS
    for key in WORKER_SEVEN | ALERTS:
        assert _declared_as_something(worker[key]), key
    assert worker["SWEEP_ENABLED"] == {"key": "SWEEP_ENABLED", "value": "true"}


def _placeholder(key, var):
    """What Render would hand the process for a variable the file does not
    write: a value of the shape the boot checks require, never a real one."""
    if "value" in var:
        return var["value"]
    if "fromDatabase" in var:
        return "postgresql://placeholder:placeholder@placeholder.invalid/placeholder"
    if key in ("ALERTS_PUBLIC_KEY", "ALERTS_PRIVATE_KEY"):
        return PUBLIC_KEY if key == "ALERTS_PUBLIC_KEY" else PRIVATE_KEY
    if key.endswith("_ACCESS_KEY_ID"):
        return "0" * 32
    if key == "R2_ENDPOINT_URL":
        return "https://r2.invalid"
    return "placeholder-never-deployed"


def _boot_environment(monkeypatch, service, settings_class):
    # Clear every variable either class reads, so nothing the suite's
    # conftest set can stand in for one the file forgot.
    for cls in (Settings, WorkerSettings):
        for name in cls.model_fields:
            monkeypatch.delenv(name.upper(), raising=False)
    for key, var in _env(service).items():
        if key != "PYTHON_VERSION":
            monkeypatch.setenv(key, _placeholder(key, var))
    return settings_class(_env_file=None)


def test_the_api_boots_from_the_production_files_values(prod, monkeypatch):
    built = _boot_environment(monkeypatch, _services(prod)[PROD_API], Settings)
    assert built.billing_mode == "off" and built.plans_offered is False
    assert built.email_mode == "provider"
    assert built.allowed_origins_list == [APP]
    assert (built.r2_bucket_quarantine, built.r2_bucket_published) == ("coveykeep-prod-quarantine", "coveykeep-prod")
    assert built.stripe_api_key is None
    assert built.alerts_offered is True and not hasattr(built, "alerts_private_key")


def test_the_worker_boots_from_the_production_files_values(prod, monkeypatch):
    built = _boot_environment(monkeypatch, _services(prod)[PROD_WORKER], WorkerSettings)
    assert built.sweep_enabled is True
    assert (built.r2_bucket_quarantine, built.r2_bucket_published) == ("coveykeep-prod-quarantine", "coveykeep-prod")
    assert built.r2_bucket_backup == "coveykeep-prod-backup"
    assert built.alerts_mode == "on" and built.alerts_private_key.get_secret_value() == PRIVATE_KEY


@pytest.mark.parametrize("missing", sorted(ALERTS - {"ALERTS_MODE"}))
def test_neither_service_boots_with_alerts_on_and_a_key_left_out(prod, monkeypatch, missing):
    """What a push made before the keys are typed meets: the field named, and
    nothing of any key said."""
    for name, settings_class in ((PROD_API, Settings), (PROD_WORKER, WorkerSettings)):
        service = _services(prod)[name]
        if missing not in _env(service):
            continue
        service = {**service, "envVars": [var for var in service["envVars"] if var["key"] != missing]}
        with pytest.raises(ValueError, match=missing) as refused:
            _boot_environment(monkeypatch, service, settings_class)
        assert PRIVATE_KEY not in str(refused.value) and PUBLIC_KEY not in str(refused.value)

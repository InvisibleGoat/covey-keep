"""Test bootstrap.

The environment is configured BEFORE anything imports app.config — Settings()
reads the environment at import time, and real env vars outrank backend/.env
values, so the suite never touches the dev database or needs a real .env.

The test database is dropped and recreated every run, then brought to Alembic
head — tests exercise the real migration-owned schema (0002 included), never a
create_all() shortcut.
"""

import asyncio
import os
import urllib.parse
from pathlib import Path

TEST_DATABASE_URL = os.environ.get(
    "TEST_DATABASE_URL",
    "postgresql+asyncpg://covey:covey@localhost:5434/covey_keep_test",
)
if "render.com" in TEST_DATABASE_URL:
    raise RuntimeError("Tests must never target a deployed database.")

os.environ["DATABASE_URL"] = TEST_DATABASE_URL
os.environ["SESSION_SECRET"] = "test-session-secret-never-deployed"
os.environ["APP_BASE_URL"] = "http://localhost:5173"
os.environ["API_BASE_URL"] = "http://testserver"
os.environ["EMAIL_MODE"] = "console"
# R2 (CK-33): required settings, so the suite supplies them — placeholders on
# a reserved TLD, so nothing here can ever reach a real endpoint. Presigning
# needs no network; no test performs an object operation against these.
os.environ["R2_ENDPOINT_URL"] = "https://r2.invalid"
os.environ["R2_BUCKET_QUARANTINE"] = "test-quarantine"
os.environ["R2_BUCKET_PUBLISHED"] = "test-published"
# The two access key ids are 32 hexadecimal characters since CK-61 — the
# shape config.py checks at boot — and still fakes: never minted, never
# deployed, and unusable against the reserved TLD above. The secrets keep an
# arbitrary shape on purpose: their format is unmeasured and unchecked.
os.environ["R2_UPLOAD_ACCESS_KEY_ID"] = "7e57ab10ad0000000000000000000001"
os.environ["R2_UPLOAD_SECRET_ACCESS_KEY"] = "test-upload-secret-never-deployed"
os.environ["R2_SERVE_ACCESS_KEY_ID"] = "7e575e47e00000000000000000000002"
os.environ["R2_SERVE_SECRET_ACCESS_KEY"] = "test-serve-secret-never-deployed"
# Stripe (CK-73): four required settings, so the suite supplies them — fakes
# in the shapes config.py checks at boot (a `rk_test_` key, a `whsec_`
# secret), never minted, never deployed; no test reaches the network, and
# the SDK is stubbed at services/billing.py's functions.
os.environ["STRIPE_API_KEY"] = "rk_test_00000000000000000000000000000000never_deployed"
os.environ["STRIPE_WEBHOOK_SECRET"] = "whsec_test_never_deployed_000000000000000000000000"
os.environ["STRIPE_PRICE_LOOKUP_100K"] = "ck_photos_100k_monthly"
os.environ["STRIPE_PRICE_LOOKUP_300K"] = "ck_photos_300k_monthly"

import asyncpg  # noqa: E402
import pytest  # noqa: E402
from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from httpx import ASGITransport, AsyncClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app.db import async_session_factory  # noqa: E402
from app.main import app  # noqa: E402

BACKEND_DIR = Path(__file__).resolve().parent.parent


async def _recreate_test_db() -> None:
    parts = urllib.parse.urlsplit(TEST_DATABASE_URL)
    db_name = parts.path.lstrip("/")
    admin = await asyncpg.connect(
        user=parts.username,
        password=parts.password,
        host=parts.hostname,
        port=parts.port,
        database="postgres",
    )
    try:
        await admin.execute(f'DROP DATABASE IF EXISTS "{db_name}" WITH (FORCE)')
        await admin.execute(f'CREATE DATABASE "{db_name}"')
    finally:
        await admin.close()


@pytest.fixture(scope="session", autouse=True)
def migrated_test_db():
    asyncio.run(_recreate_test_db())
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    # Alembic's async env.py calls asyncio.run itself — this fixture stays sync.
    command.upgrade(cfg, "head")
    yield


@pytest.fixture(autouse=True)
async def clean_tables(migrated_test_db):
    # Per-test isolation matters here: the rate limit counts magic_link_tokens
    # rows over a 15-minute window, so leftovers would trip it across tests.
    # Since CK-16 the truncate includes `accounts`: gathering CRUD creates
    # accounts-anchored rows (gatherings, occurrences; the old kept relation
    # too, until 0023 dropped it) that a people-only
    # truncate leaves behind — CASCADE from accounts takes the whole keeper
    # spine with it. (Seed rows — the capability profile, the role ladder —
    # reference neither table and survive, as they must.)
    async with async_session_factory() as db:
        # Since CK-111 the first account's invitations too: one left behind
        # would admit its address in a later test.
        await db.execute(
            text("TRUNCATE magic_link_tokens, account_invitations, people, accounts CASCADE")
        )
        await db.commit()
    yield


@pytest.fixture
async def client():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as c:
        yield c


@pytest.fixture
def db_session_factory():
    return async_session_factory

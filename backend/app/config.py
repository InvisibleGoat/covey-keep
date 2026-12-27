"""Settings — two classes, two services, and they diverge on purpose (CK-35).

`Settings` is the WEB service's: what uvicorn, every router, alembic's
env.py and the two scripts read. `WorkerSettings` is the INGEST WORKER's:
DATABASE_URL, the R2 endpoint, the three bucket names (the backup bucket's
the third since CK-114), and the worker credential — seven values, and
exactly seven, plus since CK-59 one optional boolean, the bin sweep's switch
(media pipeline record §8, §11.1), and since CK-119 the alerts' three (below).
Neither class has a field for the other's credential. That is the structural
half of "neither service holds the other's powers": the worker cannot reach
R2_UPLOAD_* or R2_SERVE_* even if they sit in its environment, because
nothing in its process reads them; the web service cannot reach R2_WORKER_*
for the same reason. A credential with read-write on both buckets can read
quarantine AND serve published — the exact combination the two-bucket split
exists to prevent — and the verifier script would not catch it landing in
the wrong service, because it tests the credentials it is given, not which
service holds them. Pinned by test on the field lists themselves.

The web settings singleton is constructed LAZILY (a module-level
__getattr__, PEP 562), and that is the one thing CK-35 changed in the web
path. The worker imports this module for WorkerSettings; an eager
`settings = Settings()` at module level would have required the worker to
carry SESSION_SECRET and both web credentials just to import the class it
actually uses — the split would have been decorative. Nothing about WHEN the
web service fails has changed: every web consumer does
`from app.config import settings` at its own import, so the construction
still happens at boot, and a missing required value still crashes uvicorn
and alembic before anything serves (the session_secret precedent; CK-33's
RE_ENDPOINT_URL catch ran through exactly this path). Only the worker no
longer fails with it.

THE STRIPE FOUR (CK-73; paid-tiers record §10) are the WEB service's and the
web service's alone: `WorkerSettings` gains no field for any of them — billing
is the API's, the worker processes photographs — and the field-list pin that
keeps the two classes apart holds over them too. `stripe_api_key` is
shape-checked at boot to be a TEST-mode RESTRICTED key (`rk_test_`): a
full-access `sk_` key is refused so that least privilege is structural rather
than a habit, and a live key is refused until the live cutover relaxes the
check on the production service alone (record §13).

BILLING_MODE (CK-111; record §10 as amended, Steven's ruling of 2026-12-03)
gates them: exactly `stripe` or `off`, `stripe` by default. Under `stripe`
the four are required exactly as before, each missing one refusing to boot by
its name — the CK-33 rule, now with the mode beside it. Under `off` they are
optional and nothing reads them: the Billing router answers 404 and offers no
plan (api/billing.py). A value that IS set is shape-checked in either mode, so
a live key boots nowhere. The default is `stripe` so the dev deploy, a local
run and the suite change nothing, and a production blueprint that forgets
`off` refuses to boot naming the first Stripe setting it lacks — it never puts
a payment screen in front of the family by accident.

ALERTS_MODE (CK-119; the alerts record §6) is on BOTH classes: exactly `off` or
`on`, `off` by default, so a local run, the suite and a blueprint that forgets
it alert nobody. A deploy's own key pair signs what it sends. The PUBLIC half,
ALERTS_PUBLIC_KEY, goes to both services, because a browser is given it as it
turns alerts on and a service is told it as an alert is sent. The PRIVATE half,
ALERTS_PRIVATE_KEY, is the WORKER's alone: whoever holds it can sign as
CoveyKeep to every device that asked for alerts, and the API never sends one,
so `Settings` has no field for it (pinned). Under `on` each service refuses to
boot without its own, naming the variable; the worker refuses a pair that is
not one, because every alert would then be refused with nothing saying why.
"""

import re
from pathlib import Path
from typing import TYPE_CHECKING

from pydantic import Field, SecretStr, ValidationInfo, field_validator
from pydantic_core import PydanticCustomError
from pydantic_settings import BaseSettings, SettingsConfigDict

# Anchor the env file to backend/.env so imports work regardless of cwd
# (uvicorn and alembic are both documented to run from backend/, but don't rely on it).
BACKEND_DIR = Path(__file__).resolve().parent.parent

# An R2 access key id is exactly 32 hexadecimal characters (CK-61). The rule
# is the SHAPE and nothing more: no stripping (a stray space from a dashboard
# paste IS a mistyped value, and saying so at boot is the point), and either
# case (nothing has measured that R2 mints lowercase only, and a rule that
# rejected a valid credential would be worse than the defect it exists for).
_R2_ACCESS_KEY_ID = re.compile(r"[0-9a-fA-F]{32}")


def _r2_access_key_id_shape(value: str) -> str:
    """32 hexadecimal characters, or a ValueError that names the shape and
    the length — never the characters. CK-61's other half; one function for
    all three access key ids (both classes' validators call it).

    WHY AT BOOT. This module's own rule: a value fails in front of whoever
    deployed rather than at the first claim. Check (gv)'s first run
    (2026-09-25) is what a wrong-LENGTH key id does otherwise. R2
    length-validates before it authenticates, so the request is refused as
    MALFORMED — `InvalidArgument` / 400 — which is correctly NOT a
    credential-rejection code; the worker classifies it transient, and
    every queued photograph dead-letters at attempt 3, verbatim the outcome
    CK-35's third class was written to prevent. Two halves, and neither
    substitutes for the other: `ingest._is_credential_rejected` catches a
    well-formed WRONG credential (401/403 — the store answered the
    credential), this catches a MALFORMED one before the worker ever asks,
    and '400' must never be admitted to the classifier to cover this case
    — a 400 is a bad request, not a credential fact, and a classifier that
    read it as the worker's configuration would release genuinely bad
    requests forever.

    ALL THREE IDS, not the worker's alone: the upload and serve credentials
    mint presigned URLs, so a malformed one there fails a person's upload
    rather than the queue — a different blast radius, and no less worth
    catching at boot.

    THE SECRET ACCESS KEYS ARE DELIBERATELY NOT SHAPE-CHECKED. Nothing here
    has measured their format, and a guessed constraint that rejected a
    valid credential would be worse than the defect. (gv)'s fingerprint
    measured the worker's KEY ID at length 32, and R2's documented shape
    for the id is 32 hex; the secret is a different object with no
    measurement behind it. Pinned by test: a secret of any shape constructs.

    The message says the length and never the value: hide_input_in_errors
    keeps the input dict out of the rendered error, and this keeps the
    characters out of the message that renders beside it."""
    if _R2_ACCESS_KEY_ID.fullmatch(value) is not None:
        return value
    if len(value) != 32:
        raise ValueError(
            "an R2 access key id is exactly 32 hexadecimal characters; "
            f"this value has {len(value)}"
        )
    raise ValueError(
        "an R2 access key id is exactly 32 hexadecimal characters; "
        "this value has 32, but not all of them are hexadecimal"
    )


# The R2 endpoint (CK-113.1): exactly `https://`, a host name, and one `/` or
# none. The host name is botocore's own: labels of 1 to 63 ASCII letters,
# digits and hyphens, joined by single dots, none starting or ending with a
# hyphen, the whole 255 at most (botocore.utils.is_valid_endpoint_url, read on
# 1.43.89). A pattern of its own, so this module imports no botocore. NEVER
# LOOSER THAN BOTOCORE'S: every value it admits, storage._client builds
# (pinned over a measured corpus and a generated set in tests/test_r2_endpoint.py,
# which also holds the Shell check that copies this pattern). Stricter where a
# value is wrong for R2 and implausible in a real one: a leading space, http,
# a port, a path, a trailing dot, an upper-case scheme. Explicit ASCII
# classes, never \d, which matches any digit in Unicode; and fullmatch, never
# match or $, which would let a trailing line break through.
_R2_ENDPOINT_SCHEME = "https://"
_R2_ENDPOINT_URL = re.compile(
    r"https://"
    r"(?=[A-Za-z0-9.-]{1,255}/?\Z)"
    r"(?:(?!-)[A-Za-z0-9-]{1,63}(?<!-)\.)*"
    r"(?!-)[A-Za-z0-9-]{1,63}(?<!-)"
    r"/?"
)
_R2_ENDPOINT_RULE = (
    "an R2 endpoint is https:// and a host name alone "
    "(letters, digits, dots and hyphens), with one / after it or none"
)


def _r2_endpoint_url_fault(value: str) -> str:
    """What is wrong with an endpoint the rule refuses, in words that carry
    its length and, where one is, the position and code point of the first
    character outside the rule, and never any of its characters. Three
    forms: it does not start with https:// (no character named, since the
    first one that differs may be the account id's); a character outside
    the rule (never part of the account id, which is hexadecimal, nor of
    R2's host name, so safe to name by its code point, which is what tells
    a person the fault is a character nobody can see); or every character
    allowed and the host name's form not."""
    length = f"this value has {len(value)} characters"
    if not value.startswith(_R2_ENDPOINT_SCHEME):
        return f"{_R2_ENDPOINT_RULE}; {length}, and it does not start with https://"
    last = len(value) - 1
    for index, char in enumerate(value):
        if index < len(_R2_ENDPOINT_SCHEME):
            continue
        if char in "-." or (char.isascii() and char.isalnum()):
            continue
        if char == "/" and index == last:
            continue
        return (
            f"{_R2_ENDPOINT_RULE}; {length}, and character {index + 1} "
            f"(U+{ord(char):04X}) is not one of them"
        )
    return (
        f"{_R2_ENDPOINT_RULE}; {length}, all of them allowed, but its host name "
        "is not one: each part between dots is 1 to 63 characters and starts and "
        "ends with a letter or digit, and the whole is 255 at most"
    )


def _r2_endpoint_url_shape(value: str) -> str:
    """The endpoint as the rule above admits it, kept exactly as given, or a
    ValueError that names the fault and never the value. CK-113.1; one
    function for both classes' validators, as _r2_access_key_id_shape is.

    WHY AT BOOT. At production's build (2026-12-17) the API's endpoint ended
    in a character nobody could see. Nothing checked it, so the API booted;
    `verify_r2_credentials.py` then stopped on botocore's `Invalid endpoint:`,
    and the value was typed again by hand. Without this check the API boots
    and fails every request that reaches storage (an upload intent, a
    confirm, a photo's URL, a download, a cover) as a 500, because
    storage.py builds a client per call; the worker builds its client at
    start and crash-loops; and both scripts that read the settings stop on
    the same ValueError. This module's rule is that such a value fails in
    front of whoever deployed, at boot, rather than at a person's first
    upload.

    NO STRIPPING, CK-61's rule: a stray character is the mistyped value, and
    saying so is the point. A value that passes reaches the client byte for
    byte.

    NEVER THE VALUE IN THE MESSAGE. botocore's own refusal prints the whole
    endpoint, and with it the Cloudflare account id, which no file in either
    repo records, into whatever log it lands in. hide_input_in_errors keeps
    the input dict out of the rendered error; this keeps the characters out
    of the message beside it (_r2_endpoint_url_fault)."""
    if _R2_ENDPOINT_URL.fullmatch(value) is not None:
        return value
    raise ValueError(_r2_endpoint_url_fault(value))


# The Stripe key shapes (CK-73; paid-tiers record §10, §13). The API's key is
# a RESTRICTED key — Checkout Sessions, Customers, Subscriptions and portal
# sessions write, Prices and Products read, and nothing else — minted in
# the SANDBOX, so it starts `rk_test_`. The prefix is the shape checked at
# boot; the rest of a key is unmeasured and deliberately unchecked.
STRIPE_API_KEY_PREFIX = "rk_test_"
STRIPE_WEBHOOK_SECRET_PREFIX = "whsec_"


def _stripe_api_key_shape(value: str) -> str:
    """A test-mode restricted key, or a ValueError that names the shape and
    never the value (the CK-61 rule, kept by the message itself as well as
    by hide_input_in_errors).

    WHY TWO REFUSALS ARE SPELLED OUT. A full-access secret key (`sk_`) is
    refused BY SHAPE so that least privilege is structural: the full key
    stays in the password manager and never reaches a server, and the day
    someone pastes it into the dashboard because "it also works" the
    service refuses to boot in front of them (record §10). A LIVE key
    (`rk_live_`) is refused until the live-mode gate is discharged — ToS
    v2, the privacy policy, the prod cutover, activation, tax (record
    §13) — and relaxing this to accept it is a deliberate code change on
    the production service alone, never a dashboard edit; a live key
    against the dev database would be live money with no terms behind it.
    The restricted key can still bill a saved card through a subscription,
    which is why it lives in the API's dashboard alone and is checked here."""
    if value.startswith(STRIPE_API_KEY_PREFIX):
        return value
    if value.startswith("sk_"):
        raise ValueError(
            "the Stripe API key must be a RESTRICTED test-mode key (rk_test_...); "
            "a full-access secret key (sk_...) is refused"
        )
    if value.startswith("rk_live_"):
        raise ValueError(
            "the Stripe API key must be a TEST-mode restricted key (rk_test_...); "
            "a live key is refused until the live cutover"
        )
    raise ValueError("the Stripe API key must start with rk_test_")


# The email mode (CK-100; THE DESIGN §3). Exactly one of the two, spelled
# exactly: a mistyped mode must refuse to boot, never fall through to one of
# them — `consoIe` (a capital I) reading as provider would send real mail from
# a deploy that meant to print it, and `Provider` reading as console would
# print a real person's link to the deploy's log.
EMAIL_MODES = ("console", "provider")

# A bare address and nothing else: no display name, no angle brackets, no
# quotes, no list, no space anywhere; one `@` with something on each side and
# a dot in the domain. The display name rides in from app/brand.py
# (services/email.py builds the `from` header), so a pasted `Name <addr>`
# would send `CoveyKeep <Name <addr>>`, which the provider refuses.
_BARE_ADDRESS = re.compile(r"""[^\s<>"',@]+@[^\s<>"',@]+\.[^\s<>"',@]+""")


def _email_from_shape(value: str) -> str:
    """A bare address, or a ValueError that names the variable and never the
    value (the CK-61 rule, kept by the message as well as by
    hide_input_in_errors)."""
    if _BARE_ADDRESS.fullmatch(value):
        return value
    raise ValueError(
        "EMAIL_FROM must be a bare address (name@domain), with no display name, "
        "angle brackets, quotes, spaces or second address"
    )


# The billing mode (CK-111; THE DESIGN A.1). Exactly one of the two, spelled
# exactly, in lower case, as EMAIL_MODE's is: a mistyped mode refuses to boot
# rather than fall through to either — `Off` read as stripe would demand the
# four values production does not hold, and `stripe ` read as off would hide
# the plans on the dev deploy with nothing said.
BILLING_MODES = ("stripe", "off")


def _stripe_value_present_in_stripe_mode(value, info: ValidationInfo, variable: str):
    """Under `stripe` a Stripe value is required, and its absence is refused
    as a MISSING field named by its variable — the type `missing`, as
    pydantic's own refusal was before CK-111, so a deploy log reads the same.
    Under `off` an absent value is None and nothing reads it. A billing mode
    that failed its own check adds no second error here."""
    if value is None and info.data.get("billing_mode") == "stripe":
        raise PydanticCustomError("missing", f"{variable} is required when BILLING_MODE is stripe")
    return value


def _stripe_webhook_secret_shape(value: str) -> str:
    """A webhook signing secret starts `whsec_`; anything else is a pasted
    wrong value, named by field and never echoed."""
    if value.startswith(STRIPE_WEBHOOK_SECRET_PREFIX):
        return value
    raise ValueError("the Stripe webhook secret must start with whsec_")


# The two alert modes (CK-119), and the only two.
ALERTS_MODES = ("off", "on")


def _alerts_mode_shape(value: str) -> str:
    if value in ALERTS_MODES:
        return value
    raise ValueError("ALERTS_MODE must be exactly off or on, in lower case")


def _alerts_public_key_shape(value: str, info: ValidationInfo) -> str:
    """Required while alerts are on, and a public key whenever it is set: 87
    characters, the uncompressed point on P-256 a browser asks for. A private
    half typed here is refused, and named as what it is not, never repeated."""
    if not value:
        if info.data.get("alerts_mode") == "on":
            raise ValueError("ALERTS_PUBLIC_KEY is required when ALERTS_MODE is on")
        return value
    # Imported here: a key's shape is services/push.py's to know, and a
    # process that alerts nobody needs none of it to read its settings.
    from app.services.push import is_public

    if not is_public(value):
        raise ValueError("ALERTS_PUBLIC_KEY is not an alerts public key: 87 characters, from scripts/make_alert_keys.py")
    return value


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
        # A missing required field fails at boot naming the field — and
        # WITHOUT echoing the input. Pydantic's default ValidationError
        # renders `input_value=<the raw dict>`, i.e. every variable that WAS
        # set, and a deploy log is where that error lands: CK-33's first
        # deploy printed 22 hex characters of a live credential's tail that
        # way (WORKING-ON-NOW 1.56.0; CK-36 rider). SecretStr would not
        # help — it masks a field's repr after validation, while input_value
        # is the dict before it. Pinned by test on both classes.
        hide_input_in_errors=True,
    )

    database_url: str

    # Comma-separated origin list; kept as a plain string so the env var needs
    # no JSON quoting. Default covers the Vite dev server; render.yaml overrides.
    allowed_origins: str = "http://localhost:5173"

    # Session-JWT signing key. Required with no default, deliberately — a signing
    # key with a fallback is worse than a crash. Render holds the value in the
    # dashboard (sync: false in render.yaml only declares the slot).
    session_secret: str

    # Link bases: the frontend origin (CK-6 redirects magic links into it) and
    # this API's own public origin (what /auth/request-link mints links against).
    app_base_url: str
    api_base_url: str

    # WebAuthn Relying Party identity (CK-10). rp_id is the BARE DOMAIN a
    # passkey is cryptographically bound to; origin is the full origin the
    # browser reports during the ceremony. A passkey does not survive an rp_id
    # change, so each deploy's passkeys are bound to its own: the dev deploy's
    # to its develop--covey-keep.netlify.app address (render.yaml), production's
    # to coveykeep.com (render.production.yaml, CK-113), on its final domain
    # from its first day, so no passkey made there needs re-enrolling.
    # Defaults cover local dev; each blueprint overrides both.
    webauthn_rp_id: str = "localhost"
    webauthn_origin: str = "http://localhost:5173"

    # Email delivery mode: "console" prints the full message to the service
    # logs; "provider" sends through Resend. Exactly one of the two, checked at
    # boot (CK-100; the validators below). Console is the default, so a local
    # run and the suite print; the deploy is provider since CK-100's switch,
    # ONE COMMIT setting render.yaml's EMAIL_MODE — a commit, because a
    # Blueprint sync can put a dashboard value back to the file's. Its
    # rollback is that line set back to console.
    email_mode: str = "console"
    # Provider-mode values: REQUIRED in provider mode and refused at boot
    # without them, naming the variable (CK-100); empty is meaningful in
    # console mode alone. The key is a `sync: false` slot in render.yaml, set
    # in covey-keep-api's dashboard; it takes NO shape check, because Resend's
    # documentation states no fixed prefix (CK-100 measured it). The sender is
    # a plain value in render.yaml and must be a bare address whenever it is
    # set. validate_default, so an absent value is checked against the mode.
    email_api_key: str = Field(default="", validate_default=True)
    email_from: str = Field(default="", validate_default=True)

    # Cloudflare R2 (CK-33): the endpoint, the two buckets, and the two
    # web-service credentials (media pipeline record §11). ALL SEVEN REQUIRED,
    # no defaults — decided, not accidental. email_api_key may default to ""
    # because email_mode gives the empty value a meaning (console mode);
    # nothing gates media, so an empty R2 value can only mean "misconfigured",
    # and the only choice is WHERE that surfaces: at boot, in front of whoever
    # deployed, or at the first upload intent, in front of a relative holding
    # a phone. The session_secret precedent — fail at boot — wins, and it buys
    # a check for free: a green deploy with these required proves the
    # dashboard values are actually present (render.yaml declares the slots;
    # it never populates them). The bucket names get no default either: a
    # default naming the dev buckets is exactly the value a prod service
    # would silently inherit. Local dev copies the seven from .env.example —
    # real values only when exercising presigning (reuse the dashboard's two
    # tokens; never mint a third); placeholders boot fine for everything else.
    # The worker credential (both buckets) is NOT here and must never be:
    # it belongs to the worker service's own environment (CK-35).
    # The endpoint is shape-checked at boot since CK-113.1 (https:// and a
    # host name; the validator below), the fault named, never the value.
    r2_endpoint_url: str
    r2_bucket_quarantine: str
    r2_bucket_published: str
    # The two access key ids are shape-checked at boot since CK-61 (32 hex;
    # the validator below); the two secrets are not, deliberately.
    r2_upload_access_key_id: str
    r2_upload_secret_access_key: str
    r2_serve_access_key_id: str
    r2_serve_secret_access_key: str

    # The billing mode (CK-111): `stripe` offers the plans and requires the
    # four values below; `off` offers none, needs none, and the Billing
    # router answers 404. Exactly one of the two, checked at boot (the
    # validator below). Declared BEFORE the four, so their validators read it.
    # render.yaml writes the dev deploy's `stripe` as a plain value, as
    # EMAIL_MODE's is; the cutover's production blueprint writes `off`.
    billing_mode: str = "stripe"

    # Stripe (CK-73; paid-tiers record §10): the RESTRICTED sandbox key, the
    # webhook endpoint's signing secret, and the two prices' LOOKUP KEYS
    # (record §3 — a plan is found by its lookup key, never a price id,
    # because the id differs between the sandbox and live mode). REQUIRED
    # UNDER BILLING_MODE=stripe, each missing one refusing to boot by its
    # variable — the CK-33 rule: an empty value can only mean misconfigured,
    # and it fails at boot in front of whoever deployed rather than at a
    # person's first Checkout click. Under `off` (CK-111) they are optional,
    # None when absent, and nothing reads them. All four are `sync: false`
    # slots in render.yaml, set in covey-keep-api's dashboard BEFORE the push
    # that declares them (the SESSION_SECRET / R2 ordering), and NEVER on the
    # worker, which has no field for any of them. The key and the secret are
    # shape-checked at boot whenever they are set, in either mode (the
    # validators below); the lookup keys are plain strings. validate_default,
    # so an absent value is checked against the mode.
    stripe_api_key: str | None = Field(default=None, validate_default=True)
    stripe_webhook_secret: str | None = Field(default=None, validate_default=True)
    stripe_price_lookup_100k: str | None = Field(default=None, validate_default=True)
    stripe_price_lookup_300k: str | None = Field(default=None, validate_default=True)

    # Alerts (CK-119): `on` serves the alert routes and needs the public key;
    # `off`, the default, answers them as an unknown path and offers nothing.
    # Declared before the key, whose validator reads it. The private half has
    # NO FIELD HERE and must never have one: it is the worker's alone.
    alerts_mode: str = "off"
    alerts_public_key: str = Field(default="", validate_default=True)

    @field_validator("database_url")
    @classmethod
    def _force_asyncpg_scheme(cls, value: str) -> str:
        # Render's fromDatabase connection strings use the bare postgresql://
        # scheme, which SQLAlchemy would resolve to psycopg2; this app only
        # ships asyncpg.
        for prefix in ("postgresql://", "postgres://"):
            if value.startswith(prefix):
                return "postgresql+asyncpg://" + value.removeprefix(prefix)
        return value

    @field_validator("email_mode")
    @classmethod
    def _email_mode_is_exactly_console_or_provider(cls, value: str) -> str:
        if value in EMAIL_MODES:
            return value
        raise ValueError("EMAIL_MODE must be exactly console or provider, in lower case")

    @field_validator("email_api_key")
    @classmethod
    def _email_api_key_present_in_provider_mode(cls, value: str, info: ValidationInfo) -> str:
        # email_mode is declared first, so it is in info.data whenever it was
        # valid; a mode that failed its own check adds no second error here.
        if info.data.get("email_mode") == "provider" and not value:
            raise ValueError("EMAIL_API_KEY is required when EMAIL_MODE is provider")
        return value

    @field_validator("email_from")
    @classmethod
    def _email_from_present_in_provider_mode_and_bare(
        cls, value: str, info: ValidationInfo
    ) -> str:
        if not value:
            if info.data.get("email_mode") == "provider":
                raise ValueError("EMAIL_FROM is required when EMAIL_MODE is provider")
            return value
        return _email_from_shape(value)

    @field_validator("r2_endpoint_url")
    @classmethod
    def _r2_endpoint_url_is_https_and_a_host(cls, value: str) -> str:
        # CK-113.1: checked at boot, the fault named and never the value.
        # See _r2_endpoint_url_shape for why here and why nothing is stripped.
        return _r2_endpoint_url_shape(value)

    @field_validator("r2_upload_access_key_id", "r2_serve_access_key_id")
    @classmethod
    def _r2_access_key_id_is_32_hex(cls, value: str) -> str:
        # CK-61's other half — the shape checked at boot, on both web ids.
        # See _r2_access_key_id_shape for why here, why all three, and why
        # the two secrets are left alone.
        return _r2_access_key_id_shape(value)

    @field_validator("billing_mode")
    @classmethod
    def _billing_mode_is_exactly_stripe_or_off(cls, value: str) -> str:
        if value in BILLING_MODES:
            return value
        raise ValueError("BILLING_MODE must be exactly stripe or off, in lower case")

    @field_validator("stripe_api_key")
    @classmethod
    def _stripe_api_key_is_a_test_restricted_key(cls, value: str | None, info: ValidationInfo) -> str | None:
        # CK-73: `rk_test_` and nothing else — see _stripe_api_key_shape for
        # why a full-access key and a live key are each refused by name.
        # Shape-checked whenever set, in either billing mode (CK-111).
        value = _stripe_value_present_in_stripe_mode(value, info, "STRIPE_API_KEY")
        return None if value is None else _stripe_api_key_shape(value)

    @field_validator("stripe_webhook_secret")
    @classmethod
    def _stripe_webhook_secret_is_a_signing_secret(cls, value: str | None, info: ValidationInfo) -> str | None:
        value = _stripe_value_present_in_stripe_mode(value, info, "STRIPE_WEBHOOK_SECRET")
        return None if value is None else _stripe_webhook_secret_shape(value)

    @field_validator("stripe_price_lookup_100k")
    @classmethod
    def _stripe_price_lookup_100k_present(cls, value: str | None, info: ValidationInfo) -> str | None:
        return _stripe_value_present_in_stripe_mode(value, info, "STRIPE_PRICE_LOOKUP_100K")

    @field_validator("stripe_price_lookup_300k")
    @classmethod
    def _stripe_price_lookup_300k_present(cls, value: str | None, info: ValidationInfo) -> str | None:
        return _stripe_value_present_in_stripe_mode(value, info, "STRIPE_PRICE_LOOKUP_300K")

    @field_validator("alerts_mode")
    @classmethod
    def _alerts_mode_is_exactly_off_or_on(cls, value: str) -> str:
        return _alerts_mode_shape(value)

    @field_validator("alerts_public_key")
    @classmethod
    def _alerts_public_key_present_when_on(cls, value: str, info: ValidationInfo) -> str:
        return _alerts_public_key_shape(value, info)

    @property
    def alerts_offered(self) -> bool:
        """What `GET /auth/me` says, and what the alert routes' gate reads."""
        return self.alerts_mode == "on"

    @property
    def plans_offered(self) -> bool:
        """True exactly when the mode is `stripe` (CK-111): what
        `GET /auth/me` says, and what the Billing router's gate reads."""
        return self.billing_mode == "stripe"

    @property
    def allowed_origins_list(self) -> list[str]:
        return [origin.strip() for origin in self.allowed_origins.split(",") if origin.strip()]


class WorkerSettings(BaseSettings):
    """The ingest worker's environment (CK-35) — SEVEN values, and exactly
    seven, required, since CK-114 (six until then); plus ONE optional boolean
    since CK-59 (`sweep_enabled`, below) and, since CK-119, the alerts' THREE,
    required only while alerts are on.

    Required with no default, the web Settings' own rule: nothing gates the
    worker, so an empty value can only mean misconfigured, and it should fail
    at boot in front of whoever deployed rather than at the first claim.
    Render populates DATABASE_URL from the database and holds the rest in the
    worker service's own dashboard or the blueprint (render.yaml declares the
    slots; the SESSION_SECRET ordering applies — a `sync: false` slot is
    never populated after the fact, so a new service's first boot is
    expected to fail until the values are set, which breaks nothing: no
    request depends on a background worker).

    NO field here may ever name the upload or serve credential, and Settings
    must never grow a worker field. A test asserts both lists, so the worker
    cannot reach the web credentials even by mistake — the same spirit as the
    IAM guarantee the credential-split verifier proves against the buckets.

    THE SEVENTH (CK-114): `r2_bucket_backup`, the name of the private bucket
    that holds a backup of every photo's print-size copy, for CoveyKeep's own
    failures. Required, as the other two bucket names are. It amends the
    COUNT and not the rule above: A BUCKET'S NAME GRANTS NOTHING — the worker
    token's scope is what reaches the bucket (each deploy's worker token is
    made again, scoped to its three buckets), and the API has neither the
    name nor a token that reaches it: `Settings` gains no field (pinned).

    THE OPTIONAL BOOLEAN (CK-59): `sweep_enabled`, defaulting to OFF, so the
    bin sweep — the first path in the product that destroys photographs
    without a person asking — ships dark and is turned on as a deliberate
    act in the worker service's dashboard, with no code deploy. A boolean
    grants no powers either; what it buys is an off-switch reachable from
    the dashboard. The test that pins the field list pins eight, still
    asserts that no field names a credential or the session secret, and
    asserts the default is False; the boot test sets exactly the seven,
    because a worker booted with exactly the seven IS the dark sweep, and
    since CK-119 the one that alerts nobody.

    THE ALERTS' THREE (CK-119): the mode, `off` by default, and the deploy's
    own key pair. This DOES amend the rule above: the private half is a
    credential, the second this process holds, and this process alone. It
    grants one thing, to sign an alert to a device that asked for them, and
    reaches no bucket, no row and no person. The pinned list is eleven; its
    test still says that no field names the upload or serve credential, the
    session secret or anything of Stripe's.
    """

    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
        # Same rule as the web Settings: a missing field is named, the
        # values that were present are never echoed into the deploy log.
        hide_input_in_errors=True,
    )

    database_url: str
    # Shape-checked at boot since CK-113.1, as the web Settings' is.
    r2_endpoint_url: str
    r2_bucket_quarantine: str
    r2_bucket_published: str
    # The backup bucket (CK-114): a copy of every photo's print-size layer,
    # written before `ready` and deleted with the photo. Its NAME only — the
    # token below is what reaches it, and no other process names it.
    r2_bucket_backup: str
    # Object Read & Write on the THREE buckets (record §11.1; the backup the
    # third since CK-114): reads quarantine, writes published and the backup,
    # deletes originals, published objects and backups. Held by this process
    # and no other.
    # The id is shape-checked at boot since CK-61 (32 hex; the validator
    # below); the secret is not, deliberately.
    r2_worker_access_key_id: str
    r2_worker_secret_access_key: str
    # THE ONLY OPTIONAL FIELD, AND THE ONLY BOOLEAN (CK-59): the bin sweep's
    # switch. False — the default, and the whole point of a default here —
    # means the sweep never runs and the worker polls exactly as before;
    # an unset dashboard is a dark sweep, never a live one. Turned on by
    # SWEEP_ENABLED=true in the worker's dashboard, and nowhere else.
    sweep_enabled: bool = False
    # Alerts (CK-119): the mode and the deploy's own pair, the private half
    # typed into this service's dashboard and nowhere else. SecretStr, so
    # nothing that prints these settings prints it.
    alerts_mode: str = "off"
    alerts_public_key: str = Field(default="", validate_default=True)
    alerts_private_key: SecretStr = Field(default=SecretStr(""), validate_default=True)

    @field_validator("alerts_mode")
    @classmethod
    def _alerts_mode_is_exactly_off_or_on(cls, value: str) -> str:
        return _alerts_mode_shape(value)

    @field_validator("alerts_public_key")
    @classmethod
    def _alerts_public_key_present_when_on(cls, value: str, info: ValidationInfo) -> str:
        return _alerts_public_key_shape(value, info)

    @field_validator("alerts_private_key")
    @classmethod
    def _alerts_private_key_is_the_public_ones_other_half(cls, value: SecretStr, info: ValidationInfo) -> SecretStr:
        secret = value.get_secret_value()
        if not secret:
            if info.data.get("alerts_mode") == "on":
                raise ValueError("ALERTS_PRIVATE_KEY is required when ALERTS_MODE is on")
            return value
        from app.services.push import Unsendable, load_private, public_of

        try:
            other = public_of(load_private(secret))
        except Unsendable:
            raise ValueError(
                "ALERTS_PRIVATE_KEY is not an alerts private key: 43 characters, from scripts/make_alert_keys.py"
            ) from None
        public = info.data.get("alerts_public_key")
        if public and public != other:
            raise ValueError("ALERTS_PRIVATE_KEY is not the other half of ALERTS_PUBLIC_KEY")
        return value

    @field_validator("database_url")
    @classmethod
    def _force_asyncpg_scheme(cls, value: str) -> str:
        # The one normalisation, reused rather than copied.
        return Settings._force_asyncpg_scheme(value)

    @field_validator("r2_endpoint_url")
    @classmethod
    def _r2_endpoint_url_is_https_and_a_host(cls, value: str) -> str:
        # The same check as the web Settings' (CK-113.1), the same one
        # function: a crash loop at start is what the worker did without it.
        return _r2_endpoint_url_shape(value)

    @field_validator("r2_worker_access_key_id")
    @classmethod
    def _r2_access_key_id_is_32_hex(cls, value: str) -> str:
        # The same shape check as the two web ids (CK-61), the same one
        # function — a wrong-length key id fails HERE, at boot, and never
        # reaches the worker's first claim as InvalidArgument / 400.
        return _r2_access_key_id_shape(value)


if TYPE_CHECKING:
    settings: Settings


def __getattr__(name: str):
    # The lazy web singleton (see the module docstring). Constructed on the
    # first `from app.config import settings` and cached in the module
    # namespace, so every later access — and every monkeypatch in the test
    # suite — sees the one instance.
    if name == "settings":
        instance = Settings()
        globals()["settings"] = instance
        return instance
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")

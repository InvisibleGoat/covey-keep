"""The R2 endpoint, checked at boot (CK-113.1).

Production's build (2026-12-17) put a character nobody could see at the end of
`R2_ENDPOINT_URL` on the API. The API booted, because nothing checked the
endpoint's shape, and `verify_r2_credentials.py` stopped on botocore's
`Invalid endpoint: <the value>`, a line that prints the Cloudflare account id
into whatever log it lands in. Since CK-113.1 both settings classes refuse such
a value at construction, in front of whoever deployed, naming the field, the
length, and the first character outside the rule by its position and code
point, and never any part of the value.

THE RULE: exactly `https://`, then a host name (labels of 1 to 63 ASCII
letters, digits and hyphens, joined by single dots, none starting or ending
with a hyphen, the whole 255 at most: botocore's own label rule and its own
length cap), then one `/` or none, and nothing else. No stripping.

THE CORPUS below is step 1's measurement on botocore 1.43.89, through
`storage._client` with no request made: each value carries what botocore did
with it and what the rule does. Where the two differ the rule is the stricter,
and never the looser — pinned here over the corpus and over a seeded generated
set, because a rule looser than botocore would let a value boot that every
storage call then refuses.

THE SHELL CHECK (`SHELL_CHECK`) is the one line Steven pastes into a Render
Shell before a push, `(tg)`: it reads the deployed value and prints PASS, or
FAIL with the length and the first bad character's position and code point,
and never the value. Its rule is a copy of config.py's, and the test below
holds the copy to the validator over every value here.
"""

import os
import random
import re
import shlex
import subprocess
import sys

import pytest
from botocore.utils import is_valid_endpoint_url, is_valid_ipv6_endpoint_url
from pydantic import ValidationError

from app.config import BACKEND_DIR, Settings, WorkerSettings
from app.services import storage
from tests.test_production_blueprint import _placeholder
from tests.test_worker import WORKER_ENV

# A child Python waits on one named constant (CK-108; tests/test_subprocess_limits.py).
SUBPROCESS_LIMIT = 300

ID = "0" * 32
R2 = f"https://{ID}.r2.cloudflarestorage.com"
L63 = "a" * 63
HOST_255 = ".".join([L63, L63, L63, "b" * 31, "c" * 31])
HOST_256 = ".".join([L63, L63, L63, "b" * 31, "c" * 32])

# (name, value, botocore accepts, the rule admits) — step 1, measured.
CORPUS = [
    # The values the rule admits, every one of which botocore builds.
    ("R2's shape", R2, True, True),
    ("EU jurisdiction", f"https://{ID}.eu.r2.cloudflarestorage.com", True, True),
    ("the suite's placeholder", "https://r2.invalid", True, True),
    ("a trailing slash", R2 + "/", True, True),
    ("an upper-case host", R2.upper().replace("HTTPS", "https"), True, True),
    ("an account id of 31", f"https://{ID[:31]}.r2.cloudflarestorage.com", True, True),
    ("a hyphen inside a label", "https://r-2.invalid", True, True),
    ("a label of 63", f"https://{L63}.invalid", True, True),
    ("an IPv4 address", "https://192.0.2.1", True, True),
    ("one label alone", "https://localhost", True, True),
    ("a host of 255", "https://" + HOST_255, True, True),
    # What both refuse: the invisible and the stray, at either end and inside.
    ("a trailing space", R2 + " ", False, False),
    ("a trailing line break", R2 + "\n", False, False),
    ("a trailing CRLF", R2 + "\r\n", False, False),
    ("a trailing tab", R2 + "\t", False, False),
    ("a trailing U+00A0", R2 + "\u00a0", False, False),
    ("a trailing U+200B", R2 + "\u200b", False, False),
    ("a trailing U+FEFF", R2 + "\ufeff", False, False),
    ("a trailing U+200E", R2 + "\u200e", False, False),
    ("a trailing U+2060", R2 + "\u2060", False, False),
    ("a leading U+200B", "\u200b" + R2, False, False),
    ("a leading U+FEFF", "\ufeff" + R2, False, False),
    ("U+200B inside the host", R2.replace(".r2", "\u200b.r2"), False, False),
    ("wrapped in quotes", '"' + R2 + '"', False, False),
    ("no scheme", f"{ID}.r2.cloudflarestorage.com", False, False),
    ("empty", "", False, False),
    # What both refuse: the label rule.
    ("a label starting with a hyphen", "https://-r2.invalid", False, False),
    ("a label ending with a hyphen", "https://r2-.invalid", False, False),
    ("a label of 64", f"https://{L63}a.invalid", False, False),
    ("an empty label", "https://a..b", False, False),
    ("a leading dot", "https://.r2.invalid", False, False),
    ("a host of 256", "https://" + HOST_256, False, False),
    ("nothing after https://", "https://", False, False),
    ("https:/// alone", "https:///", False, False),
    ("an underscore in a label", "https://r2_x.invalid", False, False),
    ("a non-ASCII letter in the host", "https://r\u00e92.invalid", False, False),
    # Where the rule is the STRICTER: botocore builds a client, and the value
    # is wrong for R2 and implausible in a real one. Never the other way round.
    ("a leading space", " " + R2, True, False),
    ("http", f"http://{ID}.r2.cloudflarestorage.com", True, False),
    ("local http with a port", "http://localhost:9000", True, False),
    ("a port", R2 + ":443", True, False),
    ("a path", R2 + "/coveykeep", True, False),
    ("a trailing dot", "https://r2.invalid.", True, False),
    ("a trailing dot and slash", "https://r2.invalid./", True, False),
    ("two trailing slashes", "https://r2.invalid//", True, False),
    ("a query", "https://r2.invalid?x=1", True, False),
    ("a fragment", "https://r2.invalid#x", True, False),
    ("user info", "https://u@r2.invalid", True, False),
    ("an upper-case scheme", "HTTPS://r2.invalid", True, False),
    ("an IPv6 literal", "https://[::1]", True, False),
    ("a full-width digit in the host", "https://r\uff12.invalid", True, False),
]
IDS = [name for name, *_ in CORPUS]

# The line Steven pastes into a Render Shell, exactly as pasted. Standard
# library alone; the pattern COPIED from app/config.py's _R2_ENDPOINT_URL, and
# the fault found the way _r2_endpoint_url_fault finds it. Never the value.
SHELL_CHECK = (
    """python -c 'import os,re;v=os.environ.get("R2_ENDPOINT_URL","");"""
    r"""R=re.compile(r"https://(?=[A-Za-z0-9.-]{1,255}/?\Z)(?:(?!-)[A-Za-z0-9-]{1,63}(?<!-)\.)*(?!-)[A-Za-z0-9-]{1,63}(?<!-)/?");"""
    """n=len(v);b=[i for i,c in enumerate(v) if i>=8 and not (c in "-." or c.isascii() and c.isalnum()) and not (c=="/" and i==n-1)];"""
    """print("PASS" if R.fullmatch(v) else "FAIL: length %d; "%n+("it does not start with https://" if not v.startswith("https://") """
    """else "character %d (U+%04X) is outside the rule"%(b[0]+1,ord(v[b[0]])) if b else "every character allowed, but not the form of the host name"))'"""
    """  # the rule copied from backend/app/config.py (CK-113.1)"""
)


@pytest.fixture
def worker_env(monkeypatch):
    for name, value in WORKER_ENV.items():
        monkeypatch.setenv(name, value)


def _web(value):
    return Settings(_env_file=None, r2_endpoint_url=value)


def _worker(value):
    return WorkerSettings(_env_file=None, r2_endpoint_url=value)


def _botocore_builds(value) -> bool:
    try:
        storage._client(ID, "secret", value)
    except ValueError:
        return False
    return True


@pytest.mark.parametrize("build", [_web, _worker], ids=["Settings", "WorkerSettings"])
@pytest.mark.parametrize("name, value, botocore, admitted", CORPUS, ids=IDS)
def test_every_value_is_admitted_or_refused_as_measured(worker_env, build, name, value, botocore, admitted):
    if admitted:
        # Admitted, and kept exactly as given: nothing stripped or normalised.
        assert build(value).r2_endpoint_url == value, name
        return
    with pytest.raises(ValidationError) as excinfo:
        build(value)
    assert [tuple(err["loc"]) for err in excinfo.value.errors()] == [("r2_endpoint_url",)], name


@pytest.mark.parametrize("name, value, botocore, admitted", CORPUS, ids=IDS)
def test_botocore_does_with_each_value_what_step_one_measured(name, value, botocore, admitted):
    # The measurement itself, pinned: a botocore that changed its mind about a
    # value shows here before anywhere else.
    assert _botocore_builds(value) is botocore, name


def test_the_rule_is_never_looser_than_botocore_over_the_corpus(worker_env):
    admitted = [value for _, value, _, ok in CORPUS if ok]
    assert admitted  # never vacuous
    for value in admitted:
        _worker(value)
        assert _botocore_builds(value), repr(value)


def _generated() -> list[str]:
    """A seeded set of values near the rule's edges: stray characters in a
    host, and labels at 0, 1, 62, 63 and 64 characters joined toward the
    255 cap, with hyphens at their ends."""
    rng = random.Random(1131)
    pieces = list("aZ09-./: _@?#") + ["\u200b", "\uff12", "\u00e9", "\u00a0"]
    values = []
    for _ in range(1500):
        values.append("https://" + "".join(rng.choice(pieces) for _ in range(rng.randint(0, 12))))
    for _ in range(1500):
        labels = []
        for _ in range(rng.randint(1, 5)):
            size = rng.choice([0, 1, 2, 31, 62, 63, 64])
            label = "".join(rng.choice("abc019-") for _ in range(size))
            if label and rng.random() < 0.2:
                label = "-" + label[1:]
            labels.append(label)
        values.append("https://" + ".".join(labels) + rng.choice(["", "", "/", ".", "//"]))
    return values


def test_the_rule_is_never_looser_than_botocore_over_a_generated_set(worker_env):
    """Every value the rule admits passes the check botocore's endpoint
    construction makes (botocore/endpoint.py: the hostname check, or the
    IPv6 one), so `storage._client` builds it."""
    admitted = refused = 0
    for value in _generated():
        try:
            _worker(value)
        except ValidationError:
            refused += 1
            continue
        admitted += 1
        assert is_valid_endpoint_url(value) or is_valid_ipv6_endpoint_url(value), repr(value)
    assert admitted > 100 and refused > 100  # both sides exercised


def test_a_trailing_space_is_refused_never_cleaned(worker_env):
    for value in (R2 + " ", " " + R2, R2 + "\n"):
        with pytest.raises(ValidationError):
            _web(value)
        with pytest.raises(ValidationError):
            _worker(value)


@pytest.mark.parametrize("name, value, botocore, admitted", [c for c in CORPUS if c[3]], ids=[c[0] for c in CORPUS if c[3]])
def test_a_value_that_passes_reaches_the_client_byte_for_byte(worker_env, monkeypatch, name, value, botocore, admitted):
    seen = []
    monkeypatch.setattr(storage, "_client", lambda key, secret, endpoint: seen.append(endpoint) or object())
    storage.upload_client(_web(value))
    storage.serve_client(_web(value))
    storage.worker_client(_worker(value))
    assert seen == [value, value, value]
    assert all(type(endpoint) is str for endpoint in seen)


# A distinctive account id, so its absence from the error means something.
LOUD = "abcdef0123456789abcdef0123456789"
LOUD_R2 = f"https://{LOUD}.r2.cloudflarestorage.com"


def _rendered(build, value) -> str:
    with pytest.raises(ValidationError) as excinfo:
        build(value)
    assert [tuple(err["loc"]) for err in excinfo.value.errors()] == [("r2_endpoint_url",)]
    # What reaches a log is the rendered error, which hide_input_in_errors
    # keeps free of the input. (.errors() hands a caller the input by design;
    # nothing here prints it: the scripts read its loc alone.)
    return str(excinfo.value) + repr(excinfo.value)


def _no_piece_of(value: str, rendered: str) -> None:
    host = value.split("://", 1)[-1]
    assert LOUD not in rendered and "cloudflarestorage" not in rendered and "input_value" not in rendered
    for start in range(len(host) - 4):
        piece = host[start : start + 5]
        assert piece not in rendered, piece


@pytest.mark.parametrize("build", [_web, _worker], ids=["Settings", "WorkerSettings"])
def test_the_message_names_the_length_and_the_fault_and_never_the_value(worker_env, build):
    # The measured fault: a character nobody sees, at the end.
    value = LOUD_R2 + "\u200b"
    rendered = _rendered(build, value)
    assert "r2_endpoint_url" in rendered
    assert "https:// and a host name alone" in rendered
    assert f"{len(value)} characters" in rendered
    assert f"character {len(value)} (U+200B)" in rendered
    _no_piece_of(value, rendered)

    # Inside the host, the position counted from 1.
    value = LOUD_R2.replace(".r2", "\u00a0.r2")
    rendered = _rendered(build, value)
    assert f"character {len('https://' + LOUD) + 1} (U+00A0)" in rendered
    _no_piece_of(value, rendered)

    # A path: its slash is the first character outside the rule.
    value = LOUD_R2 + "/coveykeep"
    rendered = _rendered(build, value)
    assert f"character {len(LOUD_R2) + 1} (U+002F)" in rendered
    _no_piece_of(value, rendered)

    # Not https://: said so, with the length and no character of the value.
    for value in (" " + LOUD_R2, "\ufeff" + LOUD_R2, LOUD_R2.replace("https", "http"), LOUD + ".r2.cloudflarestorage.com"):
        rendered = _rendered(build, value)
        assert "does not start with https://" in rendered
        assert f"{len(value)} characters" in rendered
        assert "(U+" not in rendered
        _no_piece_of(value, rendered)

    # Every character allowed, the host name's form not: no character named.
    for value in ("https://-" + LOUD + ".r2.cloudflarestorage.com", LOUD_R2.replace(".r2.", ".r2.."), "https://" + LOUD * 2 + ".r2.cloudflarestorage.com"):
        rendered = _rendered(build, value)
        assert "its host name is not one" in rendered
        assert "(U+" not in rendered
        _no_piece_of(value, rendered)


def _shell_program() -> str:
    argv = shlex.split(SHELL_CHECK, comments=True)
    assert argv[:2] == ["python", "-c"] and len(argv) == 3
    return argv[2]


def _shell(monkeypatch, capsys, value) -> str:
    monkeypatch.setenv("R2_ENDPOINT_URL", value)
    exec(_shell_program(), {})  # noqa: S102 - the pasted line, run as the Shell runs it
    return capsys.readouterr().out.strip()


def _fault(text: str):
    """What a refusal or a FAIL line says, as data: the length and the
    fault, so the validator and the Shell check can be compared."""
    length = re.search(r"(?:length |has )(\d+)", text)
    char = re.search(r"character (\d+) \(U\+([0-9A-F]+)\)", text)
    if "does not start with https://" in text:
        kind = "scheme"
    elif char:
        kind = ("char", char.group(1), char.group(2))
    else:
        kind = "form"
    return int(length.group(1)), kind


def test_the_shell_check_is_one_line_of_the_standard_library_and_never_prints_the_value():
    assert "\n" not in SHELL_CHECK
    program = _shell_program()
    assert re.findall(r"import ([\w,]+)", program) == ["os,re"]
    assert "print(v" not in program and "%s" not in program and "%r" not in program


def test_the_shell_check_agrees_with_the_validator_on_every_value(worker_env, monkeypatch, capsys):
    values = [value for _, value, _, _ in CORPUS] + [LOUD_R2 + "\u200b", LOUD_R2 + "/x"] + _generated()
    for value in values:
        try:
            _worker(value)
            verdict = None
        except ValidationError as exc:
            verdict = _fault(str(exc))
        line = _shell(monkeypatch, capsys, value)
        if verdict is None:
            assert line == "PASS", repr(value)
        else:
            assert line.startswith("FAIL: "), repr(value)
            assert _fault(line) == verdict, repr(value)
        if len(value) >= 13:
            assert value[8:] not in line


def _run_script(code: str, env: dict) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-c", code],
        cwd=BACKEND_DIR,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=SUBPROCESS_LIMIT,
    )


def test_the_two_scripts_stop_at_the_settings_with_no_store_call():
    """`restore_from_backup.py --check` in a worker's environment and
    `verify_r2_credentials.py` in the API's, each with the measured fault:
    each exits non-zero naming the field, prints no part of the value, and
    never reaches storage — a client built would print STORE CALL. Before
    CK-113.1 each built a client and botocore printed the whole endpoint."""
    bad = LOUD_R2 + "\u200b"
    base = {k: os.environ[k] for k in ("PATH", "SYSTEMROOT", "TEMP", "TMP") if k in os.environ}
    base["PYTHONIOENCODING"] = "utf-8"
    web = {k: v for k, v in os.environ.items() if k.startswith(("R2_", "STRIPE_", "EMAIL_", "BILLING_"))}
    web.update(DATABASE_URL=os.environ["DATABASE_URL"], SESSION_SECRET="test-session-secret-never-deployed",
               APP_BASE_URL="http://localhost:5173", API_BASE_URL="http://testserver")
    cases = [
        ("restore_from_backup.py", ["--check"], {**base, **WORKER_ENV, "R2_ENDPOINT_URL": bad}),
        ("verify_r2_credentials.py", [], {**base, **web, "R2_ENDPOINT_URL": bad}),
    ]
    for script, args, env in cases:
        path = BACKEND_DIR / "scripts" / script
        code = (
            "import runpy, sys\n"
            "import app.services.storage as storage\n"
            "def _no_store(*a, **k):\n"
            "    print('STORE CALL'); sys.stdout.flush(); raise SystemExit(99)\n"
            "storage._client = _no_store\n"
            f"sys.argv = [{str(path)!r}, *{args!r}]\n"
            f"runpy.run_path({str(path)!r}, run_name='__main__')\n"
        )
        done = _run_script(code, env)
        output = done.stdout + done.stderr
        assert done.returncode not in (0, 99), (script, done.returncode, output)
        assert "STORE CALL" not in output, script
        assert "r2_endpoint_url" in output, (script, output)
        assert "Invalid endpoint" not in output, script
        _no_piece_of(bad, output)


def test_every_placeholder_boots(worker_env, monkeypatch):
    # The suite's (conftest.py), the worker's (test_worker.py), the
    # production blueprint test's, and .env.example's, which until CK-113.1
    # read `https://<account-id>.r2.cloudflarestorage.com` and would now refuse.
    assert Settings(_env_file=None).r2_endpoint_url == "https://r2.invalid"
    assert WorkerSettings(_env_file=None).r2_endpoint_url == WORKER_ENV["R2_ENDPOINT_URL"]
    assert _web(_placeholder("R2_ENDPOINT_URL", {})).r2_endpoint_url == "https://r2.invalid"

    example = BACKEND_DIR / ".env.example"
    lines = example.read_text(encoding="utf-8").splitlines()
    assert "R2_ENDPOINT_URL=https://r2.invalid" in lines
    # The comment still says where the real value comes from, in words.
    assert any(line.startswith("#") and "r2.cloudflarestorage.com" in line for line in lines)
    for cls in (Settings, WorkerSettings):
        for name in cls.model_fields:
            monkeypatch.delenv(name.upper(), raising=False)
    built = Settings(_env_file=example)
    assert built.r2_endpoint_url == "https://r2.invalid"

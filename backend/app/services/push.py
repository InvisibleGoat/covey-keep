"""One alert to one device, by the web's own standards (CK-119;
decisions/2026-12-26-alerts.md §5, §6).

WHAT IT IS. A browser that asked for alerts gives a page an ADDRESS, a URL at
its maker's push service, and two keys. An alert is locked to the device with
those keys (RFC 8291, inside RFC 8188's `aes128gcm`), so the service that
carries it can't read it; the request is signed with the deploy's own key pair
(RFC 8292), so the service knows who is asking; and it is one POST (RFC 8030).
Written on `cryptography`, which `webauthn` already brings, and tested against
each standard's own published example (tests/test_push.py).

THE ADDRESS IS A URL A CLIENT GAVE US AND OUR SERVER CALLS, so what it may name
is a list: `https`, a push service of the four browser makers', the usual port,
no login in it. The rule is asked as the address is written (api/alerts.py) and
again here before it is called. A redirect is never followed (`http.client`
follows none), no proxy is asked for, and a service that says nothing is given
up on in seconds.

IT IS A CREDENTIAL, with its keys: whoever holds the three can send to that
device. NO LOGGER HERE, and no exception that leaves this module carries an
address, a key or a word: a caller gets an `Outcome`, or an `Unsendable` that
names a fault and never a value.
"""

import base64
import binascii
import http.client
import json
import os
import re
import ssl
import threading
import time
from dataclasses import dataclass
from enum import Enum
from typing import Optional
from urllib.parse import urlsplit

from cryptography.hazmat.primitives import hashes, hmac, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

# The push services, from each maker's own documents (the alerts record §5):
# a host exactly, or one label or more beneath a name that starts with a dot.
PUSH_HOSTS = (
    "fcm.googleapis.com",
    # Chrome's versions before a release (Chromium's push_messaging_constants).
    "jmt17.google.com",
    "updates.push.services.mozilla.com",
    ".push.apple.com",
    ".notify.windows.com",
)
MAX_ADDRESS = 2048
_LABEL = re.compile(r"[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?")
# What a URL's path and query are written in, and nothing a request line could
# be broken with.
_REST = re.compile(r"/[A-Za-z0-9\-._~!$&'()*+,;=:@%/?]*")

# How long a service is waited for, each time it is waited for.
TIMEOUT = 10
# The most a payload may be. Every service takes 4096 bytes of body; the
# standard's own framing takes 103 of them (RFC 8291 §4).
MAX_PAYLOAD = 3993
# A signature is good for this long; the standard's cap is a day (RFC 8292 §2).
SIGNED_FOR = 12 * 60 * 60


class Unsendable(ValueError):
    """An address, a key or a payload that nothing can be sent with. Its words
    name the fault and never the value."""


def _b64(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).rstrip(b"=").decode("ascii")


def _unb64(value: str, fault: str) -> bytes:
    if not re.fullmatch(r"[A-Za-z0-9_-]+={0,2}", value):
        raise Unsendable(fault)
    try:
        return base64.urlsafe_b64decode(value.rstrip("=") + "=" * (-len(value.rstrip("=")) % 4))
    except (binascii.Error, ValueError):
        raise Unsendable(fault) from None


def _known_host(host: str) -> bool:
    if not all(_LABEL.fullmatch(label) for label in host.split(".")):
        return False
    return any(host.endswith(known) if known.startswith(".") else host == known for known in PUSH_HOSTS)


def _parts(address: str) -> tuple[str, str]:
    """The host to call and what to ask it for, or a refusal."""
    if len(address) > MAX_ADDRESS or not address.isascii():
        raise Unsendable("not an address alerts can be sent to")
    # Nothing is stripped or repaired: the string checked is the string called.
    if not address.startswith("https://"):
        raise Unsendable("an address for alerts is https")
    try:
        parts = urlsplit(address)
        port = parts.port
    except ValueError:
        raise Unsendable("not an address alerts can be sent to") from None
    host = parts.netloc.removesuffix(":443")
    if parts.username is not None or parts.password is not None or port not in (None, 443):
        raise Unsendable("not an address alerts can be sent to")
    if not _known_host(host):
        raise Unsendable("not an address at a browser's push service")
    rest = address[len("https://") + len(parts.netloc) :]
    if not _REST.fullmatch(rest) or rest == "/":
        raise Unsendable("not an address alerts can be sent to")
    return host, rest


def check_address(address: str) -> str:
    _parts(address)
    return address


def check_keys(p256dh: str, auth: str) -> tuple[str, str]:
    """The device's two keys, in the one spelling they are kept in: a point on
    P-256 and sixteen bytes."""
    _point(p256dh)
    if len(_unb64(auth, "not a device's key")) != 16:
        raise Unsendable("not a device's key")
    return p256dh.rstrip("="), auth.rstrip("=")


def _point(value: str) -> ec.EllipticCurvePublicKey:
    raw = _unb64(value, "not a device's key")
    if len(raw) != 65 or raw[0] != 4:
        raise Unsendable("not a device's key")
    try:
        return ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), raw)
    except ValueError:
        raise Unsendable("not a device's key") from None


def _raw(key: ec.EllipticCurvePublicKey) -> bytes:
    return key.public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)


# --- the deploy's own pair


def load_private(value: str) -> ec.EllipticCurvePrivateKey:
    raw = _unb64(value, "not a private key")
    if len(raw) != 32:
        raise Unsendable("not a private key")
    try:
        return ec.derive_private_key(int.from_bytes(raw, "big"), ec.SECP256R1())
    except ValueError:
        raise Unsendable("not a private key") from None


def public_of(private: ec.EllipticCurvePrivateKey) -> str:
    return _b64(_raw(private.public_key()))


def new_pair() -> tuple[str, str]:
    """A deploy's own pair, public and private (scripts/make_alert_keys.py)."""
    private = ec.generate_private_key(ec.SECP256R1())
    return public_of(private), _b64(private.private_numbers().private_value.to_bytes(32, "big"))


def is_public(value: str) -> bool:
    try:
        return _b64(_raw(_point(value))) == value
    except Unsendable:
        return False


# --- locking (RFC 8188, RFC 8291)


def _hmac(key: bytes, data: bytes) -> bytes:
    mac = hmac.HMAC(key, hashes.SHA256())
    mac.update(data)
    return mac.finalize()


def seal(plain: bytes, salt: bytes, ikm: bytes, key_id: bytes, record: int = 4096) -> bytes:
    """`aes128gcm` in one record, which every alert fits in."""
    if len(plain) + 17 > record:
        raise Unsendable("too long for an alert")
    prk = _hmac(salt, ikm)
    key = _hmac(prk, b"Content-Encoding: aes128gcm\x00\x01")[:16]
    nonce = _hmac(prk, b"Content-Encoding: nonce\x00\x01")[:12]
    header = salt + record.to_bytes(4, "big") + bytes([len(key_id)]) + key_id
    return header + AESGCM(key).encrypt(nonce, plain + b"\x02", None)


def lock(
    plain: bytes,
    p256dh: str,
    auth: str,
    *,
    salt: Optional[bytes] = None,
    once: Optional[ec.EllipticCurvePrivateKey] = None,
) -> bytes:
    """An alert only that device can open. `salt` and `once` are the
    standard's example's; every real alert has its own of each."""
    if len(plain) > MAX_PAYLOAD:
        raise Unsendable("too long for an alert")
    theirs = _point(p256dh)
    ours = once or ec.generate_private_key(ec.SECP256R1())
    shared = ours.exchange(ec.ECDH(), theirs)
    prk = _hmac(_unb64(auth, "not a device's key"), shared)
    ikm = _hmac(prk, b"WebPush: info\x00" + _raw(theirs) + _raw(ours.public_key()) + b"\x01")
    return seal(plain, salt or os.urandom(16), ikm, _raw(ours.public_key()))


# --- signing (RFC 8292)


class Signer:
    """The deploy's own pair at work: who is asking, said to one service at a
    time. A signature is kept and used again for half its life, because Apple
    asks not to be sent a new one more than once an hour."""

    def __init__(self, private_key: str, contact: str):
        self._private = load_private(private_key)
        self._contact = contact
        self.public = public_of(self._private)
        self._kept: dict[str, tuple[str, float]] = {}
        self._lock = threading.Lock()

    def __repr__(self) -> str:
        return "Signer()"

    def authorization(self, host: str, now: float) -> str:
        with self._lock:
            said, until = self._kept.get(host, ("", 0.0))
            if now >= until:
                said = self._sign(host, now)
                self._kept[host] = (said, now + SIGNED_FOR / 2)
            return said

    def _sign(self, host: str, now: float) -> str:
        def part(value: dict) -> str:
            return _b64(json.dumps(value, separators=(",", ":")).encode())

        claims = {"aud": f"https://{host}", "exp": int(now) + SIGNED_FOR, "sub": self._contact}
        signed = f"{part({'typ': 'JWT', 'alg': 'ES256'})}.{part(claims)}"
        r, s = decode_dss_signature(self._private.sign(signed.encode(), ec.ECDSA(hashes.SHA256())))
        return f"vapid t={signed}.{_b64(r.to_bytes(32, 'big') + s.to_bytes(32, 'big'))}, k={self.public}"


# --- sending (RFC 8030)


class Outcome(str, Enum):
    SENT = "sent"
    # The address is no more: 404 or 410.
    GONE = "gone"
    # The service asks to be left alone a while: 429, or a 503 naming one.
    WAIT = "wait"
    # Anything else, a dead service included. Tried again a few times.
    FAILED = "failed"


@dataclass(frozen=True)
class Answer:
    outcome: Outcome
    # The status, for the worker's one line of counts; None if none came.
    status: Optional[int] = None
    # The wait a service named, in seconds.
    wait: Optional[int] = None


def _wait(value: Optional[str]) -> Optional[int]:
    """`Retry-After` in seconds. Its other form, a date, is read as none named."""
    return int(value) if value and re.fullmatch(r"[0-9]{1,6}", value) else None


def send(
    address: str,
    p256dh: str,
    auth: str,
    payload: bytes,
    *,
    signer: Signer,
    ttl: int,
    urgent: bool,
) -> Answer:
    """One POST, BLOCKING: the worker runs it in a thread of the alerts' own.
    An address or a key that nothing can be sent with is GONE; it was checked
    as it was written, so one here is a row the list has moved past."""
    try:
        host, rest = _parts(address)
        body = lock(payload, p256dh, auth)
    except Unsendable:
        return Answer(Outcome.GONE)
    connection = http.client.HTTPSConnection(host, timeout=TIMEOUT, context=ssl.create_default_context())
    try:
        connection.request(
            "POST",
            rest,
            body=body,
            headers={
                "Authorization": signer.authorization(host, time.time()),
                "Content-Encoding": "aes128gcm",
                "Content-Type": "application/octet-stream",
                "TTL": str(ttl),
                "Urgency": "high" if urgent else "normal",
            },
        )
        answer = connection.getresponse()
        status, wait = answer.status, _wait(answer.getheader("Retry-After"))
    except (OSError, http.client.HTTPException, ValueError):
        # Its text can carry the address; only that it failed goes on.
        return Answer(Outcome.FAILED)
    finally:
        connection.close()
    if 200 <= status < 300:
        return Answer(Outcome.SENT, status)
    if status in (404, 410):
        return Answer(Outcome.GONE, status)
    if status == 429 or (status == 503 and wait is not None):
        return Answer(Outcome.WAIT, status, wait)
    # A redirect lands here with every other refusal: it is not followed.
    return Answer(Outcome.FAILED, status)

"""One alert to one device (CK-119): locked, signed and carried as the web's
standards say, each proved by the standard's own published example; and the
address a client gave us, which our server then calls. No network: the one
service that answers here is a socket of this test's own."""

import http.client
import http.server
import json
import logging
import threading

import pytest
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import encode_dss_signature
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from app.services import push
from app.services.push import Outcome, Signer, Unsendable, check_address, check_keys

# RFC 8291 §5 and its Appendix A.
PLAIN = b"When I grow up, I want to be a watermelon"
AUTH = "BTBZMqHH6r4Tts7J_aSIgg"
THEIRS = "BCVxsr7N_eNgVRqvHtD0zTZsEc6-VV-JvLexhqUzORcxaOzi6-AYWXvTBHm4bjyPjs7Vd8pZGH6SRpkNtoIAiw4"
THEIRS_PRIVATE = "q1dXpw3UpT5VOmu_cf_v6ih07Aems3njxI-JWgLcM94"
ONCE_PRIVATE = "yfWPiYE-n46HLnH0KqZOF1fJJU3MYrct3AELtAQ-oRw"
SALT = "DGv6ra1nlYgDCS1FRnbzlw"
LOCKED = (
    "DGv6ra1nlYgDCS1FRnbzlwAAEABBBP4z9KsN6nGRTbVYI_c7VJSPQTBtkgcy27mlmlMoZIIgDll6e3vCYLocInmYWAmS6Tlz"
    "AC8wEqKK6PBru3jl7A_yl95bQpu6cVPTpK4Mqgkf1CXztLVBSt2Ks3oZwbuwXPXLWyouBWLVWGNWQexSgSxsj_Qulcy4a-fN"
)


def b(value: str) -> bytes:
    return push._unb64(value, "test")


def open_with(private: str, auth: str, body: bytes) -> bytes:
    """The device's half, written here from RFC 8291 §3 and RFC 8188 §2."""
    mine = push.load_private(private)
    salt, length = body[:16], body[20]
    sender, sealed = body[21 : 21 + length], body[21 + length :]
    shared = mine.exchange(ec.ECDH(), ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), sender))
    info = b"WebPush: info\x00" + push._raw(mine.public_key()) + sender
    ikm = push._hmac(push._hmac(b(auth), shared), info + b"\x01")
    prk = push._hmac(salt, ikm)
    key = push._hmac(prk, b"Content-Encoding: aes128gcm\x00\x01")[:16]
    nonce = push._hmac(prk, b"Content-Encoding: nonce\x00\x01")[:12]
    return AESGCM(key).decrypt(nonce, sealed, None).rstrip(b"\x00")[:-1]


def test_an_alert_is_locked_as_rfc_8291s_example_is():
    body = push.lock(PLAIN, THEIRS, AUTH, salt=b(SALT), once=push.load_private(ONCE_PRIVATE))
    assert push._b64(body) == LOCKED
    assert open_with(THEIRS_PRIVATE, AUTH, body) == PLAIN


def test_the_framing_is_rfc_8188s_own_example():
    body = push.seal(b"I am the walrus", b("I1BsxtFttlv3u_Oo94xnmw"), b("yqdlZ-tYemfogSmv7Ws5PQ"), b"")
    assert push._b64(body) == "I1BsxtFttlv3u_Oo94xnmwAAEAAA-NAVub2qFgBEuQKRapoZu-IxkIva3MEB1PD-ly8Thjg"


def test_no_two_alerts_are_locked_alike():
    first, second = push.lock(PLAIN, THEIRS, AUTH), push.lock(PLAIN, THEIRS, AUTH)
    assert first[:16] != second[:16] and first[21:86] != second[21:86]
    assert open_with(THEIRS_PRIVATE, AUTH, second) == PLAIN


def _verify(header: str) -> tuple[dict, dict]:
    token, key = header.removeprefix("vapid t=").split(", k=")
    head, claims, signature = token.split(".")
    raw = b(signature)
    ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), b(key)).verify(
        encode_dss_signature(int.from_bytes(raw[:32], "big"), int.from_bytes(raw[32:], "big")),
        f"{head}.{claims}".encode(),
        ec.ECDSA(hashes.SHA256()),
    )
    return json.loads(b(head)), json.loads(b(claims))


def test_the_check_of_a_signature_reads_rfc_8292s_own_example():
    # §2.4, whole: so what `_verify` accepts below is what the standard means.
    head, claims = _verify(
        "vapid t=eyJ0eXAiOiJKV1QiLCJhbGciOiJFUzI1NiJ9.eyJhdWQiOiJodHRwczovL3"
        "B1c2guZXhhbXBsZS5uZXQiLCJleHAiOjE0NTM1MjM3NjgsInN1YiI6Im1ha"
        "Wx0bzpwdXNoQGV4YW1wbGUuY29tIn0.i3CYb7t4xfxCDquptFOepC9GAu_H"
        "LGkMlMuCGSK2rpiUfnK9ojFwDXb1JrErtmysazNjjvW2L9OkSSHzvoD1oA, "
        "k=BA1Hxzyi1RUM1b5wjxsn7nGxAszw2u61m164i3MrAIxHF6YK5h4SDYic-dRuU_RCPCfA5aq9ojSwk5Y2EmClBPs"
    )
    assert head == {"typ": "JWT", "alg": "ES256"}
    assert claims == {"aud": "https://push.example.net", "exp": 1453523768, "sub": "mailto:push@example.com"}


def test_a_signature_names_the_service_the_contact_and_half_a_day_and_is_used_again():
    public, private = push.new_pair()
    signer = Signer(private, "mailto:push@example.com")
    assert signer.public == public and push.is_public(public) and not push.is_public(private)
    said = signer.authorization("fcm.googleapis.com", 1_000_000)
    head, claims = _verify(said)
    assert head == {"typ": "JWT", "alg": "ES256"}
    assert claims == {
        "aud": "https://fcm.googleapis.com",
        "exp": 1_000_000 + 12 * 3600,
        "sub": "mailto:push@example.com",
    }
    # Apple asks for no new one within the hour; each service has its own.
    assert signer.authorization("fcm.googleapis.com", 1_000_000 + 3 * 3600) == said
    assert signer.authorization("web.push.apple.com", 1_000_000) != said
    later = signer.authorization("fcm.googleapis.com", 1_000_000 + 6 * 3600)
    assert _verify(later)[1]["exp"] == 1_000_000 + 18 * 3600
    assert private not in repr(signer)


GOOD = [
    "https://fcm.googleapis.com/fcm/send/abc:DEF-_123",
    "https://fcm.googleapis.com:443/wp/abc",
    "https://jmt17.google.com/fcm/send/abc",
    "https://updates.push.services.mozilla.com/wpush/v2/gAAAA",
    "https://web.push.apple.com/QOabc",
    "https://wns2-by3p.notify.windows.com/w/?token=BQYAAA%2b%2fx",
]
BAD = [
    # by http, and by nothing
    "http://fcm.googleapis.com/fcm/send/abc",
    "HTTPS://fcm.googleapis.com/fcm/send/abc",
    "//fcm.googleapis.com/fcm/send/abc",
    "",
    # a private host, this machine, a cloud's own
    "https://localhost/x",
    "https://127.0.0.1/x",
    "https://[::1]/x",
    "https://10.0.0.5/x",
    "https://169.254.169.254/latest/meta-data",
    "https://covey-keep-db-dev/x",
    # a login in it
    "https://user:pass@fcm.googleapis.com/fcm/send/abc",
    "https://fcm.googleapis.com@evil.example/x",
    "https://@fcm.googleapis.com/x",
    # another port, another host, a host that only ends or begins alike
    "https://fcm.googleapis.com:8443/fcm/send/abc",
    "https://fcm.googleapis.com:/fcm/send/abc",
    "https://evil.example/fcm.googleapis.com",
    "https://fcm.googleapis.com.evil.example/x",
    "https://evilfcm.googleapis.com/x",
    "https://storage.googleapis.com/x",
    "https://evilpush.apple.com/x",
    "https://push.apple.com/x",
    "https://.push.apple.com/x",
    "https://a..push.apple.com/x",
    "https://notify.windows.com.evil.example/x",
    "https://FCM.googleapis.com/x",
    "https://fcm.googleapis.com./x",
    # a backslash, a space, a line's end, a fragment, no path, a letter that isn't
    "https://fcm.googleapis.com\\@evil.example/x",
    "https://fcm.googleapis.com/a b",
    "https://fcm.googleapis.com/a\r\nX: y",
    "https://fcm.googleapis.com/a\n",
    "https://fcm.googleapis.com/x#y",
    "https://fcm.googleapis.com",
    "https://fcm.googleapis.com/",
    "https://fcm.googleapis.com?x",
    "https://fcm.googleapis.com/\u212a",
    "https://fcm.googleapis.com/" + "a" * 2048,
]


@pytest.mark.parametrize("address", GOOD)
def test_an_address_at_a_browser_makers_service_is_taken_as_it_is(address):
    assert check_address(address) == address


@pytest.mark.parametrize("address", BAD)
def test_an_address_anywhere_else_is_refused_and_never_repeated_or_called(address, monkeypatch):
    with pytest.raises(Unsendable) as refused:
        check_address(address)
    if address:
        assert address not in str(refused.value)

    # Asked again before anything is called: a row the rule has moved past.
    def called(*args, **kwargs):
        raise AssertionError("called")

    monkeypatch.setattr(http.client, "HTTPSConnection", called)
    answer = push.send(address, THEIRS, AUTH, b"{}", signer=SIGNER, ttl=60, urgent=True)
    assert answer == push.Answer(Outcome.GONE)


@pytest.mark.parametrize(
    "p256dh, auth",
    [
        (THEIRS[:-2], AUTH),
        ("A" * 87, AUTH),  # 65 bytes, and no point
        (THEIRS.replace("BC", "BD", 1), AUTH),  # 65 bytes, off the curve
        ("", AUTH),
        (THEIRS + "!", AUTH),
        (THEIRS, AUTH[:-2]),
        (THEIRS, ""),
        (THEIRS, "é" * 22),
    ],
)
def test_keys_nothing_can_be_locked_with_are_refused(p256dh, auth):
    with pytest.raises(Unsendable) as refused:
        check_keys(p256dh, auth)
    assert str(refused.value) == "not a device's key"


def test_keys_are_kept_in_one_spelling():
    assert check_keys(THEIRS + "=", AUTH + "==") == (THEIRS, AUTH)


# --- the carrying


SIGNER = Signer(push.new_pair()[1], "mailto:push@example.com")
ADDRESS = "https://fcm.googleapis.com/fcm/send/not-a-real-device"


class Service:
    """A pretend push service on this machine: what it heard, and what it says."""

    def __init__(self):
        self.heard: list[tuple[str, dict, bytes]] = []
        self.status, self.headers = 201, {}
        outer = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                body = self.rfile.read(int(self.headers["Content-Length"]))
                outer.heard.append((self.path, dict(self.headers), body))
                self.send_response(outer.status)
                for name, value in outer.headers.items():
                    self.send_header(name, value)
                self.send_header("Content-Length", "0")
                self.end_headers()

            def log_message(self, *args):
                pass

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()


@pytest.fixture
def service(monkeypatch):
    it = Service()
    hosts = []

    def connect(host, *, timeout, context):
        # What the real one would be given, and a plain socket in its place.
        assert context.check_hostname and context.verify_mode.name == "CERT_REQUIRED"
        hosts.append(host)
        return http.client.HTTPConnection("127.0.0.1", it.server.server_port, timeout=timeout)

    monkeypatch.setattr(http.client, "HTTPSConnection", connect)
    it.hosts = hosts
    yield it
    it.server.shutdown()
    it.server.server_close()


def carry(**over):
    given = dict(signer=SIGNER, ttl=3600, urgent=True) | over
    return push.send(ADDRESS, THEIRS, AUTH, b'{"title":"The Lees"}', **given)


def test_one_post_with_what_the_standards_ask_and_nothing_readable(service):
    assert carry() == push.Answer(Outcome.SENT, 201)
    ((path, headers, body),) = service.heard
    assert service.hosts == ["fcm.googleapis.com"] and path == "/fcm/send/not-a-real-device"
    assert headers["TTL"] == "3600" and headers["Urgency"] == "high"
    assert headers["Content-Encoding"] == "aes128gcm"
    assert _verify(headers["Authorization"])[1]["aud"] == "https://fcm.googleapis.com"
    assert b"The Lees" not in body and open_with(THEIRS_PRIVATE, AUTH, body) == b'{"title":"The Lees"}'
    carry(urgent=False)
    assert service.heard[1][1]["Urgency"] == "normal"


@pytest.mark.parametrize(
    "status, headers, expected",
    [
        (200, {}, push.Answer(Outcome.SENT, 200)),
        (404, {}, push.Answer(Outcome.GONE, 404)),
        (410, {}, push.Answer(Outcome.GONE, 410)),
        (429, {"Retry-After": "120"}, push.Answer(Outcome.WAIT, 429, 120)),
        (429, {}, push.Answer(Outcome.WAIT, 429, None)),
        (429, {"Retry-After": "Sat, 26 Dec 2026 10:00:00 GMT"}, push.Answer(Outcome.WAIT, 429, None)),
        (503, {"Retry-After": "30"}, push.Answer(Outcome.WAIT, 503, 30)),
        (503, {}, push.Answer(Outcome.FAILED, 503)),
        (400, {}, push.Answer(Outcome.FAILED, 400)),
        (403, {}, push.Answer(Outcome.FAILED, 403)),
        (500, {}, push.Answer(Outcome.FAILED, 500)),
    ],
)
def test_what_a_service_answers(service, status, headers, expected):
    service.status, service.headers = status, headers
    assert carry() == expected


@pytest.mark.parametrize("status", [301, 302, 303, 307, 308])
def test_a_redirect_is_never_followed(service, status):
    elsewhere = Service()
    service.status = status
    service.headers = {"Location": f"http://127.0.0.1:{elsewhere.server.server_port}/secret"}
    assert carry() == push.Answer(Outcome.FAILED, status)
    assert len(service.heard) == 1 and elsewhere.heard == []
    elsewhere.server.shutdown()
    elsewhere.server.server_close()


def test_a_dead_service_is_a_failure_that_says_nothing(monkeypatch, caplog):
    caplog.set_level(logging.DEBUG)

    def connect(host, **_):
        return http.client.HTTPConnection("127.0.0.1", 9, timeout=0.2)

    monkeypatch.setattr(http.client, "HTTPSConnection", connect)
    assert carry() == push.Answer(Outcome.FAILED)
    assert "not-a-real-device" not in caplog.text


def test_an_alert_too_long_for_a_service_is_refused_here():
    push.lock(b"x" * push.MAX_PAYLOAD, THEIRS, AUTH)
    assert len(push.lock(b"x" * push.MAX_PAYLOAD, THEIRS, AUTH)) == 4096
    with pytest.raises(Unsendable):
        push.lock(b"x" * (push.MAX_PAYLOAD + 1), THEIRS, AUTH)

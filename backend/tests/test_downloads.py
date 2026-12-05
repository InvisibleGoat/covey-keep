"""CK-110 — Download: any photo you can see, at full size, one or several.

`POST /gatherings/{id}/media/downloads` mints one presigned GET of each
listed photograph's ARCHIVAL layer — the full-size copy, served for the first
time, and only as a download — to whoever can see the photo, within each
person's limit (services/download_limit.py). No network anywhere: botocore
presigns locally, and the conftest points the settings at a reserved TLD.

The load-bearing pins:
- THE AUDIENCE IS `_visible_media`, in the same WHERE: by seat on a live
  photograph (the host, a co-host, an invitee and a member shown the photos
  may; a member kept a surprise, the keeper by keeping and a stranger draw the
  gathering's 404, byte-identical to a missing gathering); a waiting photo for
  its uploader and the host alone; a binned one for its bin's holder alone; a
  destroyed, destroying, failed or unprocessed one, and another gathering's,
  `not_found` at its entry, one code that confirms nothing;
- THE BATCH: 1 to 100 ids, refused whole, a repeat refused at its second
  entry, an unknown field refused;
- THE LIMIT, after visibility: a request that would pass it is a 429
  `too_many_downloads` that mints nothing and records nothing, a refused
  request counts nothing, and the window passing lets the person go on;
- THE URLS: the archival key, in the request's order, from the published
  bucket, signed by the serve credential, PRESIGN_TTL long;
- NEVER LOGGED: no URL, signature, key, key id or media id in any record
  with the root logger at DEBUG, on the success path and every refusal;
- `GET /media/{id}/url?layer=archival` still refused, word for word.
"""

import dataclasses
import inspect
import logging
import urllib.parse
from datetime import datetime, timedelta, timezone
from uuid import UUID

import pytest
from sqlalchemy import select

from app.api import media as media_api
from app.api.media import ARCHIVAL_NOT_SERVED
from app.config import settings
from app.models import MediaLayer, MediaStatus, Person, PublicationState
from app.services import download_limit
from app.services.storage import PRESIGN_TTL, published_key
from tests.test_co_hosts import _co_hosted
from tests.test_gatherings import _create, _signed_in_headers
from tests.test_group_gatherings import _create_in_group
from tests.test_group_gatherings import _photograph as _group_photograph
from tests.test_group_membership import CO_ADMIN, _add_member, _cast as _group_cast, _person_id
from tests.test_media_reads import HOST, LAYER_SPECS, MISSING_ID, UPLOADER, _cast, _photograph, _url

SHOWN = "shown-the-photos@example.com"


def _now() -> datetime:
    return datetime.now(timezone.utc)


class Clock:
    """A monotonic clock a test moves by hand."""

    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


@pytest.fixture(autouse=True)
def fresh_limit(monkeypatch):
    """Every test starts with an empty store on a clock it can move, at the
    real limit; a test narrows the limit by replacing the store again."""
    clock = Clock()
    monkeypatch.setattr(download_limit, "store", download_limit.DownloadLimit(clock))
    return clock


async def _downloads(client, headers, gathering_id: str, media_ids: list[str]):
    return await client.post(
        f"/gatherings/{gathering_id}/media/downloads", json={"media_ids": media_ids}, headers=headers
    )


def _query(url: str) -> dict[str, str]:
    return dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query))


def _served(response) -> list[str]:
    assert response.status_code == 200, response.text
    return [item["media_id"] for item in response.json()["items"]]


def _not_found_at(response, index: int) -> None:
    assert response.status_code == 422, response.text
    (error,) = response.json()["detail"]
    assert error["loc"] == ["body", "media_ids", index], error
    assert error["code"] == "not_found", error
    assert error["msg"] == "no such photograph", error
    assert "items" not in response.json()


async def _gathering_404(client, headers, gathering_id: str, media_id: str) -> None:
    """The gathering's 404 on the route, byte-identical to a missing
    gathering's — what a caller outside the memory tier draws."""
    missing = await _downloads(client, headers, MISSING_ID, [media_id])
    refused = await _downloads(client, headers, gathering_id, [media_id])
    assert missing.status_code == refused.status_code == 404, refused.text
    assert refused.content == missing.content


async def _host_person(db_session_factory) -> UUID:
    async with db_session_factory() as db:
        return (await db.execute(select(Person.id).where(Person.email == HOST))).scalar_one()


# --- auth and the gathering ---------------------------------------------------


async def test_downloads_require_auth(client):
    response = await client.post(f"/gatherings/{MISSING_ID}/media/downloads", json={"media_ids": [MISSING_ID]})
    assert response.status_code == 401


async def test_a_missing_gathering_is_the_gatherings_404_before_any_id_is_read(
    client, capsys, db_session_factory
):
    cast = await _cast(client, capsys, db_session_factory)
    media_id = await _photograph(db_session_factory, cast, publication_state=PublicationState.LIVE)
    missing = await _downloads(client, cast.host, MISSING_ID, [media_id])
    detail = await client.get(f"/gatherings/{MISSING_ID}", headers=cast.host)
    assert missing.status_code == 404
    assert missing.content == detail.content


# --- the audience ---------------------------------------------------------------


async def test_a_live_photo_by_seat_on_a_standalone_gathering(client, capsys, db_session_factory):
    """The host, a co-host and an invitee may; the keeper by keeping and a
    stranger draw the gathering's 404, byte-identical to a missing one."""
    cast, _ = await _co_hosted(client, capsys, db_session_factory)
    live = await _photograph(db_session_factory, cast, publication_state=PublicationState.LIVE)
    for headers in (cast.host, cast.bystander, cast.uploader):  # host, co-host, invitee
        assert _served(await _downloads(client, headers, cast.gathering_id, [live])) == [live]
    for headers in (cast.keeper, cast.stranger):
        await _gathering_404(client, headers, cast.gathering_id, live)


async def test_a_live_photo_by_seat_on_a_groups_gathering(client, capsys, db_session_factory):
    """A member shown the photos may download them; a member kept a surprise
    — here the group's admin, who also KEEPS the group — draws the gathering's
    404, as a stranger does."""
    cast = await _group_cast(client, capsys, db_session_factory)
    shown = await _signed_in_headers(client, capsys, SHOWN)
    await _add_member(db_session_factory, cast.group_id, SHOWN)
    created = await _create_in_group(
        client,
        cast.member,
        cast.group_id,
        invited=[cast.co_admin_membership],
        left_out=[cast.admin_membership],
    )
    gathering_id = created["id"]
    co_admin_person = await _person_id(db_session_factory, CO_ADMIN)
    live = await _group_photograph(
        db_session_factory, gathering_id, co_admin_person, publication_state=PublicationState.LIVE
    )
    # The host (the member who made it), the invitee, and the member only
    # shown the photos.
    for headers in (cast.member, cast.co_admin, shown):
        assert _served(await _downloads(client, headers, gathering_id, [live])) == [live]
    for headers in (cast.admin, cast.stranger):
        await _gathering_404(client, headers, gathering_id, live)


async def test_a_member_shown_the_photos_cannot_download_a_waiting_one(client, capsys, db_session_factory):
    cast = await _group_cast(client, capsys, db_session_factory)
    shown = await _signed_in_headers(client, capsys, SHOWN)
    await _add_member(db_session_factory, cast.group_id, SHOWN)
    created = await _create_in_group(client, cast.member, cast.group_id, invited=[cast.co_admin_membership])
    gathering_id = created["id"]
    co_admin_person = await _person_id(db_session_factory, CO_ADMIN)
    waiting = await _group_photograph(
        db_session_factory, gathering_id, co_admin_person, publication_state=PublicationState.PENDING
    )
    _not_found_at(await _downloads(client, shown, gathering_id, [waiting]), 0)
    # Its uploader and the host may.
    assert _served(await _downloads(client, cast.co_admin, gathering_id, [waiting])) == [waiting]
    assert _served(await _downloads(client, cast.member, gathering_id, [waiting])) == [waiting]


async def test_a_waiting_photo_for_its_uploader_and_the_host_and_no_one_else(client, capsys, db_session_factory):
    cast, _ = await _co_hosted(client, capsys, db_session_factory)
    waiting = await _photograph(db_session_factory, cast, publication_state=PublicationState.PENDING)
    assert _served(await _downloads(client, cast.uploader, cast.gathering_id, [waiting])) == [waiting]
    assert _served(await _downloads(client, cast.host, cast.gathering_id, [waiting])) == [waiting]
    # A co-host is not an approver.
    _not_found_at(await _downloads(client, cast.bystander, cast.gathering_id, [waiting]), 0)


async def test_a_binned_photo_for_its_bins_holder_alone(client, capsys, db_session_factory):
    cast, _ = await _co_hosted(client, capsys, db_session_factory)
    # The uploader's own bin.
    own_bin = await _photograph(
        db_session_factory,
        cast,
        publication_state=PublicationState.REMOVED,
        removed_at=_now() - timedelta(days=1),
        removed_by_person_id=cast.uploader_person_id,
    )
    assert _served(await _downloads(client, cast.uploader, cast.gathering_id, [own_bin])) == [own_bin]
    _not_found_at(await _downloads(client, cast.host, cast.gathering_id, [own_bin]), 0)
    # The gathering's bin: the host removed it.
    gathering_bin = await _photograph(
        db_session_factory,
        cast,
        publication_state=PublicationState.REMOVED,
        removed_at=_now() - timedelta(days=1),
        removed_by_person_id=await _host_person(db_session_factory),
    )
    for headers in (cast.host, cast.bystander):
        assert _served(await _downloads(client, headers, cast.gathering_id, [gathering_bin])) == [gathering_bin]
    _not_found_at(await _downloads(client, cast.uploader, cast.gathering_id, [gathering_bin]), 0)
    # Past the bin's window, nobody.
    expired = await _photograph(
        db_session_factory,
        cast,
        publication_state=PublicationState.REMOVED,
        removed_at=_now() - timedelta(days=31),
        removed_by_person_id=cast.uploader_person_id,
    )
    _not_found_at(await _downloads(client, cast.uploader, cast.gathering_id, [expired]), 0)


async def test_a_photo_that_is_not_ready_is_not_found(client, capsys, db_session_factory):
    """Destroyed, being destroyed, failed, and not yet processed: each
    `not_found` at its entry for its own uploader, the same words as a
    missing id — the batch confirms nothing about a rung."""
    cast = await _cast(client, capsys, db_session_factory)
    ready = await _photograph(db_session_factory, cast, publication_state=PublicationState.LIVE)
    for status in (
        MediaStatus.DESTROYED,
        MediaStatus.DESTROYING,
        MediaStatus.FAILED,
        MediaStatus.PROCESSING,
        MediaStatus.UPLOADED,
    ):
        other = await _photograph(db_session_factory, cast, status=status, publication_state=PublicationState.LIVE)
        _not_found_at(await _downloads(client, cast.uploader, cast.gathering_id, [ready, other]), 1)
    missing = await _downloads(client, cast.uploader, cast.gathering_id, [ready, MISSING_ID])
    _not_found_at(missing, 1)


async def test_another_gatherings_photo_is_not_found_even_where_its_caller_can_see_it(
    client, capsys, db_session_factory
):
    cast = await _cast(client, capsys, db_session_factory)
    ours = await _photograph(db_session_factory, cast, publication_state=PublicationState.LIVE)
    other_gathering = await _create(client, cast.host, title="Another")
    theirs = await _photograph(
        db_session_factory,
        dataclasses.replace(cast, gathering_id=other_gathering["id"]),
        publication_state=PublicationState.LIVE,
    )
    # The host sees both, each in its own gathering.
    assert _served(await _downloads(client, cast.host, other_gathering["id"], [theirs])) == [theirs]
    _not_found_at(await _downloads(client, cast.host, cast.gathering_id, [ours, theirs]), 1)


# --- the batch -------------------------------------------------------------------


async def test_the_batch_is_one_to_a_hundred_ids_and_a_repeat_is_refused_at_its_second_entry(
    client, capsys, db_session_factory
):
    cast = await _cast(client, capsys, db_session_factory)
    a = await _photograph(db_session_factory, cast, publication_state=PublicationState.LIVE)
    b = await _photograph(db_session_factory, cast, publication_state=PublicationState.LIVE)
    assert media_api.MAX_DOWNLOAD_BATCH == 100

    empty = await _downloads(client, cast.host, cast.gathering_id, [])
    assert empty.status_code == 422
    assert [e["loc"] for e in empty.json()["detail"]] == [["body", "media_ids"]]
    over = await _downloads(client, cast.host, cast.gathering_id, [MISSING_ID] * 101)
    assert over.status_code == 422
    assert [e["loc"] for e in over.json()["detail"]] == [["body", "media_ids"]]
    extra = await client.post(
        f"/gatherings/{cast.gathering_id}/media/downloads",
        json={"media_ids": [a], "layer": "web"},
        headers=cast.host,
    )
    assert extra.status_code == 422

    repeat = await _downloads(client, cast.host, cast.gathering_id, [a, b, a])
    assert repeat.status_code == 422, repeat.text
    (error,) = repeat.json()["detail"]
    assert error["loc"] == ["body", "media_ids", 2]
    assert error["code"] == "duplicate"
    # A refused batch counts nothing against the limit.
    assert download_limit.store.held(await _person_id_of(db_session_factory, HOST)) == 0


async def _person_id_of(db_session_factory, address: str) -> UUID:
    async with db_session_factory() as db:
        return (await db.execute(select(Person.id).where(Person.email == address))).scalar_one()


# --- the urls ---------------------------------------------------------------------


async def test_each_url_is_a_presigned_get_of_the_archival_layer_in_the_requests_order(
    client, capsys, db_session_factory
):
    cast = await _cast(client, capsys, db_session_factory)
    ids = [await _photograph(db_session_factory, cast, publication_state=PublicationState.LIVE) for _ in range(3)]
    order = [ids[2], ids[0], ids[1]]
    response = await _downloads(client, cast.uploader, cast.gathering_id, order)
    assert response.status_code == 200, response.text
    items = response.json()["items"]
    assert [item["media_id"] for item in items] == order
    content_type, size, _ = LAYER_SPECS[MediaLayer.ARCHIVAL]
    for item in items:
        assert set(item) == {"media_id", "url", "content_type", "size_bytes", "expires_in"}
        assert item["content_type"] == content_type and item["size_bytes"] == size
        assert item["expires_in"] == int(PRESIGN_TTL.total_seconds())
        parts = urllib.parse.urlsplit(item["url"])
        query = _query(item["url"])
        assert parts.path == f"/{settings.r2_bucket_published}/{published_key(UUID(item['media_id']), MediaLayer.ARCHIVAL)}"
        assert query["X-Amz-Credential"].startswith(settings.r2_serve_access_key_id + "/")
        assert query["X-Amz-Expires"] == str(int(PRESIGN_TTL.total_seconds()))
        assert "X-Amz-Signature" in query
        assert settings.r2_bucket_quarantine not in item["url"]
        assert "/web" not in parts.path and "/thumbnail" not in parts.path


async def test_viewing_still_never_reads_the_full_size_copy(client, capsys, db_session_factory):
    """`/url?layer=archival` is refused word for word, as before — the
    covers' routes read the same string."""
    cast = await _cast(client, capsys, db_session_factory)
    media_id = await _photograph(db_session_factory, cast, publication_state=PublicationState.LIVE)
    refused = await _url(client, cast.uploader, media_id, "archival")
    assert refused.status_code == 422
    assert refused.json()["detail"][0]["msg"] == ARCHIVAL_NOT_SERVED
    assert media_api.SERVABLE_LAYERS == frozenset({MediaLayer.WEB, MediaLayer.THUMBNAIL})


# --- the limit --------------------------------------------------------------------


async def test_the_limit_refuses_a_request_that_would_pass_it_and_mints_nothing(
    client, capsys, db_session_factory, monkeypatch
):
    clock = Clock()
    monkeypatch.setattr(download_limit, "store", download_limit.DownloadLimit(clock, per_hour=3))
    cast = await _cast(client, capsys, db_session_factory)
    ids = [await _photograph(db_session_factory, cast, publication_state=PublicationState.LIVE) for _ in range(3)]
    uploader = await _person_id_of(db_session_factory, UPLOADER)

    assert len(_served(await _downloads(client, cast.uploader, cast.gathering_id, ids[:2]))) == 2
    assert download_limit.store.held(uploader) == 2
    refused = await _downloads(client, cast.uploader, cast.gathering_id, ids[:2])
    assert refused.status_code == 429, refused.text
    assert refused.json()["detail"]["code"] == "too_many_downloads"
    assert "items" not in refused.json() and "X-Amz" not in refused.text
    # Refused whole, and recorded nothing.
    assert download_limit.store.held(uploader) == 2
    # One more fits exactly.
    assert len(_served(await _downloads(client, cast.uploader, cast.gathering_id, ids[2:]))) == 1
    assert (await _downloads(client, cast.uploader, cast.gathering_id, ids[:1])).status_code == 429
    # Another person has their own count.
    assert len(_served(await _downloads(client, cast.host, cast.gathering_id, ids[:3]))) == 3
    # The window passes, and the person may go on.
    clock.now += download_limit.DOWNLOAD_WINDOW
    assert len(_served(await _downloads(client, cast.uploader, cast.gathering_id, ids[:2]))) == 2


async def test_the_limit_is_asked_only_after_every_id_is_found(client, capsys, db_session_factory, monkeypatch):
    clock = Clock()
    monkeypatch.setattr(download_limit, "store", download_limit.DownloadLimit(clock, per_hour=1))
    cast = await _cast(client, capsys, db_session_factory)
    ready = await _photograph(db_session_factory, cast, publication_state=PublicationState.LIVE)
    # Over the limit AND naming a missing id: the 422, which confirms the
    # limit nothing and records nothing.
    _not_found_at(await _downloads(client, cast.uploader, cast.gathering_id, [ready, MISSING_ID]), 1)
    assert download_limit.store.held(await _person_id_of(db_session_factory, UPLOADER)) == 0
    assert len(_served(await _downloads(client, cast.uploader, cast.gathering_id, [ready]))) == 1


def test_the_store_checks_and_records_together_per_person_and_forgets_after_the_window():
    clock = Clock()
    store = download_limit.DownloadLimit(clock, per_hour=10)
    a, b = UUID(int=1), UUID(int=2)
    assert download_limit.DOWNLOAD_LINKS_PER_HOUR == 1000
    assert download_limit.DOWNLOAD_WINDOW == 3600.0
    assert store.take(a, 6) is True
    assert store.take(a, 5) is False  # 6 + 5 > 10: refused, and recorded nothing
    assert store.held(a) == 6
    assert store.take(a, 4) is True  # 6 + 4 == 10: passes
    assert store.held(a) == 10
    assert store.take(a, 1) is False
    assert store.take(b, 10) is True
    clock.now += 1800
    assert store.take(a, 1) is False
    clock.now += 1800  # the first record is an hour old
    assert store.held(a) == 0
    assert store.take(a, 10) is True
    clock.now += download_limit.DOWNLOAD_WINDOW
    assert store.held(a) == 0 and store.held(b) == 0
    assert store.people() == 0  # a person with nothing in the window is forgotten


def test_the_store_writes_nothing_down():
    """No logger, no database, no file: the count lives in the process's
    memory alone and goes with a restart (the chat_typing shape)."""
    source = inspect.getsource(download_limit)
    code = "\n".join(line for line in source.splitlines() if not line.lstrip().startswith("#"))
    for banned in ("import logging", "getLogger", "sqlalchemy", "open(", "app.db", "print("):
        assert banned not in code, banned
    # The check and the record run with no await between them.
    assert "async " not in code and "await " not in code


# --- never logged -----------------------------------------------------------------


async def test_a_download_leaks_nothing_to_the_log_even_at_debug(client, capsys, db_session_factory, caplog, monkeypatch):
    clock = Clock()
    monkeypatch.setattr(download_limit, "store", download_limit.DownloadLimit(clock, per_hour=2))
    cast = await _cast(client, capsys, db_session_factory)
    ids = [await _photograph(db_session_factory, cast, publication_state=PublicationState.LIVE) for _ in range(2)]
    caplog.clear()
    with caplog.at_level(logging.DEBUG):
        served = await _downloads(client, cast.uploader, cast.gathering_id, ids)
        assert served.status_code == 200
        assert (await _downloads(client, cast.uploader, cast.gathering_id, ids)).status_code == 429
        assert (await _downloads(client, cast.uploader, cast.gathering_id, [ids[0], MISSING_ID])).status_code == 422
        assert (await _downloads(client, cast.stranger, cast.gathering_id, ids)).status_code == 404
        assert (await _downloads(client, cast.uploader, cast.gathering_id, [ids[0], ids[0]])).status_code == 422
    text = caplog.text
    urls = [item["url"] for item in served.json()["items"]]
    assert len(urls) == 2
    for url in urls:
        assert url not in text
        assert _query(url)["X-Amz-Signature"] not in text
    assert settings.r2_serve_access_key_id not in text
    assert "X-Amz" not in text and "Signature:" not in text
    for media_id in ids:
        assert media_id not in text
        for layer in MediaLayer:
            assert published_key(UUID(media_id), layer) not in text

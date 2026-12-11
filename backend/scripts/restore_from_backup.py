"""Put photos back from their backups (CK-114; Steven's decision of 2026-12-10,
WON 1.427.0).

Every photo's print-size (archival) layer has a copy in a private backup
bucket, written before the photo goes `ready` and deleted with it. The copy is
for CoveyKeep's own failures — a dashboard slip that empties the published
bucket, an incident, a damaged object — never a person's: a photo someone
deleted has no backup. This script reads the backups against the database and
the published bucket, and puts back what is missing.

Run it in the WORKER's Shell, because the worker alone holds the backup
bucket's key:

    Render dashboard -> covey-keep-worker (or covey-keep-worker-prod) -> Shell
    cd ~/project/src/backend && python scripts/restore_from_backup.py

    python scripts/restore_from_backup.py              # --check, the default
    python scripts/restore_from_backup.py --check
    python scripts/restore_from_backup.py --apply --media <id> [--media <id> ...]
    python scripts/restore_from_backup.py --apply --all-missing

--check CHANGES NOTHING. It lists both buckets' photograph keys (one request a
thousand keys) and reads the `ready` photos, and reports counts and ids:

  - the ready photos missing a published layer;
  - the ready photos a published layer of which has a stored size that
    differs from the record (a restore that died before its commit);
  - the ready photos missing their backup;
  - the ready photos waiting for a backup (`backed_up_at` NULL): the worker's
    backup pass copies them, a batch at a time;
  - the backups with no ready photo — "in flight" when the worker holds the
    photo (uploaded, processing or destroying: it settles them), and
    ORPHANS otherwise (the photo destroyed, failed, or gone), which must be 0;
  - the ready photos that cannot be put back: a layer and the backup missing.

It exits 0 when nothing is missing and nothing is orphaned (photos waiting for
the pass are counted, and are not a finding), 3 when it found something.

--apply asks once, `y`, before writing anything, then for each photo, holding
its row (`SELECT ... FOR UPDATE`, the order the worker takes: the photo, then
its gathering), so a deletion waits for it or is seen by it:

  - the ARCHIVAL layer is put back as the backup's bytes, unchanged;
  - the WEB and THUMBNAIL layers are rendered again from those bytes through
    the photographs' own path (processing.render_cover_layers, which renders
    exactly those two);
  - each restored layer's `media_derivatives.size_bytes`, and its gathering's
    `total_bytes` by the difference, in ONE transaction for the photo — so
    the verifier's two count invariants hold after a restore;
  - a photo whose backup is missing but whose print-size copy is there has
    its stamp cleared, so the worker's backup pass copies it again: that is
    how a lost backup heals. Run --apply again once the pass has run, for a
    photo that also lost a layer.

It never touches `photo_count`, `status`, a publication state or a word, and
never a photo that is not `ready` — never a destroyed photo's anything. It
prints counts and ids alone: never a key, a URL or the database's address.
Output is ASCII, as the other operator scripts'.

Exit code: 0 done (or nothing to do), 1 failed, 2 refused (arguments that
make no sense, or no `y`), 3 something found, or left as it was.
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Optional
from uuid import UUID

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy import select, update  # noqa: E402
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine  # noqa: E402

from app.brand import PRODUCT_NAME  # noqa: E402
from app.config import WorkerSettings  # noqa: E402
from app.models import Gathering, Media, MediaDerivative, MediaLayer, MediaStatus  # noqa: E402
from app.services import processing, storage  # noqa: E402

OK, FAILED, REFUSED, FOUND = 0, 1, 2, 3

# At most this many ids on a line; the count is always whole.
SHOWN_IDS = 100

# The rungs on which the worker still holds a photo: a backup beside one of
# these is IN FLIGHT (written before `ready`, or owed a destruction), never
# an orphan.
IN_FLIGHT = (MediaStatus.UPLOADED, MediaStatus.PROCESSING, MediaStatus.DESTROYING)

SHOWN_LAYERS = (MediaLayer.WEB, MediaLayer.THUMBNAIL)


# --- the store, through the worker's client alone (storage.py) -----------------
# Plain blocking calls, run off the event loop; the tests stub these names.


def _list_published(client) -> dict[str, int]:
    return storage.list_published_objects(client)


def _list_backup(client) -> dict[str, int]:
    return storage.list_backup_objects(client)


def _head_published(client, key: str) -> Optional[int]:
    return storage.head_published_object(client, key=key)


def _head_backup(client, key: str) -> Optional[int]:
    return storage.head_backup_object(client, key=key)


def _read_backup(client, key: str) -> bytes:
    return storage.read_backup_object(client, key=key)


def _put_published(client, key: str, body: bytes, content_type: str, storage_class: str) -> None:
    storage.put_published_object(client, key=key, body=body, content_type=content_type, storage_class=storage_class)


async def _store(name: str, *args):
    # Looked up by name at the call, so a stub on the module is the one called.
    return await asyncio.to_thread(globals()[name], *args)


# --- --check -------------------------------------------------------------------


@dataclass
class Findings:
    ready: int = 0
    missing_layers: dict[UUID, list[MediaLayer]] = field(default_factory=dict)
    size_mismatch: dict[UUID, list[MediaLayer]] = field(default_factory=dict)
    missing_backup: list[UUID] = field(default_factory=list)
    unstamped: list[UUID] = field(default_factory=list)
    in_flight: list[UUID] = field(default_factory=list)
    orphans: list[str] = field(default_factory=list)
    unrecoverable: list[UUID] = field(default_factory=list)

    @property
    def stamped_without_backup(self) -> list[UUID]:
        waiting = set(self.unstamped)
        return [media_id for media_id in self.missing_backup if media_id not in waiting]

    @property
    def whole(self) -> bool:
        return not (self.missing_layers or self.size_mismatch or self.orphans or self.stamped_without_backup)


def _media_id_of(key: str) -> Optional[UUID]:
    """The photo a backup key names — `media/<id>/archival` — or None for a
    key that names none."""
    parts = key.split("/")
    if len(parts) != 3 or parts[0] != "media" or parts[2] != MediaLayer.ARCHIVAL.value:
        return None
    try:
        return UUID(parts[1])
    except ValueError:
        return None


async def _ready_now(session_factory, media_ids) -> set[UUID]:
    if not media_ids:
        return set()
    async with session_factory() as db:
        return set(
            (
                await db.scalars(
                    select(Media.id).where(Media.id.in_(list(media_ids)), Media.status == MediaStatus.READY)
                )
            ).all()
        )


async def check(session_factory, client) -> Findings:
    """Read the ready photos, then both buckets' listings, and compare. The
    database is read FIRST: a photo ready at that read has its objects
    written already (they are written before `ready`), so the listings after
    it see them unless the photo was destroyed meanwhile — which a second
    read of the findings rules out, as a second look rules out a backup
    whose photo went ready after the first read."""
    async with session_factory() as db:
        rows = (
            await db.execute(
                select(
                    Media.id,
                    Media.backed_up_at,
                    MediaDerivative.layer,
                    MediaDerivative.storage_key,
                    MediaDerivative.size_bytes,
                )
                .outerjoin(MediaDerivative, MediaDerivative.media_id == Media.id)
                .where(Media.status == MediaStatus.READY)
                .order_by(Media.created_at, Media.id, MediaDerivative.layer)
            )
        ).all()
    published = await _store("_list_published", client)
    backups = await _store("_list_backup", client)

    photos: dict[UUID, tuple[Optional[object], list[tuple[MediaLayer, str, int]]]] = {}
    for media_id, stamp, layer, key, size in rows:
        photos.setdefault(media_id, (stamp, []))
        if layer is not None:
            photos[media_id][1].append((layer, key, size))

    found = Findings(ready=len(photos))
    for media_id, (stamp, layers) in photos.items():
        missing = [layer for layer, key, _size in layers if key not in published]
        mismatch = [layer for layer, key, size in layers if key in published and published[key] != size]
        has_backup = storage.backup_key(media_id) in backups
        if missing:
            found.missing_layers[media_id] = missing
            if not has_backup:
                found.unrecoverable.append(media_id)
        if mismatch:
            found.size_mismatch[media_id] = mismatch
        if not has_backup:
            found.missing_backup.append(media_id)
        if stamp is None:
            found.unstamped.append(media_id)

    # A second look at the missing: a photo destroyed since the first read
    # had its objects deleted on purpose.
    still = await _ready_now(session_factory, set(found.missing_layers) | set(found.size_mismatch))
    found.missing_layers = {m: v for m, v in found.missing_layers.items() if m in still}
    found.size_mismatch = {m: v for m, v in found.size_mismatch.items() if m in still}
    found.unrecoverable = [m for m in found.unrecoverable if m in still]

    unmatched = {key: _media_id_of(key) for key in sorted(backups) if _media_id_of(key) not in photos}
    if unmatched:
        ids = [m for m in unmatched.values() if m is not None]
        async with session_factory() as db:
            statuses = dict((await db.execute(select(Media.id, Media.status).where(Media.id.in_(ids)))).all()) if ids else {}
        for key, media_id in unmatched.items():
            status = statuses.get(media_id) if media_id is not None else None
            if status in IN_FLIGHT:
                found.in_flight.append(media_id)
            elif status is MediaStatus.READY:
                continue  # went ready after the first read: it has its backup
            elif await _store("_head_backup", client, key) is not None:
                found.orphans.append(str(media_id) if media_id is not None else "a key that names no photo")
    return found


def _ids(values) -> str:
    shown = [str(value) for value in list(values)[:SHOWN_IDS]]
    more = len(values) - len(shown)
    return " ".join(shown) + (f" ... and {more} more" if more > 0 else "")


def report_lines(found: Findings) -> list[str]:
    lines = [f"  ready photos: {found.ready}"]

    def line(label, values):
        lines.append(f"  {label}: {len(values)}")
        if values:
            lines.append(f"    {_ids(values)}")

    line("missing a published layer", list(found.missing_layers))
    line("a layer's stored size differs from the record", list(found.size_mismatch))
    line("missing their backup", found.missing_backup)
    line("waiting for a backup (backed_up_at is NULL)", found.unstamped)
    lines.append(
        f"  backups with no ready photo: {len(found.in_flight) + len(found.orphans)} "
        f"(in flight on the worker: {len(found.in_flight)}; orphans: {len(found.orphans)}, which must be 0)"
    )
    if found.orphans:
        lines.append(f"    orphans: {_ids(found.orphans)}")
    line("cannot be put back (a layer and its backup both missing)", found.unrecoverable)
    return lines


# --- --apply -------------------------------------------------------------------


@dataclass
class Restored:
    outcome: str  # restored, whole, reopened, no_backup, not_ready, unreadable
    layers: list[MediaLayer] = field(default_factory=list)
    corrected: list[MediaLayer] = field(default_factory=list)
    moved: int = 0


async def restore_one(session_factory, client, media_id: UUID) -> Restored:
    """Put one photo back, holding its row. See the module docstring."""
    async with session_factory() as db:
        held = (
            await db.execute(
                select(Media.gathering_id, Media.backed_up_at)
                .where(Media.id == media_id, Media.status == MediaStatus.READY)
                .with_for_update()
            )
        ).first()
        if held is None:
            await db.rollback()
            return Restored("not_ready")
        gathering_id, stamp = held
        derivatives = (
            await db.execute(select(MediaDerivative).where(MediaDerivative.media_id == media_id))
        ).scalars().all()
        present = {d.layer: await _store("_head_published", client, d.storage_key) for d in derivatives}
        backup_size = await _store("_head_backup", client, storage.backup_key(media_id))
        missing = [d for d in derivatives if present[d.layer] is None]

        result = Restored("whole")
        reopen = backup_size is None and stamp is not None and present.get(MediaLayer.ARCHIVAL) is not None
        if missing and backup_size is None:
            result = Restored("no_backup")
        elif missing:
            data = await _store("_read_backup", client, storage.backup_key(media_id))
            rendered = {}
            if any(d.layer in SHOWN_LAYERS for d in missing):
                try:
                    web, thumbnail = await asyncio.to_thread(processing.render_cover_layers, data)
                except processing.Undecodable:
                    await db.rollback()
                    return Restored("unreadable")
                rendered = {web.layer: web, thumbnail.layer: thumbnail}
            result = Restored("restored")
            for d in missing:
                if d.layer is MediaLayer.ARCHIVAL:
                    # The backup's bytes, unchanged: never decoded and encoded again.
                    body, content_type, storage_class = data, d.content_type, d.storage_class
                else:
                    r = rendered[d.layer]
                    body, content_type, storage_class = r.data, r.content_type, r.storage_class
                await _store("_put_published", client, d.storage_key, body, content_type, storage_class)
                result.moved += len(body) - d.size_bytes
                d.size_bytes = len(body)
                result.layers.append(d.layer)
        if result.outcome != "no_backup":
            # A layer present with another size than its record: a restore that
            # wrote and died before its commit. The record follows the object.
            for d in derivatives:
                size = present[d.layer]
                if d.layer not in result.layers and size is not None and size != d.size_bytes:
                    result.moved += size - d.size_bytes
                    d.size_bytes = size
                    result.corrected.append(d.layer)
        if result.moved:
            await db.execute(
                update(Gathering)
                .where(Gathering.id == gathering_id)
                .values(total_bytes=Gathering.total_bytes + result.moved)
                .execution_options(synchronize_session=False)
            )
        if reopen:
            # The backup is lost and the print-size copy is there: clear the
            # stamp, and the worker's backup pass writes the copy again.
            await db.execute(
                update(Media)
                .where(Media.id == media_id, Media.status == MediaStatus.READY)
                .values(backed_up_at=None)
                .execution_options(synchronize_session=False)
            )
            if result.outcome == "whole":
                result.outcome = "reopened"
        await db.commit()
        return result


def _say(media_id: UUID, result: Restored) -> str:
    names = ", ".join(layer.value for layer in result.layers)
    corrected = ", ".join(layer.value for layer in result.corrected)
    if result.outcome == "restored":
        line = f"  put back: {media_id} ({names}; the record moved by {result.moved} bytes)"
    elif result.outcome == "whole":
        line = f"  nothing missing: {media_id}"
    elif result.outcome == "reopened":
        line = f"  its backup is missing: {media_id}; the worker's backup pass will write it again"
    elif result.outcome == "no_backup":
        line = f"  left as it was: {media_id} is missing a layer and has no backup"
    elif result.outcome == "unreadable":
        line = f"  left as it was: {media_id}: its backup could not be read as a photo"
    else:
        line = f"  left alone: {media_id} is not a ready photo"
    if corrected:
        line += f"; the record of {corrected} corrected to the stored size"
    return line


# --- the command line ------------------------------------------------------------


class _Refused(Exception):
    pass


class _Parser(argparse.ArgumentParser):
    def error(self, message):  # never sys.exit from inside run()
        raise _Refused(message)


def _arguments(argv: list[str]):
    parser = _Parser(prog="restore_from_backup.py", add_help=False)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--media", action="append", default=[])
    parser.add_argument("--all-missing", action="store_true")
    args = parser.parse_args(argv)
    if args.check and args.apply:
        raise _Refused("--check and --apply cannot be asked together")
    if args.apply and bool(args.media) == args.all_missing:
        raise _Refused("--apply takes --media <id> (one or more) or --all-missing, and not both")
    if not args.apply and (args.media or args.all_missing):
        raise _Refused("--media and --all-missing go with --apply")
    try:
        ids = list(dict.fromkeys(UUID(value) for value in args.media))
    except ValueError:
        raise _Refused("a --media value is not a photo's id") from None
    return args, ids


async def run(
    argv: list[str],
    *,
    ask: Callable[[str], str] = input,
    session_factory=None,
    client=None,
) -> int:
    try:
        args, ids = _arguments(argv)
    except _Refused as exc:
        print(f"  refused: {exc}. Nothing was read or written.")
        return REFUSED

    engine = None
    if session_factory is None:
        # The worker's own settings: the database and the worker's key, and
        # nothing of the API's (this runs in a worker's Shell).
        settings = WorkerSettings()
        engine = create_async_engine(settings.database_url, hide_parameters=True)
        session_factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
        client = storage.worker_client(settings)
    try:
        if not args.apply:
            print(f"{PRODUCT_NAME}: photo backups, checked. Nothing changed.")
            found = await check(session_factory, client)
            for line in report_lines(found):
                print(line)
            return OK if found.whole else FOUND

        print(f"{PRODUCT_NAME}: put photos back from their backups")
        left = 0
        if args.all_missing:
            found = await check(session_factory, client)
            targets = list(
                dict.fromkeys(
                    [*found.missing_layers, *found.size_mismatch, *found.stamped_without_backup]
                )
            )
        else:
            ready = await _ready_now(session_factory, ids)
            targets = [media_id for media_id in ids if media_id in ready]
            for media_id in ids:
                if media_id not in ready:
                    print(f"  left alone: {media_id} is not a ready photo")
                    left += 1
        if not targets:
            print("  Nothing to put back. Nothing was written.")
            return FOUND if left else OK

        print(f"  photos to put back or check against their backups: {len(targets)}")
        print(f"    {_ids(targets)}")
        answer = ask("Type y to put them back, anything else to stop: ")
        if (answer or "").strip().lower() != "y":
            print("  refused: not confirmed. Nothing was written.")
            return REFUSED

        for media_id in targets:
            result = await restore_one(session_factory, client, media_id)
            print(_say(media_id, result))
            if result.outcome in ("no_backup", "unreadable", "not_ready"):
                left += 1
        print(f"  done: {len(targets) - left} photo(s) handled, {left} left as they were.")
        return FOUND if left else OK
    finally:
        if engine is not None:
            await engine.dispose()


def main() -> int:
    try:
        return asyncio.run(run(sys.argv[1:]))
    except (KeyboardInterrupt, EOFError):
        print("\n  refused: stopped. A photo already put back stays put back; nothing else was written.")
        return REFUSED
    except Exception as exc:  # noqa: BLE001 - the class alone; never its text
        fields = ""
        if hasattr(exc, "errors"):
            try:
                fields = ", ".join(".".join(str(part) for part in err["loc"]) for err in exc.errors())
            except Exception:  # noqa: BLE001 - the field names are a courtesy
                fields = ""
        print(
            f"  failed: {exc.__class__.__name__}"
            + (f" ({fields})" if fields else "")
            + ". Run it in a worker's Shell, where the worker's settings are set."
        )
        return FAILED


if __name__ == "__main__":
    raise SystemExit(main())

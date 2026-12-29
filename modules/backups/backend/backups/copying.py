"""One copy of the database, from the first row counted to its manifest
(`dev plans/contracts/backups.md` §2, steps 1 to 4), and what keeps the store
and the site's own list of copies in step.

`make` leaves nothing behind when it fails but a folder with no manifest,
which `clear` drops once it's old: only the manifest, written last, makes a
folder a copy.
"""

from __future__ import annotations

import contextlib
import json
import uuid
from contextlib import aclosing
from datetime import datetime, timedelta
from pathlib import Path

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from backups import dump, files, keep, manifest
from backups.files import Sessions
from backups.models import Copy, Erased
from backups.schemas import Settings
from backups.store import LEFT_BEHIND, SKEW, Store, get_sealed, put_sealed, short, stamp, unstamp
from kernel import clock, storage
from kernel.config import get_config
from kernel.version import __version__ as kernel_version

ERASED = "erased/"
#: How long the list keeps a try that failed.
KEEP_FAILED = timedelta(days=30)
GONE_FROM_STORE = "This copy isn't in the second store any more."


def module_versions(start: Path | None = None) -> dict[str, str]:
    """The site's modules and their versions, from the manifests copied in
    beside this one: `backend/modules/<id_>/module.json` in a site,
    `modules/<id>/module.json` in MechFrame's own repo."""
    package = (start or Path(__file__)).resolve().parent
    folder = package.parent if (package / "module.json").is_file() else package.parents[2]
    found = {}
    for path in sorted(folder.glob("*/module.json")):
        if not path.parent.name.startswith("_"):
            said = json.loads(path.read_text("utf-8"))
            found[str(said["id"])] = str(said["version"])
    return found


async def make(sessions: Sessions, store: Store, name: str) -> manifest.Manifest:
    """The copy called `name`, made and in the store."""
    # The site's own storage may be unreachable: that's no reason to go without a
    # copy of the database too, and the files' own run says what's wrong.
    with contextlib.suppress(storage.StorageError):
        await files.mark_gone(sessions, store)
    async with sessions() as db:
        await dump.begin_reading(db)
        found = await dump.facts(db)
        async with (
            store.upload(manifest.database_name(name), expected=found.bytes) as sending,
            aclosing(dump.dump(get_config().database_url, found)) as pieces,
        ):
            async for data in pieces:
                await sending.write(data)
    made = manifest.Manifest(
        name=name,
        made_at=found.made_at,
        kernel=kernel_version,
        modules=module_versions(),
        postgres=found.postgres,
        heads=found.heads,
        tables=found.tables,
        database_bytes=found.bytes,
        bytes=sending.size,
        sha256=sending.sha256,
    )
    await manifest.write(store, made)
    return made


async def match(db: AsyncSession, store: Store) -> None:
    """Makes the site's list of copies say what the store holds, in the
    caller's transaction: after a restore the list is as old as the copy, and
    a worker may have died between a copy's manifest and its row."""
    rows = {row.name: row for row in await db.scalars(select(Copy))}
    whole = set()
    async for name, inside in manifest.folders(store):
        if "manifest.json" not in inside:
            continue
        whole.add(name)
        row = rows.get(name)
        if row is not None and row.state == "done":
            continue
        try:
            made = await manifest.read(store, name)
            begun = unstamp(name.partition("-")[0])
        except (manifest.ManifestRefused, ValueError):
            continue  # changed since: `python -m backups list` says so
        if made is None:
            continue
        if row is None:
            row = Copy(id=uuid.uuid4(), name=name, started_at=begun)
            db.add(row)
        row.state, row.reason = "done", None
        row.bytes, row.finished_at = made.bytes, row.finished_at or made.made_at
    for name, row in rows.items():
        if row.state == "done" and name not in whole:
            row.state, row.reason = "failed", GONE_FROM_STORE
    await db.flush()


def stays(rows: list[Copy], cfg: Settings) -> dict[uuid.UUID, tuple[str, ...]]:
    """Each copy that stays and as what. One whose test failed holds no other's
    place, and stays only while there's no newer one."""
    good = [row for row in rows if row.state == "done" and row.test_state != "failed"]
    found = keep.kept(
        [(row.id, row.started_at) for row in good],
        now=clock.now(),
        daily=cfg.daily,
        weekly=cfg.weekly,
        monthly=cfg.monthly,
    )
    newest = max((row.started_at for row in good), default=None)
    for row in rows:
        doubted = row.state == "done" and row.test_state == "failed"
        if doubted and (newest is None or row.started_at > newest):
            found[row.id] = ()
    return found


async def clear(sessions: Sessions, store: Store, cfg: Settings) -> None:
    """Drops the copies past their keep, what a failed try left in the store,
    and the note of each account erased before the oldest copy left. What the
    store won't give up yet stays, here too, for another night."""
    async with sessions() as db:
        rows = list(await db.scalars(select(Copy).order_by(Copy.started_at)))
        staying = stays(rows, cfg)
        for row in rows:
            old = row.state == "done" and row.id not in staying
            # The manifest first: a folder without one is no copy, and is cleared below.
            if old and await store.delete(manifest.manifest_name(row.name)):
                await store.delete(manifest.database_name(row.name))
                await db.delete(row)
                await db.commit()
        now = clock.now()
        await db.execute(
            delete(Copy).where(Copy.state == "failed", Copy.started_at < now - KEEP_FAILED)
        )
        await db.commit()
        oldest = await db.scalar(
            select(Copy.started_at).where(Copy.state == "done").order_by(Copy.started_at).limit(1)
        )
    async for name, inside in manifest.folders(store):
        try:
            begun = unstamp(name.partition("-")[0])
        except ValueError:
            continue
        if "manifest.json" not in inside and begun < now - LEFT_BEHIND:
            for each in inside:
                await store.delete(f"{manifest.COPIES}{name}/{each}")
    await store.drop_left_behind()
    if oldest is not None:
        await _forget_erased(sessions, store, oldest)


# --- accounts erased since ----------------------------------------------------------------------


async def note_erased(sessions: Sessions, store: Store) -> int:
    """Tells the store of each account erased that it hasn't heard of: its id
    and nothing else, sealed."""
    told = 0
    async with sessions() as db:
        for row in list(await db.scalars(select(Erased).where(Erased.stored_at.is_(None)))):
            name = f"{ERASED}{stamp(row.erased_at)}-{short()}"
            await put_sealed(store, name, str(row.user_id).encode("ascii"))
            row.stored_at = clock.now()
            await db.commit()
            told += 1
    return told


async def erased_since(store: Store, made_at: datetime) -> set[uuid.UUID]:
    """The accounts erased since a copy was made, as the store was told."""
    found = set()
    async for each in store.names(ERASED, after=f"{ERASED}{stamp(made_at - SKEW)}"):
        said = await get_sealed(store, each.name)
        if said is not None:
            found.add(uuid.UUID(said.decode("ascii")))
    return found


async def _forget_erased(sessions: Sessions, store: Store, oldest: datetime) -> None:
    """Drops the note of each account erased before any copy left was made."""
    before = oldest - SKEW
    async for each in store.names(ERASED):
        if each.name >= f"{ERASED}{stamp(before)}":
            break
        await store.delete(each.name)
    async with sessions() as db:
        await db.execute(
            delete(Erased).where(Erased.stored_at.is_not(None), Erased.erased_at < before)
        )
        await db.commit()

"""The command that brings a site back (`dev plans/contracts/backups.md` §2),
run where the site's code and its variables are:

    python -m backups key
    python -m backups list
    python -m backups restore <copy> --into <DATABASE_URL>
    python -m backups files --to-storage [--copy <copy>]

It's a command, and not a button, because a restore hands over the whole
database: a stolen staff session must not be able to ask for one. In a site,
`backend` and `backend/modules` are on PYTHONPATH, as its Dockerfile sets.
"""

from __future__ import annotations

import argparse
import asyncio
import importlib
import sys
from collections.abc import Callable, Sequence
from datetime import UTC

from backups import files, manifest, restore, seal, store
from kernel import storage


def this_site() -> restore.Site:
    """The site this runs in, by its template's own names (`app/`)."""
    app = importlib.import_module("app")
    module_ids = importlib.import_module("app.modules").MODULE_IDS
    options = importlib.import_module("app.site.options").OPTIONS
    pages = importlib.import_module("app.site.pages").SITE_PAGES
    migrations = importlib.import_module("app.migrations")
    from alembic.script import ScriptDirectory

    from kernel.app import assemble

    return restore.Site(
        assemble=lambda: assemble(
            modules=app.installed(module_ids), role="worker", site=pages, options=options
        ),
        # The site ran them all before, the destructive ones confirmed at the time.
        upgrade=lambda url: migrations.upgrade(url, confirm_destructive=True),
        revisions=lambda: {
            script.revision
            for script in ScriptDirectory.from_config(migrations.config()).walk_revisions()
        },
    )


def _size(count: int) -> str:
    for name, unit in (("GB", 1024**3), ("MB", 1024**2)):
        if count >= unit:
            return f"{count / unit:.1f} {name}"
    return f"{max(1, round(count / 1024))} KB"


async def _list(at: store.Store) -> int:
    names = await manifest.names(at)
    if not names:
        print("There are no copies in the second store under this BACKUPS_KEY.")
        return 0
    for name in names:
        try:
            made = await manifest.read(at, name)
        except manifest.ManifestRefused as refusal:
            print(f"{name}  refused: {refusal}")
            continue
        if made is not None:
            when = made.made_at.astimezone(UTC).strftime("%b %d, %Y, %H:%M UTC")
            rows = sum(made.tables.values())
            print(f"{name}  {when}  {_size(made.bytes)}  {rows:,} rows")
    return 0


async def _restore(site: Callable[[], restore.Site], at: store.Store, copy: str, url: str) -> int:
    print(f"Putting {copy} into the database. Don't start the site until this says it's done.")
    left = await restore.into(site(), at, copy, url)
    print("\nDone: the database is restored. Before the site starts, and after:\n")
    for number, line in enumerate(left, 1):
        print(f"{number}. {line}")
    return 0


async def _files(at: store.Store, copy: str | None) -> int:
    names = await manifest.names(at)
    name = copy or (names[0] if names else None)
    made = await manifest.read(at, name) if name is not None else None
    if made is None:
        raise restore.Refused("There's no such copy: `python -m backups list` names them.")
    print(f"Putting back the files the site had at {made.name}.")

    def tell(done: files.PutBack) -> None:
        if done.put % 100 == 0:
            print(f"  {done.put:,} so far")

    done = await files.put_back(at, made_at=made.made_at, tell=tell)
    print(f"{done.put:,} put back, {done.there:,} there already and left alone.")
    if done.not_then:
        print(
            f"{done.not_then:,} in the store weren't the site's at that copy. If they should "
            "come back, name an older or a newer one with --copy."
        )
    for reason in done.reasons:
        print(f"  {reason}")
    if done.failed:
        print(f"{done.failed:,} couldn't be put back. Run this again to try only those.")
    return 1 if done.failed else 0


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m backups", description="Bring the site back.")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("key", help="make a key for BACKUPS_KEY")
    commands.add_parser("list", help="the copies in the second store, newest first")
    restoring = commands.add_parser("restore", help="put a copy into an empty database")
    restoring.add_argument("copy", help="the copy's name, as `list` prints it")
    restoring.add_argument("--into", required=True, metavar="DATABASE_URL")
    returning = commands.add_parser("files", help="put the site's files back in its buckets")
    returning.add_argument("--to-storage", action="store_true", required=True)
    returning.add_argument("--copy", help="the files as they were at this copy; the newest if none")
    return parser


def main(argv: Sequence[str], *, site: Callable[[], restore.Site] = this_site) -> int:
    asked = _parser().parse_args(argv)
    if asked.command == "key":
        print(seal.new_key())
        print(
            "Put it in the host's variables as BACKUPS_KEY, and keep a copy somewhere that "
            "isn't the host: no copy opens without it.",
            file=sys.stderr,
        )
        return 0
    try:
        at = store.Store(store.place())
        if asked.command == "list":
            return asyncio.run(_list(at))
        if asked.command == "restore":
            return asyncio.run(_restore(site, at, asked.copy, asked.into))
        return asyncio.run(_files(at, asked.copy))
    except store.NotSetUp as error:
        lines = [f"Set {name}." for name in error.missing] + list(error.problems)
        print("The second store isn't set up here:", *lines, sep="\n  ", file=sys.stderr)
    except (
        restore.Refused,
        manifest.ManifestRefused,
        store.StoreFailed,
        storage.StorageError,
        storage.StorageNotConfigured,
    ) as error:
        print(f"Refused: {error}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

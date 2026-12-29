"""Bringing a site back (contract §2 and §7): only into an empty database,
whole or not at all, safe to start on, and by a command that never prints a
secret."""

from __future__ import annotations

import asyncio
import uuid
from collections.abc import Callable, Iterator
from typing import Any

import pytest
import pytest_asyncio
from backups import __main__ as command
from backups import copying, dump, files, manifest, restore, seal, store, testing
from backups.models import Copy, Erased
from sqlalchemy import text

from kernel import Database, clock, recovery, storage
from kernel.config import reset_config

from ..conftest import PRIVATE, SECOND, STORAGE, install_test_app, names

NAME = "20291229T081500000000Z-1a2b3c4d"


def _upgrade(url: str) -> None:
    from harness import migrations

    migrations.upgrade(url, confirm_destructive=True)


def _revisions() -> set[str]:
    from alembic.script import ScriptDirectory

    from harness import migrations

    return {
        script.revision
        for script in ScriptDirectory.from_config(migrations.config()).walk_revisions()
    }


def _assemble() -> None:
    from harness.options import OPTIONS
    from harness.registry import discover
    from kernel.app import assemble

    assemble(modules=discover(), role="worker", options=OPTIONS)


@pytest.fixture
def site(migrated_url: str, postgres_tools: None) -> Iterator[restore.Site]:
    """The harness in the place of a site's own `app`: every module, and none of
    the tests' probes, whose tables no migration makes."""
    yield restore.Site(assemble=_assemble, upgrade=_upgrade, revisions=_revisions)
    install_test_app(migrated_url)  # what the suites after this one count on


@pytest_asyncio.fixture(loop_scope="session")
async def copied(
    migrated_url: str,
    postgres_tools: None,
    database: Database,
    second: store.Store,
    monkeypatch: pytest.MonkeyPatch,
) -> manifest.Manifest:
    monkeypatch.setenv("DATABASE_URL", migrated_url)
    reset_config()
    return await copying.make(database.sessions, second, NAME)


async def _scalar(url: str, query: str, **values: Any) -> Any:
    async with testing.connected(url) as db:
        return await db.scalar(text(query), values)


async def _people(url: str, ident: uuid.UUID) -> Any:
    query = "SELECT count(*) FROM auth_user WHERE email = :email"
    return await _scalar(url, query, email=f"{ident.hex}@site.test")


async def _tables(url: str) -> int:
    async with testing.connected(url) as db:
        return len(await dump.tables(db))


async def _user(database: Database) -> uuid.UUID:
    ident = uuid.uuid4()
    async with database.sessions() as db:
        await db.execute(
            text(
                "INSERT INTO auth_user (id, email, email_normal, email_verified_at)"
                " VALUES (:id, :email, :email, now())"
            ),
            {"id": ident, "email": f"{ident.hex}@site.test"},
        )
        await db.execute(
            text(
                "INSERT INTO auth_session (id, user_id, token_hash, epoch, role_version,"
                " started_at, last_seen_at, expires_at, authenticated_at)"
                " VALUES (gen_random_uuid(), :id, :hash, 0, 0, now(), now(),"
                " now() + interval '1 day', now())"
            ),
            {"id": ident, "hash": ident.hex},
        )
        await db.commit()
    return ident


async def test_a_copy_comes_back_safe_to_start_on(
    migrated_url: str,
    database: Database,
    second: store.Store,
    site: restore.Site,
    empty_database_url: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("DATABASE_URL", migrated_url)
    reset_config()
    stayed, left = await _user(database), await _user(database)
    async with database.sessions() as db:
        db.add(Copy(name=NAME, started_at=clock.now(), state="running"))
        await db.commit()
    made = await copying.make(database.sessions, second, NAME)
    async with database.sessions() as db:  # one asked to be forgotten the day after
        db.add(Erased(user_id=left, erased_at=made.made_at))
        await db.commit()
    await copying.note_erased(database.sessions, second)

    said = await restore.into(site, second, NAME, empty_database_url)

    assert "ENCRYPTION_KEYS" in said[0]
    assert f"python -m backups files --to-storage --copy {NAME}" in said[1]
    assert "Stripe" in said[2]
    url = empty_database_url
    assert await _scalar(url, "SELECT count(*) FROM auth_session") == 0
    assert await _people(url, stayed) == 1
    assert await _people(url, left) == 0, "an account erased since the copy is erased again"
    # The copy it came from knew itself only as one being made.
    assert await _scalar(url, "SELECT state FROM backups_copy") == "done"
    assert (
        await _scalar(
            url, "SELECT count(*) FROM kernel_audit_event WHERE action = 'backups.site.restored'"
        )
        == 1
    )
    # And only once: it has something in it now.
    with pytest.raises(restore.Refused, match="already has something in it"):
        await restore.into(site, second, NAME, empty_database_url)
    assert await _people(url, stayed) == 1


@pytest.mark.parametrize(
    "what", ["CREATE TABLE mine (id int)", "CREATE SCHEMA a; CREATE VIEW a.mine AS SELECT 1"]
)
async def test_a_database_with_anything_in_it_is_refused(
    copied: manifest.Manifest,
    second: store.Store,
    site: restore.Site,
    empty_database_url: str,
    what: str,
) -> None:
    async with testing.connected(empty_database_url) as db:
        for each in what.split("; "):
            await db.execute(text(each))
    with pytest.raises(restore.Refused, match="A copy only goes into an empty one"):
        await restore.into(site, second, NAME, empty_database_url)
    assert await _tables(empty_database_url) == (1 if "TABLE" in what else 0)
    mine = "public.mine" if "TABLE" in what else "a.mine"
    assert await _scalar(empty_database_url, "SELECT to_regclass(:mine) IS NOT NULL", mine=mine)


async def _harmed(second: store.Store, client: Any, change: Callable[[bytes], bytes]) -> None:
    key = f"{seal.fingerprint(second.key)}/{manifest.database_name(NAME)}"
    whole = client.get_object(Bucket=SECOND, Key=key)["Body"].read()
    client.put_object(Bucket=SECOND, Key=key, Body=change(whole))


async def test_what_can_t_be_restored_is_refused_before_anything_goes_in(
    copied: manifest.Manifest,
    second: store.Store,
    site: restore.Site,
    empty_database_url: str,
    buckets: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def refused(why: str, *, at: restore.Site = site, name: str = NAME) -> None:
        with pytest.raises(restore.Refused, match=why):
            await restore.into(at, second, name, empty_database_url)
        assert await _tables(empty_database_url) == 0

    await refused("There's no copy called nope", name="nope")
    older = restore.Site(site.assemble, site.upgrade, lambda: _revisions() - {"backups_0001"})
    await refused(
        "made by newer code than this site's: it has the migration backups_0001", at=older
    )
    with monkeypatch.context() as patched:

        async def fifteen(db: Any) -> int:
            return 15

        patched.setattr(dump, "major_version", fifteen)
        await refused(f"made by Postgres {copied.postgres} and that database is Postgres 15")
    await _harmed(second, buckets, lambda whole: whole[:-500])
    await refused("Nothing was put in the database")
    with pytest.raises(restore.Refused, match="couldn't be reached"):
        await restore.into(site, second, NAME, "postgresql://a:b@127.0.0.1:9/none")


@pytest.mark.parametrize("stage", ["upgrade", "a module", "the store", "at the keyboard"])
async def test_a_restore_that_fails_half_way_leaves_the_database_empty(
    copied: manifest.Manifest,
    second: store.Store,
    site: restore.Site,
    empty_database_url: str,
    monkeypatch: pytest.MonkeyPatch,
    stage: str,
) -> None:
    async def settle(*args: Any, **kwargs: Any) -> None:
        if stage == "a module":
            raise recovery.SettleFailed("campaigns")
        raise asyncio.CancelledError

    async def unanswered(*args: Any, **kwargs: Any) -> None:
        raise store.StoreFailed("The second store couldn't be reached to read a copy.")

    def upgrade(url: str) -> None:
        raise RuntimeError("ana.private@site.test")

    words = {
        "upgrade": "It couldn't be made safe to start on",
        "a module": "The module campaigns couldn't be made safe",
        "the store": "The second store couldn't be reached",
    }
    if stage == "upgrade":
        site = restore.Site(site.assemble, upgrade, site.revisions)
    elif stage == "the store":
        monkeypatch.setattr(copying, "erased_since", unanswered)
    else:
        monkeypatch.setattr(recovery, "settle", settle)
    if stage in words:
        with pytest.raises(restore.Refused, match=words[stage]) as refused:
            await restore.into(site, second, NAME, empty_database_url)
        assert "The database was emptied again" in str(refused.value)
        assert "ana.private" not in str(refused.value)
    else:
        with pytest.raises(asyncio.CancelledError):
            await restore.into(site, second, NAME, empty_database_url)
    assert await _tables(empty_database_url) == 0
    # As empty as it was: the same copy goes in once what was wrong is right.
    monkeypatch.undo()


# --- the command --------------------------------------------------------------------------------


async def _run(argv: list[str], site: restore.Site | None = None) -> int:
    """`main` as a shell runs it: with a loop of its own."""

    def none() -> restore.Site:
        assert site is not None
        return site

    return await asyncio.to_thread(command.main, argv, site=none)


async def test_the_command_makes_a_key_and_says_where_to_keep_it(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert await _run(["key"]) == 0
    said = capsys.readouterr()
    assert len(seal.read_key(said.out.strip())) == 32
    assert "no copy opens without it" in said.err


async def test_the_command_says_what_s_missing(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch, buckets: Any
) -> None:
    monkeypatch.setenv(store.BUCKET, "")
    monkeypatch.setenv(store.SEAL_KEY, "short")
    assert await _run(["list"]) == 2
    said = capsys.readouterr()
    assert "The second store isn't set up here" in said.err
    assert "Set BACKUPS_BUCKET." in said.err
    assert "BACKUPS_KEY" in said.err


async def test_the_command_from_the_list_to_the_files(
    copied: manifest.Manifest,
    second: store.Store,
    database: Database,
    site: restore.Site,
    empty_database_url: str,
    buckets: Any,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    await storage.put("media/one", b"words", content_type="text/plain")
    await files.copy_new(database.sessions, second, until=float("inf"))
    await second.put(manifest.manifest_name("20200101T000000000000Z-0"), b"{}")
    assert await _run(["list"]) == 0
    first, other = capsys.readouterr().out.splitlines()
    assert first.startswith(f"{NAME}  ")
    assert first.endswith(" rows")
    assert "refused" in other

    assert await _run(["restore", NAME, "--into", empty_database_url], site) == 0
    said = capsys.readouterr()
    assert "Done: the database is restored" in said.out
    assert "1. Give the site the same ENCRYPTION_KEYS" in said.out
    assert await _run(["restore", NAME, "--into", empty_database_url], site) == 2
    again = capsys.readouterr()
    assert "Refused: That database already has something in it" in again.err

    buckets.delete_object(Bucket=PRIVATE, Key="media/one")
    assert await _run(["files", "--to-storage", "--copy", NAME]) == 0
    assert "1 put back, 0 there already" in capsys.readouterr().out
    assert names(buckets, PRIVATE) == ["media/one"]
    assert await _run(["files", "--to-storage", "--copy", "nope"]) == 2
    assert "There's no such copy" in capsys.readouterr().err
    with pytest.raises(SystemExit):
        await _run(["files"])  # never by itself: `--to-storage` says what it does
    capsys.readouterr()

    with monkeypatch.context() as patched:
        patched.setenv("STORAGE_BUCKET", "")
        reset_config()
        assert await _run(["files", "--to-storage", "--copy", NAME]) == 1
        out = capsys.readouterr().out
        assert "bucket is off" in out
        assert "Run this again to try only those" in out
    reset_config()
    everything = said.out + said.err + again.out + again.err + out
    for secret in (
        STORAGE["STORAGE_SECRET_ACCESS_KEY"],
        "second-secret-do-not-print",
        "mechframe:mechframe",
    ):
        assert secret not in everything


async def test_another_key_sees_no_copies(
    copied: manifest.Manifest,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(store.SEAL_KEY, seal.new_key())
    assert await _run(["list"]) == 0
    assert "There are no copies in the second store under this BACKUPS_KEY" in (
        capsys.readouterr().out
    )
    assert await _run(["files", "--to-storage"]) == 2

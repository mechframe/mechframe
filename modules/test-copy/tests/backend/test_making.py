"""A test copy made whole (contract `dev plans/contracts/test-copy.md` §6): the site's content
in it and nobody real, the live site as it was, and nothing left behind by one that failed."""

from __future__ import annotations

import asyncio
import uuid
from collections.abc import AsyncIterator, Iterator
from typing import Any

import pytest
import pytest_asyncio
from backups import public as backups
from sqlalchemy import text
from test_copy import __main__ as command
from test_copy import making

from kernel import Database, copies, made_up
from kernel.config import reset_config

OWNER = "me@studio.test"


def _assemble() -> None:
    from harness.options import OPTIONS
    from harness.registry import discover
    from kernel.app import assemble

    assemble(modules=discover(), role="worker", options=OPTIONS)


def _upgrade(url: str) -> None:
    from harness import migrations

    migrations.upgrade(url, confirm_destructive=True)


#: The harness in the place of a site's own `app`.
SITE = backups.Site(assemble=_assemble, upgrade=_upgrade, revisions=lambda: ())


@pytest.fixture(autouse=True)
def _forget() -> Iterator[None]:
    yield
    copies.use_sessions(None)
    reset_config()


@pytest_asyncio.fixture(loop_scope="session")
async def live(
    empty_database_url: str, postgres_tools: None, monkeypatch: pytest.MonkeyPatch
) -> AsyncIterator[Database]:
    """A live site of its own: an owner, a buyer who wrote in, and a page."""
    await asyncio.to_thread(_upgrade, empty_database_url)
    monkeypatch.setenv("DATABASE_URL", empty_database_url)
    monkeypatch.setenv("SITE_URL", "https://studio.test")
    reset_config()
    database = Database(empty_database_url, pool_size=2, max_overflow=0)
    async with database.sessions() as db:
        for name, role in (("Olive Owner", "owner"), ("Bea Buyer", "member")):
            address = f"{name.split()[0].lower()}@real.test"
            await db.execute(
                text(
                    "INSERT INTO auth_user (id, email, email_normal, password_hash, display_name) "
                    "VALUES (:id, :email, :email, 'a hash', :name)"
                ),
                {"id": (ident := uuid.uuid4()), "email": address, "name": name},
            )
            await db.execute(
                text("INSERT INTO auth_user_role (user_id, role_id) VALUES (:id, :role)"),
                {"id": ident, "role": role},
            )
        await db.execute(
            text(
                "INSERT INTO contact_message (id, received_at, name, email, email_normal, topic, "
                "topic_label, message, status_at) VALUES (gen_random_uuid(), now(), 'Bea Buyer', "
                "'bea@real.test', 'bea@real.test', 'other', 'Something else', "
                "'It is Bea. Call me on 555 0100.', now())"
            )
        )
        await db.execute(
            text(
                "INSERT INTO pages_page (id, version, title, address, body, created_at, "
                "updated_at, status) VALUES (gen_random_uuid(), 1, 'About the studio', '/about', "
                "'Write to olive@real.test.', now(), now(), 'draft')"
            )
        )
        await db.commit()
    yield database
    await database.dispose()


@pytest_asyncio.fixture(loop_scope="session")
async def into(server_url: str) -> AsyncIterator[str]:
    """The copy's own empty database."""
    from backups.testing import with_database

    name = f"mechframe_empty_{uuid.uuid4().hex[:12]}"
    async with backups.connected(server_url) as server:
        await server.execute(text(f"CREATE DATABASE {name}"))
        yield with_database(server_url, name)
        await server.execute(text(f"DROP DATABASE {name} WITH (FORCE)"))


async def _rows(url: str, query: str) -> list[Any]:
    async with backups.connected(url) as db:
        return [tuple(row) for row in (await db.execute(text(query))).all()]


async def _counted(url: str) -> dict[str, int]:
    async with backups.connected(url) as db:
        return await backups.counts(db)


async def _left_behind(url: str) -> list[Any]:
    return await _rows(url, "SELECT datname FROM pg_database WHERE datname LIKE 'mf\\_check\\_%'")


async def test_a_copy_has_the_site_s_content_and_nobody_real(
    live: Database, into: str, server_url: str, empty_database_url: str
) -> None:
    before = await _counted(empty_database_url)
    made = await making.make(SITE, live, into=into, owner=OWNER)
    assert (made.of, made.people.accounts, made.unsaid) == ("studio.test", 2, ())
    assert made.people.left == {"pages_page.body": 1}, "what the site itself says is told of"

    assert await _rows(into, "SELECT title, address FROM pages_page") == [
        ("About the studio", "/about")
    ]
    ((name, address, words, topic),) = await _rows(
        into, "SELECT name, email, message, topic FROM contact_message"
    )
    assert "Bea" not in f"{name} {words}"
    assert "555" not in words
    assert address.endswith(f"@{made_up.DOMAIN}")
    assert topic == "other"
    people = await _rows(into, "SELECT email, password_hash, display_name FROM auth_user")
    assert sorted(email.partition("@")[2] for email, _, _ in people) == [
        made_up.DOMAIN,
        "studio.test",
    ]
    assert {password for _, password, _ in people} == {None}
    assert not {"Olive Owner", "Bea Buyer"} & {name for _, _, name in people}
    assert await _rows(into, "SELECT of FROM kernel_copy_mark") == [("studio.test",)]

    # The live site is as it was, but for a line in its audit log.
    after = await _counted(empty_database_url)
    log = "public.kernel_audit_event"
    assert after.pop(log) == before.pop(log) + 1
    assert after == before
    assert await _rows(
        empty_database_url,
        "SELECT details FROM kernel_audit_event WHERE action = 'test-copy.copy.made'",
    ) == [({"people": 2, "rows": made.rows},)]
    assert await _left_behind(server_url) == []


async def test_what_can_t_be_copied_is_refused_before_anything_is(
    live: Database,
    into: str,
    server_url: str,
    empty_database_url: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def refused(words: str, **asked: Any) -> None:
        with pytest.raises(making.Refused, match=words):
            await making.make(SITE, live, **{"into": into, "owner": OWNER, **asked})
        assert await _left_behind(server_url) == []
        assert await _counted(into) == {}

    await refused("email address", owner="me")
    await refused("--max-mb", max_mb=0)
    await refused("already has something in it", into=empty_database_url)
    await refused("didn't answer, or refused", into=into.rpartition("/")[0] + "/nowhere_at_all")
    with monkeypatch.context() as patched:
        patched.setenv("SITE_URL", "")
        reset_config()
        await refused("Set SITE_URL")
    reset_config()
    async with live.sessions() as db:
        await db.execute(text("ALTER TABLE contact_message ADD COLUMN phone text"))
        await db.commit()
    await refused("contact_message.phone")
    async with live.sessions() as db:
        await db.execute(text("ALTER TABLE contact_message DROP COLUMN phone"))
        await db.execute(
            text(
                "INSERT INTO kernel_copy_mark (id, of, made_at, buckets) "
                "VALUES (gen_random_uuid(), 'live.test', now(), '{}')"
            )
        )
        await db.commit()
    await refused("This is a test copy itself, of live.test")


async def test_a_copy_that_fails_half_way_leaves_nothing_of_anyone(
    live: Database, into: str, server_url: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def nobody(*args: Any, **kwargs: Any) -> None:
        raise made_up.Unsure("The site has no owner yet, so nobody could get into a copy of it.")

    with monkeypatch.context() as patched:
        patched.setattr(made_up, "make", nobody)
        with pytest.raises(making.Refused, match=r"no owner yet.*Nothing was copied"):
            await making.make(SITE, live, into=into, owner=OWNER)
    assert await _counted(into) == {}
    assert await _left_behind(server_url) == []

    async def fewer(db: Any) -> dict[str, int]:
        return {}

    with monkeypatch.context() as patched:
        patched.setattr(backups, "counts", fewer)
        with pytest.raises(making.Refused, match="aren't as many"):
            await making.make(SITE, live, into=into, owner=OWNER)
    assert await _counted(into) == {}, "what did arrive is taken out again"
    assert await _left_behind(server_url) == []


async def test_the_command_says_what_s_left_and_never_an_address_of_a_database(
    live: Database, into: str, capsys: pytest.CaptureFixture[str]
) -> None:
    def run(*argv: str) -> int:
        return command.main(argv, site=lambda: SITE)

    asked = ("make", "--into", into, "--owner", OWNER)
    assert await asyncio.to_thread(run, *asked) == 0
    said = capsys.readouterr()
    assert "Done: a test copy of studio.test" in said.out
    assert "with 2 accounts and nobody real but you" in said.out
    assert f"python -m app.owner {OWNER}" in said.out
    assert "pages_page.body (1 row)" in said.out
    assert await asyncio.to_thread(run, *asked) == 2
    again = capsys.readouterr()
    assert "Refused: That database already has something in it" in again.err
    for words in (said.out, said.err, again.out, again.err):
        assert into not in words
        assert "postgresql" not in words
    with pytest.raises(SystemExit):
        run("make", "--into", into)
    assert "--owner" in capsys.readouterr().err


def test_what_s_left_names_the_tables_nobody_answers_for() -> None:
    done = made_up.Done(accounts=1, rows={}, secrets=(), left={})
    steps = command.left_to_do(making.Made("studio.test", done, 9, ("old_plugin",)), OWNER)
    assert any("old_plugin" in step for step in steps)
    assert not any("real person's" in step for step in steps)

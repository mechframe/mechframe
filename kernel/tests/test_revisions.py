"""Versions and a trash (decision 0134, hook 15; `dev plans/contracts/revisions.md`):
a module's `revisions.py`'s `REVISIONS`, found by `load_module` and checked at
the start; what `before`, `keep` and `trash` store; and what the kernel does
with it alone. What a person sees of it over HTTP is `contract/test_hook_revisions.py`."""

from __future__ import annotations

import logging
import sys
import textwrap
import uuid
from collections.abc import AsyncIterator, Iterator, Mapping
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, ClassVar

import pytest
import pytest_asyncio
from sqlalchemy import delete, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import clock, jobs, recovery, revisions
from kernel.auth.models import User
from kernel.db import Database
from kernel.errors import Problem
from kernel.mail_adapters import LogMailer
from kernel.models import AuditEvent, Revision, Trash
from kernel.modules import InstalledModule, Manifest, load_module

DAY = timedelta(days=1)
PERMISSIONS = [{"key": f"zine.page.{each}", "description": each} for each in ("write", "delete")]


class Pages(revisions.Source):
    """Things kept in memory: what they are now is `rows`."""

    type = "zine.page"
    label = "Page"
    edit = "zine.page.write"
    delete = "zine.page.delete"
    link = "/admin/zine/{id}"
    labels: ClassVar[Mapping[str, str]] = {"title": "Title", "body": "Words", "wide": "Wide"}

    def __init__(self) -> None:
        self.rows: dict[uuid.UUID, revisions.Fields] = {}
        self.let: list[tuple[uuid.UUID, revisions.Fields]] = []
        self.broken: set[uuid.UUID] = set()
        #: Whether one made again is a draft, as everything is but a part of something.
        self.drafts = True

    async def fields(self, db: AsyncSession, id: uuid.UUID) -> revisions.Fields | None:
        return self.rows.get(id)

    async def put_back(
        self,
        db: AsyncSession,
        id: uuid.UUID,
        values: Mapping[str, Any],
        *,
        version: int,
        by: uuid.UUID,
    ) -> revisions.Restored:
        self.rows[id] = replace(self.rows[id], title=values["title"], values=dict(values))
        return revisions.Restored(version + 1)

    async def make_again(
        self, db: AsyncSession, id: uuid.UUID, fields: revisions.Fields, *, by: uuid.UUID
    ) -> revisions.Restored:
        self.rows[id] = replace(fields, live=fields.live and not self.drafts)
        return revisions.Restored(1)

    async def let_go(self, db: AsyncSession, id: uuid.UUID, fields: revisions.Fields) -> None:
        if id in self.broken:
            raise RuntimeError("its words are private")
        self.let.append((id, fields))


def _module(
    module_id: str, *sources: Any, declared: tuple[str, ...] = ("zine.page",)
) -> InstalledModule:
    manifest = Manifest.from_dict(
        {
            "id": module_id,
            "name": module_id.title(),
            "version": "0.1.0",
            "requires": {"modules": {}},
            "permissions": PERMISSIONS,
            "content_types": [
                {"key": each, "label": "Thing", "revisions": True} for each in declared
            ],
        }
    )
    return InstalledModule(manifest, revisable=tuple(sources))


class Switches:
    """The modules on, as the registry answers."""

    def __init__(self, *on: str) -> None:
        self.on_now = frozenset(on)

    async def on(self, db: Any, *, fresh: bool = False) -> frozenset[str]:
        return self.on_now


@pytest.fixture(autouse=True)
def kept() -> Iterator[None]:
    """What stood before a test installs its own, put back after it."""
    before = (revisions._sources, revisions._switches)
    yield
    revisions.install(*before)
    clock.reset()


@pytest.fixture
def pages() -> Pages:
    source = Pages()
    revisions.install(revisions.build([_module("zine", source)]), Switches("zine"))
    return source


@pytest_asyncio.fixture(loop_scope="session")
async def by(database: Database) -> AsyncIterator[uuid.UUID]:
    """An account, so a version may say who saved it."""
    async with database.sessions() as db:
        user_id = await _account(db)
        await db.commit()
    yield user_id


async def _account(db: AsyncSession) -> uuid.UUID:
    user_id = uuid.uuid4()
    address = f"{user_id.hex}@site.test"
    db.add(User(id=user_id, email=address, email_normal=address, session_epoch=0, role_version=0))
    await db.flush()
    return user_id


def _page(title: str = "One", *, live: bool = False, **values: Any) -> revisions.Fields:
    return revisions.Fields(
        title=title, live=live, values={"title": title, "body": "", "wide": False, **values}
    )


async def _kept(db: AsyncSession, id: uuid.UUID) -> list[Revision]:
    return list(
        await db.scalars(
            select(Revision).where(Revision.thing_id == id).order_by(Revision.number.desc())
        )
    )


async def _in_trash(db: AsyncSession, id: uuid.UUID) -> Trash | None:
    found: Trash | None = await db.scalar(select(Trash).where(Trash.thing_id == id))
    return found


# --- the start's checks ----------------------------------------------------------------------


def test_only_the_module_that_takes_part_shows() -> None:
    plain = _module("blog", declared=())
    assert list(revisions.build([_module("zine", Pages()), plain])) == ["zine.page"]


@pytest.mark.parametrize(
    ("wrong", "why"),
    [
        ({"type": "blog.page"}, "may only give"),
        ({"type": "zine.Page"}, "may only give"),
        ({"type": "zine." + "p" * 80}, "may only give"),
        ({"label": " "}, "no label"),
        ({"edit": "zine.page.wriet"}, "edit permission"),
        ({"delete": None}, "delete permission"),
        ({"delete_own": "blog.post.write"}, "delete_own permission"),
        ({"labels": {}}, "no labels"),
        ({"labels": {"title": ""}}, "no labels"),
        ({"people": ("author_id",)}, "people with no labels"),
        ({"link": "/zine/{id}"}, "links to"),
        ({"link": "/admin/zine"}, "links to"),
    ],
)
def test_a_source_that_would_fail_later_is_refused(wrong: dict[str, Any], why: str) -> None:
    source = Pages()
    for name, value in wrong.items():
        setattr(source, name, value)
    with pytest.raises(ValueError, match=why) as refused:
        revisions.build([_module("zine", source)])
    assert "zine" in str(refused.value)


def test_what_isnt_a_source_and_a_type_given_twice_are_refused() -> None:
    with pytest.raises(ValueError, match=r"isn't a revisions\.Source"):
        revisions.build([_module("zine", object())])
    with pytest.raises(ValueError, match="twice"):
        revisions.build([_module("zine", Pages(), Pages())])


def test_a_type_said_to_be_kept_with_no_source_stops_the_start_by_name() -> None:
    with pytest.raises(ValueError, match=r"zine's content_types lists zine\.page"):
        revisions.build([_module("zine")])
    with pytest.raises(ValueError, match=r"zine's revisions\.py keeps zine\.page"):
        revisions.build([_module("zine", Pages(), declared=())])


@pytest.mark.db
async def test_a_save_of_a_type_with_no_source_raises(db: AsyncSession, pages: Pages) -> None:
    with pytest.raises(revisions.Unknown, match=r"zine\.cover"):
        await revisions.before(db, "zine.cover", uuid.uuid4())
    with pytest.raises(revisions.Unknown, match=r"zine\.cover"):
        await revisions.keep(db, "zine.cover", uuid.uuid4(), by=None)
    with pytest.raises(revisions.Unknown, match=r"zine\.cover"):
        await revisions.trash(db, "zine.cover", uuid.uuid4(), by=None)


def test_load_module_finds_revisions_py(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # Discovery itself: a test that builds InstalledModule by hand passes without it.
    package = tmp_path / "kept_things"
    package.mkdir()
    (package / "__init__.py").write_text("")
    (package / "revisions.py").write_text(textwrap.dedent("""
            from kernel import revisions

            class Things(revisions.Source):
                type = "kept-things.thing"
                label = "Thing"
                edit = delete = "kernel.settings.manage"
                labels = {"title": "Title"}

                async def fields(self, db, id): ...
                async def put_back(self, db, id, values, *, version, by): ...
                async def make_again(self, db, id, fields, *, by): ...
                async def let_go(self, db, id, fields): ...

            REVISIONS = (Things(),)
            """))
    manifest = tmp_path / "module.json"
    manifest.write_text(
        '{"id": "kept-things", "name": "Kept", "version": "0.1.0", "content_types": '
        '[{"key": "kept-things.thing", "label": "Thing", "revisions": true}]}'
    )
    monkeypatch.syspath_prepend(str(tmp_path))
    try:
        found = load_module(manifest)
        assert list(revisions.build([found])) == ["kept-things.thing"]
    finally:
        for name in [each for each in sys.modules if each.startswith("kept_things")]:
            del sys.modules[name]


# --- what a save keeps ------------------------------------------------------------------------


@pytest.mark.db
async def test_a_thing_older_than_this_loses_nothing_to_its_first_save(
    db: AsyncSession, pages: Pages, by: uuid.UUID
) -> None:
    thing, long_ago = uuid.uuid4(), datetime(2026, 11, 2, 9, 30, tzinfo=UTC)
    pages.rows[thing] = replace(_page("As it stood", live=True), saved_at=long_ago)
    await revisions.before(db, "zine.page", thing)
    pages.rows[thing] = _page("Changed", live=True)
    await revisions.keep(db, "zine.page", thing, by=by)
    new, old = await _kept(db, thing)
    assert (old.number, old.title, old.by_id, old.at) == (1, "As it stood", None, long_ago)
    assert (new.number, new.title, new.by_id) == (2, "Changed", by)
    await revisions.before(db, "zine.page", thing)
    assert len(await _kept(db, thing)) == 2, "it's kept already"


@pytest.mark.db
async def test_a_change_no_save_kept_is_kept_by_the_next_one(
    db: AsyncSession, pages: Pages, by: uuid.UUID
) -> None:
    thing = uuid.uuid4()
    pages.rows[thing] = _page("First")
    await revisions.keep(db, "zine.page", thing, by=by)
    pages.rows[thing] = _page("By a script")
    await revisions.before(db, "zine.page", thing)
    pages.rows[thing] = _page("By hand")
    await revisions.keep(db, "zine.page", thing, by=by)
    assert [(each.title, each.by_id) for each in await _kept(db, thing)] == [
        ("By hand", by),
        ("By a script", None),
        ("First", by),
    ]


@pytest.mark.db
async def test_a_field_an_update_added_isnt_a_change_of_anyones(
    db: AsyncSession, pages: Pages, by: uuid.UUID
) -> None:
    thing = uuid.uuid4()
    pages.rows[thing] = revisions.Fields("One", False, {"title": "One", "body": "", "gone": 1})
    with pytest.raises(ValueError, match="'gone' has no label"):
        await revisions.keep(db, "zine.page", thing, by=by)
    pages.rows[thing] = revisions.Fields("One", False, {"title": "One", "body": ""})
    await revisions.keep(db, "zine.page", thing, by=by)
    [first] = await _kept(db, thing)
    first.fields = {"title": "Zero", "body": "", "gone": 1}  # an older release's
    pages.rows[thing] = _page("Zero", wide=True)
    await revisions.before(db, "zine.page", thing)
    assert len(await _kept(db, thing)) == 1
    pages.rows[thing] = _page("One", wide=True)
    await revisions.keep(db, "zine.page", thing, by=await _account(db))
    owner = await _owner(db)
    _, changes, _ = await revisions.shown(db, owner, first.id)
    assert [(each.label, each.then, each.now) for each in changes] == [("Title", "Zero", "One")]
    await revisions.bring_back(db, owner, first.id, version=2)
    # Its own title, today's `wide`, and never the field the type has lost.
    assert pages.rows[thing].values == {"title": "Zero", "body": "", "wide": True}


async def _owner(db: AsyncSession) -> uuid.UUID:
    user_id = await _account(db)
    await db.execute(
        text("INSERT INTO auth_user_role (user_id, role_id) VALUES (:user, 'owner')"),
        {"user": user_id},
    )
    return user_id


@pytest.mark.db
async def test_the_newest_fifty_are_kept(db: AsyncSession, pages: Pages) -> None:
    thing = uuid.uuid4()
    for number in range(1, 54):
        pages.rows[thing] = _page(f"Number {number}")
        await revisions.keep(db, "zine.page", thing, by=None)
    kept = await _kept(db, thing)
    assert [kept[0].number, kept[-1].number, len(kept)] == [53, 4, 50]
    owner = await _owner(db)
    first = await revisions.listed(db, owner, "zine.page", thing, cursor=None, limit=30)
    then = await revisions.listed(db, owner, "zine.page", thing, cursor=first.next_cursor, limit=30)
    assert [each.number for each in (*first.rows, *then.rows)] == list(range(53, 3, -1))
    assert (first.now, then.now, then.next_cursor) == (53, 53, None)
    for wrong in ("x", "-1", "9" * 12):
        with pytest.raises(Problem):
            await revisions.listed(db, owner, "zine.page", thing, cursor=wrong, limit=30)


@pytest.mark.db
async def test_a_version_too_big_to_keep_says_so_and_the_trash_keeps_it_all(
    db: AsyncSession, pages: Pages, by: uuid.UUID
) -> None:
    thing, words = uuid.uuid4(), "é" * (revisions.MAX_BYTES // 2)
    pages.rows[thing] = _page("Small")
    await revisions.keep(db, "zine.page", thing, by=None)
    pages.rows[thing] = _page("Long", body=words)
    await revisions.keep(db, "zine.page", thing, by=by)
    await revisions.before(db, "zine.page", thing)
    long, small = await _kept(db, thing)
    assert (long.title, long.fields, small.fields is None) == ("Long", None, False)
    owner = await _owner(db)
    with pytest.raises(Problem) as refused:
        await revisions.bring_back(db, owner, long.id, version=1)
    assert refused.value.code == "kernel.revision_too_big"
    await revisions.trash(db, "zine.page", thing, by=by)
    held = await _in_trash(db, thing)
    assert held is not None
    assert held.fields["body"] == words


@pytest.mark.db
async def test_values_that_arent_json_are_refused_by_name(db: AsyncSession, pages: Pages) -> None:
    thing = uuid.uuid4()
    for value in (thing, datetime.now(tz=UTC), float("nan")):
        pages.rows[thing] = _page(body=value)
        with pytest.raises(ValueError, match=r"zine\.page's fields: its values"):
            await revisions.keep(db, "zine.page", thing, by=None)


@pytest.mark.db
async def test_a_thing_that_isnt_there_is_kept_nowhere(db: AsyncSession, pages: Pages) -> None:
    thing = uuid.uuid4()
    await revisions.before(db, "zine.page", thing)
    await revisions.keep(db, "zine.page", thing, by=None)
    await revisions.trash(db, "zine.page", thing, by=None)
    assert await _kept(db, thing) == []
    assert await _in_trash(db, thing) is None


@pytest.mark.db
async def test_a_version_brought_back_is_never_folded_into_the_save_before_it(
    db: AsyncSession, pages: Pages
) -> None:
    thing, person = uuid.uuid4(), await _owner(db)
    pages.rows[thing] = _page("Mine", body="First")
    await revisions.keep(db, "zine.page", thing, by=None)
    pages.rows[thing] = _page("Mine", body="Second")
    await revisions.keep(db, "zine.page", thing, by=person)
    first = (await _kept(db, thing))[-1]
    await revisions.bring_back(db, person, first.id, version=2)
    kept = await _kept(db, thing)
    assert [each.fields["body"] for each in kept if each.fields] == ["First", "Second", "First"]
    # Nor is the same person's next save folded into it, a minute later (Codex on #347).
    pages.rows[thing] = _page("Mine", body="Third")
    await revisions.keep(db, "zine.page", thing, by=person)
    kept = await _kept(db, thing)
    assert [each.fields["body"] for each in kept if each.fields][:2] == ["Third", "First"]


@pytest.mark.db
async def test_a_save_after_the_trash_leaves_the_version_that_was_restored(
    db: AsyncSession, pages: Pages
) -> None:
    thing, person = uuid.uuid4(), await _owner(db)
    pages.rows[thing] = _page("Mine", body="First")
    await revisions.keep(db, "zine.page", thing, by=person)
    await revisions.trash(db, "zine.page", thing, by=person)
    del pages.rows[thing]
    held = await _in_trash(db, thing)
    assert held is not None
    await revisions.restore(db, person, held.id)
    pages.rows[thing] = _page("Mine", body="Second")
    await revisions.keep(db, "zine.page", thing, by=person)
    kept = await _kept(db, thing)
    assert [each.fields["body"] for each in kept if each.fields] == ["Second", "First"]


@pytest.mark.db
async def test_what_the_site_showed_between_two_saves_is_a_version_still(
    db: AsyncSession, pages: Pages
) -> None:
    """Shown, then hidden, with no word changed: a type that has no lifecycle of
    the kernel's says so by the save alone (a member's profile)."""
    thing, person = uuid.uuid4(), await _owner(db)
    for live in (False, True, False):
        pages.rows[thing] = _page("Mine", live=live, body="First")
        await revisions.keep(db, "zine.page", thing, by=person)
    pages.rows[thing] = _page("Mine", body="Second")
    await revisions.keep(db, "zine.page", thing, by=person)
    kept = await _kept(db, thing)
    assert [each.fields["body"] for each in kept if each.fields] == ["Second", "First"]


# --- the trash ---------------------------------------------------------------------------------


@pytest.mark.db
async def test_the_trash_holds_what_making_it_again_needs(
    db: AsyncSession, pages: Pages, by: uuid.UUID
) -> None:
    thing, inside, owner = uuid.uuid4(), uuid.uuid4(), await _account(db)
    was = replace(
        _page("Held", live=True),
        aside={"first": "2026-12-01"},
        owner=owner,
        holds=(("zine.photo", inside),),
    )
    pages.rows[thing] = was
    await revisions.trash(db, "zine.page", thing, by=by)
    held = await _in_trash(db, thing)
    assert held is not None
    assert held.until - held.at == timedelta(days=30)
    [version] = await _kept(db, thing)
    assert version.title == "Held", "what it was is a version too"
    assert await revisions.trashed(db, "zine.page", [thing, uuid.uuid4()]) == {thing}
    assert await revisions.trashed(db, "zine.photo", [inside]) == {inside}
    assert await revisions.trashed(db, "zine.photo", [thing]) == set()
    assert await revisions.trashed(db, "zine.photo", []) == set()

    del pages.rows[thing]
    person = await _owner(db)
    row, _, restored = await revisions.restore(db, person, held.id)
    assert (row.thing_id, restored.version, restored.live) == (thing, 1, False)
    assert pages.rows[thing] == replace(was, live=False)
    assert len(await _kept(db, thing)) == 1, "it reads as it did: no version more"
    assert await revisions.trashed(db, "zine.page", [thing]) == set()
    said = await db.scalars(
        select(AuditEvent.action).where(AuditEvent.target_id == str(thing)).order_by(AuditEvent.id)
    )
    assert list(said) == ["kernel.trash.added", "kernel.trash.restored"]


@pytest.mark.db
async def test_what_has_no_draft_of_its_own_says_the_site_shows_it(
    db: AsyncSession, pages: Pages, by: uuid.UUID
) -> None:
    thing = uuid.uuid4()
    pages.drafts = False
    pages.rows[thing] = _page("A song", live=True)
    await revisions.trash(db, "zine.page", thing, by=by)
    del pages.rows[thing]
    held = await _in_trash(db, thing)
    assert held is not None
    _, _, restored = await revisions.restore(db, await _owner(db), held.id)
    assert restored.live is True


async def _empty(migrated_url: str) -> None:
    database = Database(migrated_url, pool_size=1, max_overflow=1)
    try:
        context = jobs.Context(uuid.uuid4(), revisions.EMPTY.name, 1, database, LogMailer())
        await revisions.EMPTY.run(context, {})
    finally:
        await database.dispose()


@pytest.mark.db
async def test_each_thing_past_its_day_is_let_go_alone(
    database: Database,
    migrated_url: str,
    pages: Pages,
    caplog: pytest.LogCaptureFixture,
) -> None:
    good, bad, early, strange = (uuid.uuid4() for _ in range(4))
    async with database.sessions() as db:
        await db.execute(delete(Trash))
        for thing in (bad, good, early):
            pages.rows[thing] = _page(str(thing))
            await revisions.trash(db, "zine.page", thing, by=None)
        now = clock.now()
        for thing in (bad, good):
            row = await _in_trash(db, thing)
            assert row is not None
            row.until = now - DAY
        # What a module the site has since dropped left behind.
        db.add(
            Trash(
                type="gone.thing",
                thing_id=strange,
                title="Left",
                fields={},
                holds=[f"gone.thing:{strange}"],
                live=False,
                at=now - 31 * DAY,
                until=now - DAY,
            )
        )
        await db.commit()
    pages.broken.add(bad)
    with caplog.at_level(logging.ERROR, logger="kernel.revisions"):
        await _empty(migrated_url)
    async with database.sessions() as db:
        left = set(await db.scalars(select(Trash.thing_id)))
        assert left == {bad, early}
        assert await _kept(db, good) == []
        assert len(await _kept(db, bad)) == 1
        await db.execute(delete(Trash))
        await db.commit()
    assert [id for id, _ in pages.let] == [good]
    [said] = caplog.messages
    assert all(each in said for each in ("zine.page", str(bad), "RuntimeError"))
    assert "private" not in said


@pytest.mark.db
async def test_a_person_erased_takes_their_things_with_them(db: AsyncSession, pages: Pages) -> None:
    person, other = await _account(db), await _account(db)
    up, trashed, theirs = (uuid.uuid4() for _ in range(3))
    for thing, owner in ((up, person), (trashed, person), (theirs, other)):
        pages.rows[thing] = replace(_page("Somebody"), owner=owner)
        await revisions.keep(db, "zine.page", thing, by=owner)
    for thing in (trashed, theirs):
        await revisions.trash(db, "zine.page", thing, by=None)
    await revisions.forget_person(db, person)
    assert await _kept(db, up) == await _kept(db, trashed) == []
    assert await _in_trash(db, trashed) is None
    assert [id for id, _ in pages.let] == [trashed]
    assert await _in_trash(db, theirs) is not None
    assert len(await _kept(db, theirs)) == 1


@pytest.mark.db
async def test_a_thing_that_changed_hands_keeps_what_is_its_new_owners(
    db: AsyncSession, pages: Pages
) -> None:
    """A piece credited to somebody else since, live or in the trash, stays
    theirs when the first person's account goes: only its versions from before do."""
    first, second = await _account(db), await _account(db)
    up, trashed = uuid.uuid4(), uuid.uuid4()
    for thing in (up, trashed):
        for title, owner in (("Before", first), ("Since", second)):
            pages.rows[thing] = replace(_page(title), owner=owner)
            await revisions.keep(db, "zine.page", thing, by=owner)
    await revisions.trash(db, "zine.page", trashed, by=second)
    await revisions.forget_person(db, first)
    for thing in (up, trashed):
        assert [row.title for row in await _kept(db, thing)] == ["Since"]
    assert await _in_trash(db, trashed) is not None
    assert pages.let == []


class Signed(Pages):
    """Pages that say who wrote them."""

    labels: ClassVar[Mapping[str, str]] = {"title": "Title", "author_id": "Author"}
    people = ("author_id",)


@pytest.mark.db
async def test_a_field_that_holds_a_person_reads_as_their_name_and_goes_with_them(
    db: AsyncSession, pages: Pages, by: uuid.UUID
) -> None:
    """Whose words they are is a person's too: once the account is erased no
    version says it, nor does the trash, and the words stay the site's."""
    source = Signed()
    revisions.install(revisions.build([_module("zine", source)]), Switches("zine"))
    gone, here, other, binned = uuid.uuid4(), await _account(db), uuid.uuid4(), uuid.uuid4()
    leaving = await _account(db)
    for thing in (gone, other, binned):
        writer = here if thing == other else leaving
        values = {"title": "One", "author_id": str(writer)}
        source.rows[thing] = revisions.Fields("One", False, values)
        await revisions.keep(db, "zine.page", thing, by=by)
    await revisions.trash(db, "zine.page", binned, by=by)
    said = await revisions._words(db, source, source.rows[gone].values)
    assert said == {"author_id": f"{leaving.hex}@site.test"}
    await db.execute(update(User).where(User.id == leaving).values(display_name="Ann"))
    assert await revisions._words(db, source, source.rows[gone].values) == {"author_id": "Ann"}
    assert await revisions._words(db, source, {"title": "One", "author_id": None}) == {}

    await revisions.forget_person(db, leaving)
    kept = {row.thing_id: row.fields for row in await db.scalars(select(Revision))}
    assert kept[gone] == {"title": "One", "author_id": None}
    assert kept[other] == {"title": "One", "author_id": str(here)}
    held = await db.scalar(select(Trash).where(Trash.thing_id == binned))
    assert held is not None
    assert held.fields == {"title": "One", "author_id": None}


@pytest.mark.db
async def test_a_restored_databases_trash_has_its_thirty_days_again(
    db: AsyncSession, pages: Pages
) -> None:
    thing = uuid.uuid4()
    pages.rows[thing] = _page()
    await revisions.trash(db, "zine.page", thing, by=None)
    row = await _in_trash(db, thing)
    assert row is not None
    row.until = clock.now() - 40 * DAY
    await db.flush()
    await recovery.settle(db, clock.now() - 70 * DAY)
    await db.refresh(row)
    assert row.until > clock.now() + 29 * DAY
    await db.rollback()


@pytest.mark.db
async def test_a_page_of_the_trash_is_only_ever_of_the_types_a_person_may_delete(
    db: AsyncSession, pages: Pages
) -> None:
    owner, nobody = await _owner(db), await _account(db)
    things = [uuid.uuid4() for _ in range(5)]
    for number, thing in enumerate(things):
        pages.rows[thing] = _page(f"Number {number}")
        await revisions.trash(db, "zine.page", thing, by=None)
    seen: list[uuid.UUID] = []
    cursor = None
    while True:
        rows, cursor = await revisions.in_trash(db, owner, cursor=cursor, limit=2)
        seen += [row.thing_id for row in rows]
        if cursor is None:
            break
    assert [each for each in seen if each in things] == things[::-1], "newest first"
    with pytest.raises(Problem) as refused:
        await revisions.in_trash(db, nobody, limit=2)
    assert refused.value.status == 403
    for wrong in ("x", "2026-12-30T00:00:00~x", "2026-12-30T00:00:00+00:00~x", "~"):
        with pytest.raises(Problem) as bad:
            await revisions.in_trash(db, owner, cursor=wrong, limit=2)
        assert bad.value.status == 422
    # Switched off, its things are nobody's to see until it's on again.
    revisions.install(revisions._sources, Switches())
    with pytest.raises(Problem) as off:
        await revisions.in_trash(db, owner, limit=2)
    assert off.value.status == 403
    await db.rollback()


@pytest.mark.parametrize(
    ("value", "words"),
    [
        (None, ""),
        (True, "On"),
        (False, "Off"),
        ("As it is", "As it is"),
        (12, "12"),
        (1.5, "1.5"),
        (["Salt", "Lime"], "Salt\nLime"),
        ([], ""),
        ({}, ""),
        ({"a": "é"}, '{"a": "é"}'),
        ([{"a": 1}], '[{"a": 1}]'),
    ],
)
def test_a_value_in_words_where_its_source_gives_none(value: Any, words: str) -> None:
    assert revisions.plain(value) == words

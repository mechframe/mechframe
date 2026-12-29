"""Item references (decision 0072, hook 11; `dev plans/contracts/featured.md`
§2, "The hook"): a module's `refs.py`'s `REFS`, found by `load_module`, checked
at the start, and read through `kernel.refs` for the modules that are on;
its `USES` (decision 0081) and `PAGES`, an account's page (decision 0090)."""

from __future__ import annotations

import asyncio
import logging
import sys
import textwrap
import uuid
from collections.abc import AsyncIterator, Iterator, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
import pytest_asyncio
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import refs, search
from kernel.db import Database
from kernel.modules import InstalledModule, Manifest, load_module

ALBUM = uuid.UUID("11111111-1111-4111-8111-111111111111")
DRAFT = uuid.UUID("22222222-2222-4222-8222-222222222222")


class Tracks(refs.Source):
    type = "music.track"
    label = "Tracks"

    def __init__(self) -> None:
        self.asked: list[tuple[Any, ...]] = []
        self.rows = {
            ALBUM: refs.Ref(ALBUM, "Gather Around", "Unified Vibration", None, "/music/uv", True),
            DRAFT: refs.Ref(DRAFT, "Pray For You", "Unified Vibration", None, None, False),
        }

    async def find(self, db: AsyncSession, ids: Sequence[uuid.UUID]) -> dict[uuid.UUID, refs.Ref]:
        self.asked.append(("find", tuple(ids)))
        return {each: self.rows[each] for each in ids if each in self.rows}

    async def pick(
        self, db: AsyncSession, q: str | None, *, cursor: str | None, limit: int
    ) -> refs.RefPage:
        self.asked.append(("pick", q, cursor, limit))
        return {"items": list(self.rows.values())[:limit], "next_cursor": None}


def _module(module_id: str, *sources: Any) -> InstalledModule:
    manifest = Manifest.from_dict(
        {
            "id": module_id,
            "name": module_id.title(),
            "version": "0.1.0",
            "requires": {"modules": {}},
        }
    )
    return InstalledModule(manifest, referable=tuple(sources))


class Switches:
    """The modules on, as the registry answers."""

    def __init__(self, *on: str) -> None:
        self.on_now = frozenset(on)

    async def on(self, db: Any, *, fresh: bool = False) -> frozenset[str]:
        return self.on_now


@pytest.fixture(autouse=True)
def kept() -> Iterator[None]:
    """What stood before a test installs its own, put back after it: an
    empty install would wipe what a session's app installed earlier."""
    before = (refs._sources, refs._switches, refs._pointers, refs._pages)
    yield
    refs.install(before[0], before[1], pointers=before[2], pages=before[3])


@pytest.fixture
def tracks() -> Iterator[Tracks]:
    source = Tracks()
    refs.install(refs.build([_module("music", source), _module("blog")]), Switches("music"))
    yield source
    refs.install({}, None)


# --- what a Ref says -----------------------------------------------------------------------


async def test_a_ref_carries_its_caution_and_when_it_last_changed(tracks: Tracks) -> None:
    at = datetime(2026, 12, 14, 9, 30, tzinfo=UTC)
    tracks.rows[ALBUM] = refs.Ref(
        ALBUM, "Tart", "", None, "/tart", True, caution="Contains milk and wheat.", changed=at
    )
    found = await refs.find(None, "music.track", [ALBUM])  # type: ignore[arg-type]
    assert (found[ALBUM].caution, found[ALBUM].changed) == ("Contains milk and wheat.", at)
    page = await refs.pick(None, "music.track", None, cursor=None)  # type: ignore[arg-type]
    assert (page["items"][0].caution, page["items"][0].changed) == ("Contains milk and wheat.", at)


def test_a_ref_says_neither_unless_its_module_does() -> None:
    plain = refs.Ref(ALBUM, "Gather Around", "", None, None, False)
    assert plain.caution is None
    assert plain.changed is None


def test_when_a_ref_changed_names_its_zone() -> None:
    with pytest.raises(ValueError, match="time zone"):
        refs.Ref(ALBUM, "Tart", "", None, None, True, changed=datetime(2026, 12, 14))


# --- the start's checks ------------------------------------------------------------------


def test_only_the_module_that_takes_part_shows() -> None:
    found = refs.build([_module("music", Tracks()), _module("blog")])
    assert list(found) == ["music.track"]


@pytest.mark.parametrize(
    ("module_id", "kind", "label"),
    [
        ("blog", "music.track", "Tracks"),  # another module's type
        ("music", "music", "Tracks"),  # not <module>.<name>
        ("music", "music.Track", "Tracks"),
        ("music", "music.track", ""),  # no label
        ("music", "music." + "t" * 80, "Tracks"),  # longer than a stored type (CubicDev on #153)
    ],
)
def test_a_type_the_module_may_not_give_is_refused(module_id: str, kind: str, label: str) -> None:
    source = Tracks()
    source.type, source.label = kind, label
    with pytest.raises(ValueError, match=module_id):
        refs.build([_module(module_id, source)])


def test_what_isnt_a_source_and_a_type_given_twice_are_refused() -> None:
    with pytest.raises(ValueError, match=r"isn't a refs\.Source"):
        refs.build([_module("music", object())])
    with pytest.raises(ValueError, match="twice"):
        refs.build([_module("music", Tracks(), Tracks())])


def test_load_module_finds_refs_py(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # Discovery itself: a test that builds InstalledModule by hand passes without it.
    package = tmp_path / "pointed_at"
    package.mkdir()
    (package / "__init__.py").write_text("")
    (package / "refs.py").write_text(textwrap.dedent("""
            from kernel import refs

            class Things(refs.Source):
                type = "pointed-at.thing"
                label = "Things"

                async def find(self, db, ids):
                    return {}

                async def pick(self, db, q, *, cursor, limit):
                    return {"items": [], "next_cursor": None}

            REFS = (Things(),)
            """))
    manifest = tmp_path / "module.json"
    manifest.write_text('{"id": "pointed-at", "name": "Pointed at", "version": "0.1.0"}')
    monkeypatch.syspath_prepend(str(tmp_path))
    try:
        found = load_module(manifest)
        assert [source.type for source in found.referable] == ["pointed-at.thing"]
        assert list(refs.build([found])) == ["pointed-at.thing"]
    finally:
        for name in [each for each in sys.modules if each.startswith("pointed_at")]:
            del sys.modules[name]


# --- the reads -----------------------------------------------------------------------------


async def test_types_names_each_type_of_the_modules_on(tracks: Tracks) -> None:
    assert await refs.types(None) == {"music.track": "Tracks"}  # type: ignore[arg-type]
    refs.install(refs.build([_module("music", tracks)]), Switches())
    assert await refs.types(None) == {}  # type: ignore[arg-type]


async def test_find_reaches_the_source_with_each_id_once(tracks: Tracks) -> None:
    gone = uuid.uuid4()
    found = await refs.find(None, "music.track", [ALBUM, ALBUM, DRAFT, gone])  # type: ignore[arg-type]
    assert set(found) == {ALBUM, DRAFT}  # a gone id is left out
    assert (found[ALBUM].live, found[DRAFT].live, found[DRAFT].path) == (True, False, None)
    assert tracks.asked == [("find", (ALBUM, DRAFT, gone))]
    assert await refs.find(None, "music.track", []) == {}  # type: ignore[arg-type]
    assert len(tracks.asked) == 1  # nothing to look up asks nothing


async def test_pick_reaches_the_source_within_its_limits(tracks: Tracks) -> None:
    page = await refs.pick(None, "music.track", "  gather  ", cursor=None, limit=1)  # type: ignore[arg-type]
    assert [each.title for each in page["items"]] == ["Gather Around"]
    assert tracks.asked == [("pick", "gather", None, 1)]
    await refs.pick(None, "music.track", "   ", cursor=None)  # type: ignore[arg-type]
    assert tracks.asked[-1] == ("pick", None, None, refs.PICK_LIMIT)
    for limit in (0, refs.MAX_PICK + 1):
        with pytest.raises(ValueError, match="1 to"):
            await refs.pick(None, "music.track", None, cursor=None, limit=limit)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="at most"):
        await refs.pick(None, "music.track", "x" * (refs.MAX_QUERY + 1), cursor=None)  # type: ignore[arg-type]


async def test_pick_passes_the_cursor_and_the_next_one(tracks: Tracks) -> None:
    async def paged(
        db: AsyncSession, q: str | None, *, cursor: str | None, limit: int
    ) -> refs.RefPage:
        tracks.asked.append(("pick", q, cursor, limit))
        return {"items": [tracks.rows[DRAFT]], "next_cursor": "after-draft"}

    tracks.pick = paged  # type: ignore[method-assign]
    page = await refs.pick(None, "music.track", None, cursor="after-album", limit=1)  # type: ignore[arg-type]
    assert tracks.asked == [("pick", None, "after-album", 1)]
    assert (page["items"], page["next_cursor"]) == ([tracks.rows[DRAFT]], "after-draft")


async def test_a_page_past_its_limit_or_not_of_refs_is_refused(tracks: Tracks) -> None:
    # Cutting it would lose what the next cursor has passed (CubicDev on #153).
    answers: list[Any] = [
        {"items": list(tracks.rows.values()), "next_cursor": None},  # 2 for a limit of 1
        {"items": [object()], "next_cursor": None},
        {"items": [], "next_cursor": 7},
    ]

    async def wrong(db: AsyncSession, q: str | None, *, cursor: str | None, limit: int) -> Any:
        return answers.pop(0)

    tracks.pick = wrong  # type: ignore[method-assign]
    for _ in range(3):
        with pytest.raises(ValueError, match="music"):
            await refs.pick(None, "music.track", None, cursor=None, limit=1)  # type: ignore[arg-type]


async def test_a_type_no_module_on_gives_is_unknown(tracks: Tracks) -> None:
    with pytest.raises(refs.UnknownType):
        await refs.find(None, "shop.product", [ALBUM])  # type: ignore[arg-type]
    refs.install(refs.build([_module("music", tracks)]), Switches("blog"))
    for read in (
        refs.find(None, "music.track", [ALBUM]),  # type: ignore[arg-type]
        refs.pick(None, "music.track", None, cursor=None),  # type: ignore[arg-type]
    ):
        with pytest.raises(refs.UnknownType):
            await read
    assert tracks.asked == []  # a module that's off is never asked


async def test_find_answers_only_what_was_asked(tracks: Tracks) -> None:
    # A source that answers more than it was asked for, or under another id, is held to the ask.
    stray = uuid.uuid4()
    tracks.rows[stray] = refs.Ref(stray, "Stray", "", None, None, True)

    async def everything(db: AsyncSession, ids: Sequence[uuid.UUID]) -> dict[uuid.UUID, refs.Ref]:
        return {ALBUM: tracks.rows[DRAFT], stray: tracks.rows[stray]}

    tracks.find = everything  # type: ignore[method-assign]
    assert await refs.find(None, "music.track", [ALBUM]) == {}  # type: ignore[arg-type]


# --- uses: where a module that points places a thing (decision 0081) ----------------------


class Placements(refs.Pointer):
    """A players module's lists, which hold music's tracks."""

    def __init__(self, label: str, *, holds: Sequence[uuid.UUID] = (ALBUM,)) -> None:
        self.label = label
        self.holds = tuple(holds)
        self.asked: list[tuple[str, tuple[uuid.UUID, ...]]] = []

    async def uses(
        self, db: AsyncSession, type: str, ids: Sequence[uuid.UUID]
    ) -> dict[uuid.UUID, list[refs.Use]]:
        self.asked.append((type, tuple(ids)))
        if type != "music.track":
            return {}
        return {
            each: [refs.Use(f"{self.label} player", f"/admin/{self.label.lower()}")]
            for each in ids
            if each in self.holds
        }


def _pointing(module_id: str, *pointers: Any) -> InstalledModule:
    return InstalledModule(_module(module_id).manifest, pointers=tuple(pointers))


def test_only_a_module_that_points_gives_uses() -> None:
    spotlight = Placements("Spotlight")
    found = refs.build_pointers([_pointing("players", spotlight), _module("music", Tracks())])
    assert found == {"players": (spotlight,)}  # music points at nothing and loses nothing


def test_what_isnt_a_pointer_is_refused() -> None:
    with pytest.raises(ValueError, match=r"players's .* in USES isn't a refs.Pointer"):
        refs.build_pointers([_pointing("players", object())])


def test_load_module_finds_uses_in_refs_py(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # Discovery itself: a test that builds InstalledModule by hand passes without it.
    package = tmp_path / "pointing"
    package.mkdir()
    (package / "__init__.py").write_text("")
    (package / "refs.py").write_text(textwrap.dedent("""
            from kernel import refs

            class Lists(refs.Pointer):
                async def uses(self, db, type, ids):
                    return {}

            USES = (Lists(),)
            """))
    manifest = tmp_path / "module.json"
    manifest.write_text('{"id": "pointing", "name": "Pointing", "version": "0.1.0"}')
    monkeypatch.syspath_prepend(str(tmp_path))
    try:
        found = load_module(manifest)
        assert [type(each).__name__ for each in found.pointers] == ["Lists"]
        assert found.referable == ()
        assert list(refs.build_pointers([found])) == ["pointing"]
    finally:
        for name in [each for each in sys.modules if each.startswith("pointing")]:
            del sys.modules[name]


async def test_uses_asks_every_pointer_of_the_modules_on() -> None:
    spotlight = Placements("Spotlight")
    deck = Placements("Deck", holds=(ALBUM, DRAFT))
    off = Placements("Off")
    pointers = refs.build_pointers([_pointing("players", spotlight, deck), _pointing("radio", off)])
    refs.install({}, Switches("players"), pointers=pointers)
    try:
        found = await refs.uses(None, "music.track", [ALBUM, DRAFT, ALBUM])  # type: ignore[arg-type]
        assert found == {
            ALBUM: [
                refs.Use("Spotlight player", "/admin/spotlight"),
                refs.Use("Deck player", "/admin/deck"),
            ],
            DRAFT: [refs.Use("Deck player", "/admin/deck")],
        }
        assert spotlight.asked == [("music.track", (ALBUM, DRAFT))]  # each id once
        assert off.asked == []  # a module that's off is never asked
        assert await refs.uses(None, "music.track", []) == {}  # type: ignore[arg-type]
        assert len(spotlight.asked) == 1  # nothing to look up asks nothing
    finally:
        refs.install({}, None)


async def test_uses_answers_only_what_was_asked_and_refuses_what_isnt_a_use() -> None:
    stray = uuid.uuid4()
    answers: list[Any] = [
        {stray: [refs.Use("Stray", "/admin/stray")]},  # an id nobody asked for
        {ALBUM: ["Spotlight"]},
        {ALBUM: refs.Use("Spotlight", "/admin/spotlight")},
        None,  # not a mapping at all (CodeRabbit on #179)
        [refs.Use("Spotlight", "/admin/spotlight")],
    ]

    class Wrong(refs.Pointer):
        async def uses(self, db: Any, type: str, ids: Sequence[uuid.UUID]) -> Any:
            return answers.pop(0)

    refs.install({}, None, pointers=refs.build_pointers([_pointing("players", Wrong())]))
    try:
        assert await refs.uses(None, "music.track", [ALBUM]) == {}  # type: ignore[arg-type]
        for _ in range(4):
            with pytest.raises(ValueError, match="players"):
                await refs.uses(None, "music.track", [ALBUM])  # type: ignore[arg-type]
        with pytest.raises(ValueError, match="At most"):
            await refs.uses(None, "music.track", [uuid.uuid4() for _ in range(refs.MAX_IDS + 1)])  # type: ignore[arg-type]
        with pytest.raises(ValueError, match="type"):
            await refs.uses(None, "Music", [ALBUM])  # type: ignore[arg-type]
    finally:
        refs.install({}, None)


# --- pages: an account's page on the site (decision 0090) -----------------------------------

PERSON = uuid.UUID("33333333-3333-4333-8333-333333333333")
STRANGER = uuid.UUID("44444444-4444-4444-8444-444444444444")


def _page(label: str, path: str | None = "/members/petro", *, live: bool = True) -> refs.Ref:
    return refs.Ref(uuid.uuid4(), f"{label}'s page", "", None, path, live)


class MemberPages(refs.Pages):
    """A members module's pages, by the account each belongs to."""

    def __init__(self, rows: dict[uuid.UUID, Any]) -> None:
        self.rows = rows
        self.asked: list[tuple[uuid.UUID, ...]] = []

    async def pages(self, db: AsyncSession, ids: Sequence[uuid.UUID]) -> dict[uuid.UUID, refs.Ref]:
        self.asked.append(tuple(ids))
        return {each: self.rows[each] for each in ids if each in self.rows}


def _paging(module_id: str, *pages: Any) -> InstalledModule:
    return InstalledModule(_module(module_id).manifest, account_pages=tuple(pages))


def test_only_a_module_with_pages_gives_them() -> None:
    members = MemberPages({})
    found = refs.build_pages([_paging("members", members), _module("music", Tracks())])
    assert found == {"members": (members,)}  # music has no pages and loses nothing


def test_what_isnt_a_pages_source_is_refused() -> None:
    with pytest.raises(ValueError, match=r"members's .* in PAGES isn't a refs.Pages"):
        refs.build_pages([_paging("members", object())])


def test_load_module_finds_pages_in_refs_py(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Discovery itself: a test that builds InstalledModule by hand passes without it.
    package = tmp_path / "paging"
    package.mkdir()
    (package / "__init__.py").write_text("")
    (package / "refs.py").write_text(textwrap.dedent("""
            from kernel import refs

            class People(refs.Pages):
                async def pages(self, db, ids):
                    return {}

            PAGES = (People(),)
            """))
    manifest = tmp_path / "module.json"
    manifest.write_text('{"id": "paging", "name": "Paging", "version": "0.1.0"}')
    monkeypatch.syspath_prepend(str(tmp_path))
    try:
        found = load_module(manifest)
        assert [type(each).__name__ for each in found.account_pages] == ["People"]
        assert found.referable == ()
        assert found.pointers == ()
        assert list(refs.build_pages([found])) == ["paging"]
    finally:
        for name in [each for each in sys.modules if each.startswith("paging")]:
            del sys.modules[name]


async def test_pages_asks_the_modules_on_in_id_order_and_the_first_page_wins(
    db: AsyncSession, kept: None
) -> None:
    artists = MemberPages({PERSON: _page("artists", "/artists/petro")})
    members = MemberPages({PERSON: _page("members"), STRANGER: _page("members", "/members/j-tone")})
    zines = MemberPages({STRANGER: _page("zines", "/zines/j-tone")})
    pages = refs.build_pages(
        [_paging("zines", zines), _paging("members", members), _paging("artists", artists)]
    )
    refs.install({}, Switches("members", "artists"), pages=pages)
    nobody = uuid.uuid4()  # no module that's on has a page for them
    found = await refs.pages(db, [PERSON, STRANGER, PERSON, nobody])
    assert {each: page.path for each, page in found.items()} == {
        PERSON: "/artists/petro",
        STRANGER: "/members/j-tone",
    }
    assert artists.asked == [(PERSON, STRANGER, nobody)]  # each id once
    assert members.asked == [(STRANGER, nobody)]  # only what has no page yet
    assert zines.asked == []  # a module that's off is never asked
    assert await refs.pages(db, []) == {}
    assert len(artists.asked) == 1  # nothing to look up asks nothing


async def test_pages_keeps_only_live_pages_with_a_path_for_the_accounts_asked(
    db: AsyncSession, kept: None
) -> None:
    stray = uuid.uuid4()
    odd = MemberPages(
        {
            PERSON: _page("odd", live=False),  # a page the site doesn't show now
            STRANGER: _page("odd", None),  # no page to go to
            ALBUM: "not a Ref",
        }
    )

    async def more(db: AsyncSession, ids: Sequence[uuid.UUID]) -> dict[uuid.UUID, Any]:
        return {**(await MemberPages.pages(odd, db, ids)), stray: _page("odd")}

    odd.pages = more  # type: ignore[method-assign]
    later = MemberPages({PERSON: _page("later", "/later/petro")})
    refs.install(
        {}, None, pages=refs.build_pages([_paging("a-odd", odd), _paging("b-later", later)])
    )
    found = await refs.pages(db, [PERSON, STRANGER, ALBUM])
    assert {each: page.path for each, page in found.items()} == {PERSON: "/later/petro"}
    with pytest.raises(ValueError, match="At most"):
        await refs.pages(db, [uuid.uuid4() for _ in range(refs.MAX_IDS + 1)])


class Divides(refs.Pages):
    """A source whose own query fails in the database, as a bad migration would."""

    async def pages(self, db: AsyncSession, ids: Sequence[uuid.UUID]) -> dict[uuid.UUID, refs.Ref]:
        await db.execute(text("SELECT 1 / 0"))
        return {}


class Answers(refs.Pages):
    """A source that answers something that isn't a mapping at all."""

    async def pages(self, db: AsyncSession, ids: Sequence[uuid.UUID]) -> Any:
        return [_page("answers")]


async def test_a_failing_source_is_no_page_and_the_next_still_answers(
    db: AsyncSession, kept: None, caplog: pytest.LogCaptureFixture
) -> None:
    members = MemberPages({PERSON: _page("members")})
    pages = refs.build_pages(
        [
            _paging("a-divides", Divides()),
            _paging("b-answers", Answers()),
            _paging("c-members", members),
        ]
    )
    refs.install({}, None, pages=pages)
    with caplog.at_level(logging.WARNING, logger="kernel.refs"):
        found = await refs.pages(db, [PERSON])
    assert {each: page.path for each, page in found.items()} == {PERSON: "/members/petro"}
    assert (await db.execute(text("SELECT 1"))).scalar() == 1  # the request's session reads on
    logged = caplog.text
    assert "a-divides" in logged
    assert "DBAPIError" in logged
    assert "division by zero" not in logged  # the error's type, never its message
    assert "b-answers" in logged


# --- pins and deletes: a delete can't race a new reference (decision 0092) ------------------

SHELF = "kernel_refs_race"
FIRST = uuid.UUID("55555555-5555-4555-8555-555555555555")
SECOND = uuid.UUID("66666666-6666-4666-8666-666666666666")
TRY = {
    True: text("SELECT pg_try_advisory_xact_lock_shared(:kind, :key)"),
    False: text("SELECT pg_try_advisory_xact_lock(:kind, :key)"),
}


def _key(each: uuid.UUID) -> int:
    """A thing's lock, as the contract gives it: `type:id`'s crc32, as kernel.search makes one."""
    return search.lock_key("music.track", each)


async def _free(database: Database, each: uuid.UUID, *, shared: bool) -> bool:
    """Whether another connection could take the thing's lock now: tried, then let go."""
    async with database.sessions() as other:
        got = await other.scalar(TRY[shared], {"kind": 84712036, "key": _key(each)})
        await other.rollback()
    return bool(got)


class Shelf(refs.Source):
    """music's tracks, rows of a real table, so a read sees only what's committed."""

    type = "music.track"
    label = "Tracks"

    async def find(self, db: AsyncSession, ids: Sequence[uuid.UUID]) -> dict[uuid.UUID, refs.Ref]:
        there = await db.scalars(
            text(
                "SELECT id FROM kernel_refs_race WHERE kind = 'thing' AND id = ANY(CAST(:ids AS uuid[]))"
            ),
            {"ids": list(ids)},
        )
        return {each: refs.Ref(each, "Track", "", None, None, True) for each in there}

    async def pick(
        self, db: AsyncSession, q: str | None, *, cursor: str | None, limit: int
    ) -> refs.RefPage:
        return {"items": [], "next_cursor": None}


class Lists(refs.Pointer):
    """A players module's lists of tracks, rows of the same table."""

    async def uses(
        self, db: AsyncSession, type: str, ids: Sequence[uuid.UUID]
    ) -> dict[uuid.UUID, list[refs.Use]]:
        placed = await db.scalars(
            text(
                "SELECT id FROM kernel_refs_race WHERE kind = 'use' AND id = ANY(CAST(:ids AS uuid[]))"
            ),
            {"ids": list(ids)},
        )
        return {each: [refs.Use("Lists player", "/admin/lists")] for each in placed}


@pytest_asyncio.fixture(loop_scope="session")
async def shelf(database: Database) -> AsyncIterator[Database]:
    """The table, holding FIRST as a track, with music and players on."""
    async with database.sessions() as db:
        await db.execute(text("DROP TABLE IF EXISTS kernel_refs_race"))
        await db.execute(
            text("CREATE TABLE kernel_refs_race (id uuid NOT NULL, kind text NOT NULL)")
        )
        await db.execute(text("INSERT INTO kernel_refs_race VALUES (:id, 'thing')"), {"id": FIRST})
        await db.commit()
    refs.install(
        refs.build([_module("music", Shelf())]),
        None,
        pointers=refs.build_pointers([_pointing("players", Lists())]),
    )
    try:
        yield database
    finally:
        async with database.sessions() as db:
            await db.execute(text("DROP TABLE kernel_refs_race"))
            await db.commit()


WAITER = text(
    "SELECT count(*) FROM pg_locks WHERE locktype = 'advisory' AND objsubid = 2"
    " AND classid = CAST(:kind AS oid) AND objid = CAST(:key AS oid) AND NOT granted"
)


async def _waits(database: Database, task: asyncio.Task[Any], each: uuid.UUID, what: str) -> None:
    """Until Postgres shows a request waiting on the thing's lock, at most 5 s.

    A task not yet done may not have asked for the lock at all (CodeRabbit on #240).
    """
    key = _key(each) & 0xFFFFFFFF  # pg_locks shows the second int4 as an oid
    async with database.sessions() as looking:
        for _ in range(100):
            assert not task.done(), f"{what} didn't wait for the lock"
            if await looking.scalar(WAITER, {"kind": 84712036, "key": key}):
                return
            await asyncio.sleep(0.05)
    raise AssertionError(f"{what} never asked for the lock")


@pytest.mark.db
async def test_a_pin_holds_off_a_delete_but_not_another_pin(shelf: Database) -> None:
    async with shelf.sessions() as saving:
        found = await refs.find(saving, "music.track", [FIRST], pin=True)
        assert set(found) == {FIRST}
        assert not await _free(shelf, FIRST, shared=False)  # a delete waits
        assert await _free(shelf, FIRST, shared=True)  # another save doesn't
        await saving.commit()
    assert await _free(shelf, FIRST, shared=False)  # until the transaction ends
    async with shelf.sessions() as reading:
        await refs.find(reading, "music.track", [FIRST])  # a read for display takes none
        assert await _free(shelf, FIRST, shared=False)


@pytest.mark.db
async def test_a_delete_holds_off_a_pin(shelf: Database) -> None:
    async with shelf.sessions() as deleting:
        assert await refs.uses(deleting, "music.track", [FIRST], deleting=True) == {}
        assert not await _free(shelf, FIRST, shared=True)
        await deleting.rollback()
    assert await _free(shelf, FIRST, shared=True)
    async with shelf.sessions() as showing:
        await refs.uses(showing, "music.track", [FIRST])  # "Used in" takes none
        assert await _free(shelf, FIRST, shared=True)


@pytest.mark.db
async def test_a_delete_waiting_on_a_pin_then_sees_its_use(shelf: Database) -> None:
    async with shelf.sessions() as saving:
        assert set(await refs.find(saving, "music.track", [FIRST], pin=True)) == {FIRST}
        await saving.execute(
            text("INSERT INTO kernel_refs_race VALUES (:id, 'use')"), {"id": FIRST}
        )

        async def delete() -> dict[uuid.UUID, list[refs.Use]]:
            async with shelf.sessions() as deleting:
                return await refs.uses(deleting, "music.track", [FIRST], deleting=True)

        waiting = asyncio.create_task(delete())
        await _waits(shelf, waiting, FIRST, "the delete")
        await saving.commit()
    assert await waiting == {FIRST: [refs.Use("Lists player", "/admin/lists")]}


@pytest.mark.db
async def test_a_pin_waiting_on_a_delete_then_finds_it_gone(shelf: Database) -> None:
    async with shelf.sessions() as deleting:
        assert await refs.uses(deleting, "music.track", [FIRST], deleting=True) == {}
        await deleting.execute(text("DELETE FROM kernel_refs_race WHERE id = :id"), {"id": FIRST})

        async def save() -> dict[uuid.UUID, refs.Ref]:
            async with shelf.sessions() as saving:
                return await refs.find(saving, "music.track", [FIRST], pin=True)

        waiting = asyncio.create_task(save())
        await _waits(shelf, waiting, FIRST, "the save")
        await deleting.commit()
    assert await waiting == {}


@pytest.mark.db
async def test_deletes_of_the_same_things_in_any_order_never_deadlock(shelf: Database) -> None:
    backwards = sorted([FIRST, SECOND], key=_key, reverse=True)  # given against the locks' order
    async with shelf.sessions() as first, shelf.sessions() as second:
        await refs.uses(first, "music.track", [backwards[1]], deleting=True)

        async def both() -> None:
            await refs.uses(second, "music.track", backwards, deleting=True)

        waiting = asyncio.create_task(both())
        # Waiting on the lock the first holds, the lowest key, which it asks first.
        await _waits(shelf, waiting, backwards[1], "the second delete")
        # Taken in their order, the second holds nothing yet, so the first takes the other.
        await asyncio.wait_for(refs.uses(first, "music.track", [backwards[0]], deleting=True), 5)
        await first.commit()
        await asyncio.wait_for(waiting, 5)
        await second.rollback()


@pytest.mark.db
async def test_the_checks_come_before_any_lock(shelf: Database) -> None:
    many = [FIRST, *(uuid.uuid4() for _ in range(refs.MAX_IDS))]
    async with shelf.sessions() as db:
        with pytest.raises(refs.UnknownType):
            await refs.find(db, "radio.show", [FIRST], pin=True)
        with pytest.raises(ValueError, match="At most"):
            await refs.find(db, "music.track", many, pin=True)
        with pytest.raises(ValueError, match="At most"):
            await refs.uses(db, "music.track", many, deleting=True)
        with pytest.raises(ValueError, match="type"):
            await refs.uses(db, "Music", [FIRST], deleting=True)
        assert await _free(shelf, FIRST, shared=False)
        await db.rollback()


def test_the_lock_class_is_the_kernels_next() -> None:
    assert refs.LOCK_CLASS == 84712036

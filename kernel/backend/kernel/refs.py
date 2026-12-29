"""Item references: what another module may point at (decision 0072, hook
11; `dev plans/contracts/featured.md` §2, "The hook"; SPEC.md
sections 6 and 7).

A module whose things another may pick, list or show as gone gives a source
for each kind of thing in its `refs.py`:

    class Tracks(refs.Source):
        type = "discography.track"
        label = "Tracks"

        async def find(self, db, ids):
            return {track.id: refs.Ref(track.id, track.title, ...) for track in ...}

        async def pick(self, db, q, *, cursor, limit):
            return {"items": [...], "next_cursor": None}

    REFS = (Tracks(),)

A module that points at things (featured's slots) stores `{type, id}` and
asks `kernel.refs`, never the module: so neither requires the other. A module
that doesn't take part gives no `refs.py` and loses nothing.

- **`find`** answers the things among `ids` that are there, drafts too, each
  with `live` saying whether the site shows it now; an id left out is gone.
- **`pick`** answers a page of things to choose from, matching `q`.
- **`caution` and `changed`** (decision 0125) are the owning module's to give:
  words that go wherever the thing is offered, and when its people last put it
  right. A module that says neither loses nothing.
- **Only the modules that are on are asked:** a type whose module is off,
  or that no module gives, is `UnknownType`.
- **No HTTP route of the kernel's:** a module that points answers through
  its own routes, under its own permission.

**Uses** (decision 0081): a module that points MAY say where it places
another's things, so the module that owns them can show "Used in" and hold a
delete. Its `refs.py` gives `USES`, each a `refs.Pointer`:

    class Placements(refs.Pointer):
        async def uses(self, db, type, ids):
            return {item_id: [refs.Use("Videos player", "/admin/featured?slot=videos")], ...}

    USES = (Placements(),)

`kernel.refs.uses(db, type, ids)` asks the pointers of the modules that are
on. A pointer's error is its caller's: a delete it guards fails rather than
lose a use.

**Pins and deletes** (decision 0092): a save and a delete of the same thing
queue rather than race, so a use is never saved for a thing just deleted. A
module that gives `USES` checks each thing it newly stores with
`find(db, type, ids, pin=True)`, in the transaction that stores it; a module
that holds a delete while there's a use locks its own row, then reads
`uses(db, type, ids, deleting=True)` in the transaction that deletes. A read
for display passes neither and takes no lock.
"""

from __future__ import annotations

import logging
import re
import uuid
import zlib
from abc import ABC, abstractmethod
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import TYPE_CHECKING, Protocol, TypedDict

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

if TYPE_CHECKING:
    from kernel.modules import InstalledModule

log = logging.getLogger(__name__)

#: A thing's type, `<module id>.<name>`, as discography's `discography.track`,
#: and its longest: what a module that points stores it in (CubicDev on #153).
TYPE = re.compile(r"[a-z][a-z0-9-]*\.[a-z][a-z0-9_]*")
MAX_TYPE = 80
#: The ids one `find` may ask for.
MAX_IDS = 200
#: A page of `pick`: its size when none is asked, and the largest.
PICK_LIMIT = 20
MAX_PICK = 50
#: The characters of a `pick`'s words.
MAX_QUERY = 200
#: The first key of a thing's lock (decision 0092):
#: pg_advisory_xact_lock[_shared](LOCK_CLASS, lock_key(type, id)).
LOCK_CLASS = 84712036

_PIN = text("SELECT pg_advisory_xact_lock_shared(:kind, :key)")
_DELETE = text("SELECT pg_advisory_xact_lock(:kind, :key)")


def lock_key(type: str, id: uuid.UUID) -> int:
    """The second key of a thing's lock: `type:id`'s crc32, made as
    `kernel.search.lock_key` makes one. Two things that share a key only
    queue behind each other."""
    return zlib.crc32(f"{type}:{id}".encode()) - 2**31


async def _lock(db: AsyncSession, type: str, ids: Sequence[uuid.UUID], *, shared: bool) -> None:
    """Each thing's lock until the transaction ends, taken in the keys'
    order, so two calls locking the same things never deadlock."""
    for key in sorted({lock_key(type, each) for each in ids}):
        await db.execute(_PIN if shared else _DELETE, {"kind": LOCK_CLASS, "key": key})


@dataclass(frozen=True)
class Ref:
    """One thing as a module that points at it shows it."""

    id: uuid.UUID
    #: "Catalyst (full album)".
    title: str
    #: The words under it: "Catalyst, petro and J Tone".
    line: str
    #: A small picture's address, such as a cover's, or None.
    image: str | None
    #: Its page on the site while the site shows it, else None.
    path: str | None
    #: Whether the site shows it now.
    live: bool
    #: Whether people may respond to it now, such as comment on it: a post's
    #: "Allow comments" (decision 0069). True unless its module says otherwise.
    open: bool = True
    #: Words that go wherever the thing is offered, such as a dish's allergen
    #: line, or None (decision 0125). A module that offers
    #: the thing as a choice shows them with it.
    caution: str | None = None
    #: When its people last put it right (a dish's sign-off), or None while they
    #: haven't or its module doesn't say (decision 0125). A module that wrote
    #: something about the thing keeps it, and asks for another look once it's
    #: different.
    changed: datetime | None = None

    def __post_init__(self) -> None:
        if self.changed is not None and self.changed.utcoffset() is None:
            raise ValueError("refs.Ref: `changed` names its time zone.")


@dataclass(frozen=True)
class Use:
    """Where a module places a thing: `label` names the place for people
    ("Videos player"), `link` goes to it on the admin."""

    label: str
    link: str


class RefPage(TypedDict):
    items: list[Ref]
    next_cursor: str | None


class Source(ABC):
    """A module's things of one type, `type`, named `label` ("Tracks")."""

    type: str
    label: str

    @abstractmethod
    async def find(self, db: AsyncSession, ids: Sequence[uuid.UUID]) -> dict[uuid.UUID, Ref]:
        """The things among `ids` that are there, drafts too, by id: an id
        left out is gone."""

    @abstractmethod
    async def pick(
        self, db: AsyncSession, q: str | None, *, cursor: str | None, limit: int
    ) -> RefPage:
        """A page of things to choose from, drafts too: those matching `q`
        when it's given, newest edit first, at most `limit`."""


class Pointer(ABC):
    """A module's places for other modules' things (decision 0081)."""

    @abstractmethod
    async def uses(
        self, db: AsyncSession, type: str, ids: Sequence[uuid.UUID]
    ) -> dict[uuid.UUID, list[Use]]:
        """Where each thing of `type` among `ids` is placed: an id left out is
        placed nowhere."""


class Pages(ABC):
    """A module's pages for people: the page the site shows for an account,
    such as roster's member page (decision 0090)."""

    @abstractmethod
    async def pages(self, db: AsyncSession, ids: Sequence[uuid.UUID]) -> dict[uuid.UUID, Ref]:
        """The accounts among `ids` with a page the site shows now, by account
        id, each as the module's own thing, `path` its page: an id left out
        has none."""


class UnknownType(LookupError):
    """A type no module that's on gives."""


class _Switches(Protocol):
    async def on(self, db: AsyncSession, *, fresh: bool = False) -> frozenset[str]: ...


# --- the start's checks ------------------------------------------------------------------


def build(installed: Iterable[InstalledModule]) -> dict[str, Source]:
    """Every type another module may point at, and its source. ValueError,
    naming the module, for what isn't a source, a type that isn't the
    module's own `<id>.<name>`, a source without a label, or a type given twice."""
    found: dict[str, Source] = {}
    for module in installed:
        for source in module.referable:
            if not isinstance(source, Source):
                raise ValueError(f"{module.id}'s {source!r} in REFS isn't a refs.Source.")
            kind = getattr(source, "type", None)
            if (
                not isinstance(kind, str)
                or len(kind) > MAX_TYPE
                or not TYPE.fullmatch(kind)
                or kind.partition(".")[0] != module.id
            ):
                raise ValueError(
                    f"{module.id} may only give {module.id}.<name> types in REFS, "
                    f"{MAX_TYPE} characters at most, not {kind!r}."
                )
            label = getattr(source, "label", None)
            if not isinstance(label, str) or not label.strip():
                raise ValueError(f"{module.id}'s {kind} in REFS has no label.")
            if kind in found:
                raise ValueError(f"The type {kind} is given twice in REFS.")
            found[kind] = source
    return found


def build_pointers(installed: Iterable[InstalledModule]) -> dict[str, tuple[Pointer, ...]]:
    """Each module that points, by id, and its pointers. ValueError, naming
    the module, for what isn't a pointer."""
    found: dict[str, tuple[Pointer, ...]] = {}
    for module in installed:
        for pointer in module.pointers:
            if not isinstance(pointer, Pointer):
                raise ValueError(f"{module.id}'s {pointer!r} in USES isn't a refs.Pointer.")
        if module.pointers:
            found[module.id] = tuple(module.pointers)
    return found


def build_pages(installed: Iterable[InstalledModule]) -> dict[str, tuple[Pages, ...]]:
    """Each module with pages for people, by id, and its sources (decision
    0090). ValueError, naming the module, for what isn't a `refs.Pages`."""
    found: dict[str, tuple[Pages, ...]] = {}
    for module in installed:
        for source in module.account_pages:
            if not isinstance(source, Pages):
                raise ValueError(f"{module.id}'s {source!r} in PAGES isn't a refs.Pages.")
        if module.account_pages:
            found[module.id] = tuple(module.account_pages)
    return found


_sources: dict[str, Source] = {}
_pointers: dict[str, tuple[Pointer, ...]] = {}
_pages: dict[str, tuple[Pages, ...]] = {}
_switches: _Switches | None = None


def install(
    sources: Mapping[str, Source],
    switches: _Switches | None,
    *,
    pointers: Mapping[str, Sequence[Pointer]] | None = None,
    pages: Mapping[str, Sequence[Pages]] | None = None,
) -> None:
    """Sets the sources, the pointers and the pages for people, and the
    modules' switches it asks which are on: `assemble` calls it. Without
    switches, every module counts as on."""
    global _sources, _pointers, _pages, _switches
    _sources = dict(sources)
    _pointers = {module: tuple(found) for module, found in (pointers or {}).items()}
    _pages = {module: tuple(found) for module, found in (pages or {}).items()}
    _switches = switches


async def _modules_on(db: AsyncSession) -> frozenset[str] | None:
    """The modules on, or None while there are no switches (all on)."""
    return None if _switches is None else await _switches.on(db)


async def _on(db: AsyncSession) -> dict[str, Source]:
    if _switches is None:
        return dict(_sources)
    on = await _switches.on(db)
    return {kind: source for kind, source in _sources.items() if kind.partition(".")[0] in on}


async def _source(db: AsyncSession, kind: str) -> Source:
    found = (await _on(db)).get(kind)
    if found is None:
        raise UnknownType(f"No module that's on gives the type {kind!r}.")
    return found


# --- the reads ---------------------------------------------------------------------------


async def types(db: AsyncSession) -> dict[str, str]:
    """Each type of the modules on, by type: its label."""
    return {kind: source.label for kind, source in sorted((await _on(db)).items())}


async def find(
    db: AsyncSession, type: str, ids: Iterable[uuid.UUID], *, pin: bool = False
) -> dict[uuid.UUID, Ref]:
    """The things of `type` among `ids` that are there, by id: an id left out
    is gone. Each id is asked once, and only what was asked is answered.
    UnknownType for a type no module on gives; ValueError past MAX_IDS.

    `pin`, for a module storing them as uses (decision 0092): each thing is
    locked, shared, before the source is asked, until the transaction ends.
    A delete reading `uses(..., deleting=True)` waits for it and then sees
    the use; one already under way makes this wait, then find the thing
    gone. Pins never wait for each other."""
    wanted = list(dict.fromkeys(ids))
    source = await _source(db, type)
    if not wanted:
        return {}
    if len(wanted) > MAX_IDS:
        raise ValueError(f"At most {MAX_IDS} ids are looked up at once.")
    if pin:
        await _lock(db, type, wanted, shared=True)
    answered = await source.find(db, wanted)
    asked = set(wanted)
    return {
        each: ref
        for each, ref in answered.items()
        if each in asked and isinstance(ref, Ref) and ref.id == each
    }


async def pick(
    db: AsyncSession, type: str, q: str | None, *, cursor: str | None, limit: int = PICK_LIMIT
) -> RefPage:
    """A page of things of `type` to choose from, matching `q` when it has
    words. UnknownType for a type no module on gives; ValueError for a limit
    outside 1 to MAX_PICK or words past MAX_QUERY, and for a source's page
    that holds more than `limit`, or anything but a `Ref`, or a cursor that
    isn't a string: cutting it would lose what its next cursor has passed
    (CubicDev on #153)."""
    if not 1 <= limit <= MAX_PICK:
        raise ValueError(f"A page holds 1 to {MAX_PICK} things.")
    words = (q or "").strip() or None
    if words is not None and len(words) > MAX_QUERY:
        raise ValueError(f"A search is at most {MAX_QUERY} characters.")
    source = await _source(db, type)
    page = await source.pick(db, words, cursor=cursor, limit=limit)
    items, after = page.get("items"), page.get("next_cursor")
    if (
        not isinstance(items, list)
        or len(items) > limit
        or not all(isinstance(each, Ref) for each in items)
        or not (after is None or isinstance(after, str))
    ):
        raise ValueError(
            f"{type.partition('.')[0]}'s {type} answered a page that isn't at most {limit} refs.Ref "
            "with a string or null next_cursor."
        )
    return {"items": items, "next_cursor": after}


async def uses(
    db: AsyncSession, type: str, ids: Iterable[uuid.UUID], *, deleting: bool = False
) -> dict[uuid.UUID, list[Use]]:
    """Where each thing of `type` among `ids` is placed, by every pointer of
    the modules that are on, in their id order: an id left out is placed
    nowhere. Each id is asked once, and only what was asked is answered.
    ValueError for a type that isn't `<id>.<name>`, past MAX_IDS, and for a
    pointer's answer that isn't lists of `refs.Use`, naming its module.

    `deleting`, for the module about to delete them (decision 0092), after
    it has locked its own rows: each thing is locked, alone, before the
    pointers are asked, until the transaction ends. It waits for every pin
    held, so it sees each one's use; a pin asked meanwhile waits for it."""
    if len(type) > MAX_TYPE or not TYPE.fullmatch(type):
        raise ValueError(f"{type!r} isn't a type: <module id>.<name>.")
    wanted = list(dict.fromkeys(ids))
    if not wanted:
        return {}
    if len(wanted) > MAX_IDS:
        raise ValueError(f"At most {MAX_IDS} ids are looked up at once.")
    if deleting:
        await _lock(db, type, wanted, shared=False)
    on = await _modules_on(db)
    asked = set(wanted)
    found: dict[uuid.UUID, list[Use]] = {}
    for module, pointers in sorted(_pointers.items()):
        if on is not None and module not in on:
            continue
        for pointer in pointers:
            answered = await pointer.uses(db, type, wanted)
            if not isinstance(answered, dict):
                raise ValueError(
                    f"{module}'s USES answered {type} with something that isn't a mapping "
                    "of ids to lists of refs.Use."
                )
            for each, places in answered.items():
                if not isinstance(places, list) or not all(isinstance(use, Use) for use in places):
                    raise ValueError(
                        f"{module}'s USES answered {type} with something that isn't a list "
                        "of refs.Use."
                    )
                if each in asked and places:
                    found.setdefault(each, []).extend(places)
    return found


async def pages(db: AsyncSession, ids: Iterable[uuid.UUID]) -> dict[uuid.UUID, Ref]:
    """The page the site shows for each account among `ids` (decision 0090),
    by account id: an id left out has none. The modules that are on are asked
    in their id order, each only for the accounts still without a page, so
    the first page wins; an answer for an account not asked, one the site
    doesn't show (`live` false, or no `path`), or anything but a `Ref` is
    dropped. A source that fails, or answers what isn't a mapping, gives no
    page: it's logged by its module and its error's type, never its message,
    and asked in a savepoint, so the request's session reads on.
    ValueError past MAX_IDS."""
    wanted = list(dict.fromkeys(ids))
    if not wanted:
        return {}
    if len(wanted) > MAX_IDS:
        raise ValueError(f"At most {MAX_IDS} ids are looked up at once.")
    on = await _modules_on(db)
    found: dict[uuid.UUID, Ref] = {}
    for module, sources in sorted(_pages.items()):
        if on is not None and module not in on:
            continue
        for source in sources:
            left = [each for each in wanted if each not in found]
            if not left:
                return found
            answered = await _ask_pages(db, module, source, left)
            for each in left:
                page = answered.get(each)
                if isinstance(page, Ref) and page.live and page.path:
                    found[each] = page
    return found


async def _ask_pages(
    db: AsyncSession, module: str, source: Pages, ids: list[uuid.UUID]
) -> Mapping[uuid.UUID, object]:
    try:
        # A savepoint of its own, as entitlements' sources are: a database error
        # rolls back only this source's reads, and the next module's still run.
        async with db.begin_nested():
            answered = await source.pages(db, ids)
    except Exception as error:  # a source's failure is no page, never a 500
        log.warning("%s's pages failed (%s): no page.", module, type(error).__name__)
        return {}
    if not isinstance(answered, Mapping):
        log.warning("%s's pages answered something that isn't a mapping: no page.", module)
        return {}
    return answered

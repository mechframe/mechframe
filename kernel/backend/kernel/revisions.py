"""What staff write is kept: every save, and a trash (decision 0134, hook 15;
`dev plans/contracts/revisions.md`; SPEC.md sections 6, 7 and 10).

A module with something staff write and delete gives a source for each kind of
it in its `revisions.py`, and its manifest's `content_types` says
`"revisions": true` for that kind:

    class Posts(revisions.Source):
        type = "blog.post"
        label = "Post"
        edit = "blog.post.write"
        delete = "blog.post.publish"
        link = "/admin/blog/{id}"
        labels = {"title": "Title", "body": "Post", "cover_id": "Cover picture"}

        async def fields(self, db, id): ...
        async def put_back(self, db, id, values, *, version, by): ...
        async def make_again(self, db, id, fields, *, by): ...
        async def let_go(self, db, id, fields): ...

    REVISIONS = (Posts(),)

and its service says so in three places, each in its own transaction:

    await revisions.before(db, "blog.post", post.id)            # a save: the row locked, not changed yet
    await revisions.keep(db, "blog.post", post.id, by=by)       # the same save, once it's changed
    await revisions.trash(db, "blog.post", post.id, by=by)      # a delete, before its rows go

A module that gives no source stays as it was: its deletes are final and its
dialogs say so.

**Versions.** `keep` stores the thing as the save left it: a save that changed
nothing keeps nothing, and one person's saves within 10 minutes of the first
are one version, unless the thing went live between them. `before` stores it as
it stood when nothing says so yet, so a thing older than this hook loses
nothing to its first save. The newest 50 of each thing are kept. A save goes
live at once in every module, so the newest is always what the site shows. Over
1 MiB of fields a version keeps its number, its day and its person alone.

**The trash.** `trash` copies the thing into `kernel_trash`, and the module then
deletes its rows as it always has, so no query of anyone's has to leave trashed
things out. What a delete can't undo waits for `let_go`: freeing pictures,
deleting uploaded files, forgetting plays. It comes 30 days later, or at Delete
forever. Restored, a thing has its old id, and is a draft.

**Never in `values`:** a sign-off, a published state, a stock count, or a price
another company holds. What making the thing again needs of those, such as the day
it first went live, goes in `aside`, which only the trash keeps.

**An older release's fields.** `put_back` is given every field the type has now:
one the version didn't have yet is as the thing has it today, and one the type
no longer has is dropped.

**People.** A version names who saved it by id alone, gone with the account. A
thing that was somebody's (`Fields.owner`, a member's profile) goes with them:
its versions and what's in the trash, when their account is erased. A field that
holds an account (a post's author) is named in its source's `people`: it reads as
that person's name while they're here, and is null everywhere once they aren't.
"""

from __future__ import annotations

import json
import logging
import uuid
import zlib
from abc import ABC, abstractmethod
from collections.abc import Iterable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta
from typing import TYPE_CHECKING, Any, ClassVar, Protocol

from sqlalchemy import and_, delete, exists, func, or_, select, text, tuple_, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from kernel import audit, clock, jobs, people
from kernel.auth.permissions import KERNEL_PERMISSIONS, can
from kernel.errors import Problem
from kernel.models import Revision, Trash
from kernel.refs import MAX_TYPE, TYPE

if TYPE_CHECKING:
    from kernel.modules import InstalledModule

log = logging.getLogger(__name__)

#: The versions kept of each thing, the newest.
KEPT = 50
#: How long one person's saves are one version, from the first of them.
TOGETHER = timedelta(minutes=10)
#: How long a deleted thing is held.
HELD = timedelta(days=30)
#: The largest `values` a version keeps, in bytes of JSON (UTF-8). What's in the
#: trash is kept whole whatever its size.
MAX_BYTES = 1024 * 1024
MAX_TITLE = 300
#: The first key of a thing's lock, beside `kernel.refs`' own:
#: pg_advisory_xact_lock(LOCK_CLASS, crc32 of type:id).
LOCK_CLASS = 84712037

_LOCK = text("SELECT pg_advisory_xact_lock(:kind, :key)")


@dataclass(frozen=True)
class Fields:
    """A thing as it stands, as its source reads it."""

    #: Its name in the lists: a post's title.
    title: str
    #: Whether the site shows it now.
    live: bool
    #: What its editor saves, by the source's `labels`' keys: JSON values only.
    values: Mapping[str, Any]
    #: What `make_again` needs that isn't the editor's to change: JSON too, and
    #: only the trash keeps it.
    aside: Mapping[str, Any] = field(default_factory=dict)
    #: The account the thing is, or whose it is: a member's profile. Erasing the
    #: account erases the thing's versions, and lets go of it if it's trashed.
    owner: uuid.UUID | None = None
    #: Things inside it that other modules may keep something about, as
    #: `(type, id)`: a release's tracks. `trashed` answers for them too.
    holds: tuple[tuple[str, uuid.UUID], ...] = ()
    #: When it was last saved, for a version made of what stood before.
    saved_at: datetime | None = None


@dataclass(frozen=True)
class Restored:
    """What a source brought back: the thing's `version` now, for the editor's
    next save, and what couldn't come with it, each as it reads in the middle of
    a sentence ("the cover picture")."""

    version: int | None = None
    left_out: Sequence[str] = ()
    #: Whether the site shows it already. The kernel fills it in for what comes out
    #: of the trash: true only of what has no draft of its own.
    live: bool = False


class Source(ABC):
    """A module's things of one type that staff write."""

    #: `<module id>.<name>`, as its manifest's `content_types` has it.
    type: str
    #: One of them, as Trash says it: "Post".
    label: str
    #: The permission that sees its versions and brings one back: the one its
    #: editor saves with.
    edit: str
    #: The permission that deletes it, so sees it in the trash, restores it and
    #: deletes it forever.
    delete: str
    #: The permissions that are enough for a thing that's their own, `Fields.owner`.
    edit_own: str | None = None
    delete_own: str | None = None
    #: Its editor's address, with `{id}` where the id goes, or None.
    link: str | None = None
    #: Each field its editor saves, in the editor's order, and the field's label.
    labels: ClassVar[Mapping[str, str]]
    #: Those of `labels` that hold an account's id, or null: a post's author.
    people: ClassVar[tuple[str, ...]] = ()

    @abstractmethod
    async def fields(self, db: AsyncSession, id: uuid.UUID) -> Fields | None:
        """The thing as it stands in `db`'s transaction, or None: there's none."""

    async def words(self, db: AsyncSession, values: Mapping[str, Any]) -> Mapping[str, str]:
        """The words for the values that aren't words already: an id's name, a
        picture's. A field left out reads as `plain` has it, and one of `people`
        as that person's name. Asked when someone looks, never stored, so
        nobody's name is kept here."""
        return {}

    @abstractmethod
    async def put_back(
        self,
        db: AsyncSession,
        id: uuid.UUID,
        values: Mapping[str, Any],
        *,
        version: int,
        by: uuid.UUID,
    ) -> Restored:
        """Saves `values` over the thing through the module's own save, with its
        checks: 409 when `version` isn't the thing's own any more."""

    @abstractmethod
    async def make_again(
        self, db: AsyncSession, id: uuid.UUID, fields: Fields, *, by: uuid.UUID
    ) -> Restored:
        """The deleted thing, made again under its old `id` as a draft, at the next
        free address if its own was taken. One that has no draft of its own goes
        back into what it was part of (a song on its album), and the note says so
        when that's on the site. `fields.values` may lack a field the type has had
        only since."""

    @abstractmethod
    async def let_go(self, db: AsyncSession, id: uuid.UUID, fields: Fields) -> None:
        """What the module's delete put off, for good: its pictures' uses, its
        files, what others keep about it. It runs with the module off too."""


class Unknown(LookupError):
    """A type no installed module gives a source for."""


class _Switches(Protocol):
    async def on(self, db: AsyncSession, *, fresh: bool = False) -> frozenset[str]: ...


# --- the start's checks ------------------------------------------------------------------


def _permissions(module: InstalledModule) -> set[str]:
    return set(KERNEL_PERMISSIONS) | {
        str(entry.get("key"))
        for entry in module.manifest.raw.get("permissions") or []
        if isinstance(entry, dict)
    }


def _check(module: InstalledModule, source: object) -> Source:
    if not isinstance(source, Source):
        raise ValueError(f"{module.id}'s {source!r} in REVISIONS isn't a revisions.Source.")
    kind = getattr(source, "type", None)
    if (
        not isinstance(kind, str)
        or len(kind) > MAX_TYPE
        or not TYPE.fullmatch(kind)
        or kind.partition(".")[0] != module.id
    ):
        raise ValueError(
            f"{module.id} may only give {module.id}.<name> types in REVISIONS, "
            f"{MAX_TYPE} characters at most, not {kind!r}."
        )
    label = getattr(source, "label", None)
    if not isinstance(label, str) or not label.strip():
        raise ValueError(f"{module.id}'s {kind} in REVISIONS has no label.")
    known = _permissions(module)
    for name in ("edit", "delete", "edit_own", "delete_own"):
        permission = getattr(source, name, None)
        if permission is None and name.endswith("_own"):
            continue
        if permission not in known:
            raise ValueError(
                f"{module.id}'s {kind} in REVISIONS has the {name} permission {permission!r}, "
                "which its module.json doesn't list."
            )
    labels = getattr(source, "labels", None)
    if (
        not isinstance(labels, Mapping)
        or not labels
        or not all(
            isinstance(each, str) and each.strip() for pair in labels.items() for each in pair
        )
    ):
        raise ValueError(f"{module.id}'s {kind} in REVISIONS has no labels for its fields.")
    if not set(source.people) <= set(labels):
        raise ValueError(f"{module.id}'s {kind} in REVISIONS has people with no labels.")
    if source.link is not None and not (
        source.link.startswith("/admin/") and source.link.count("{id}") == 1
    ):
        raise ValueError(f"{module.id}'s {kind} in REVISIONS links to /admin/<its page>/{{id}}.")
    return source


def build(installed: Iterable[InstalledModule]) -> dict[str, Source]:
    """Every type whose versions are kept, and its source. ValueError, naming
    the module, for what isn't a source, a type that isn't the module's own or
    is given twice, a permission its manifest doesn't list, and a manifest and a
    `revisions.py` that disagree: a type that says it's kept with no source would
    lose what people were told is safe."""
    found: dict[str, Source] = {}
    for module in installed:
        declared = {
            str(entry.get("key"))
            for entry in module.manifest.raw.get("content_types") or []
            if entry.get("revisions") is True
        }
        given: dict[str, Source] = {}
        for each in module.revisable:
            source = _check(module, each)
            if source.type in given:
                raise ValueError(f"The type {source.type} is given twice in REVISIONS.")
            given[source.type] = source
        for kind in sorted(declared - set(given)):
            raise ValueError(
                f"{module.id}'s content_types lists {kind} with revisions, but its "
                "revisions.py's REVISIONS has no source of that type."
            )
        for kind in sorted(set(given) - declared):
            raise ValueError(
                f"{module.id}'s revisions.py keeps {kind}, but its module.json's "
                f"content_types doesn't list {kind} with revisions: true."
            )
        found.update(given)
    return found


_sources: dict[str, Source] = {}
_switches: _Switches | None = None


def install(sources: Mapping[str, Source], switches: _Switches | None) -> None:
    """Sets the sources, and the modules' switches it asks which are on:
    `assemble` calls it. Without switches, every module counts as on."""
    global _sources, _switches
    _sources = dict(sources)
    _switches = switches


def _source(kind: str) -> Source:
    found = _sources.get(kind)
    if found is None:
        raise Unknown(f"No installed module's REVISIONS gives the type {kind!r}.")
    return found


async def on(db: AsyncSession) -> dict[str, Source]:
    """The sources of the modules that are on, by type."""
    if _switches is None:
        return dict(_sources)
    modules = await _switches.on(db)
    return {kind: each for kind, each in _sources.items() if kind.partition(".")[0] in modules}


# --- reading a thing ---------------------------------------------------------------------


def _json(source: Source, name: str, given: Mapping[str, Any]) -> dict[str, Any]:
    """`given` as Postgres gives it back, so two of them compare."""
    try:
        plain: dict[str, Any] = json.loads(json.dumps(dict(given), allow_nan=False))
    except (TypeError, ValueError) as error:
        raise ValueError(
            f"{source.type}'s fields: its {name} holds more than JSON ({error})."
        ) from None
    return plain


async def _read(db: AsyncSession, source: Source, id: uuid.UUID) -> Fields | None:
    """The thing as it stands, checked: None when there's none."""
    await db.flush()
    found = await source.fields(db, id)
    if found is None:
        return None
    values = _json(source, "values", found.values)
    for key in values:
        if key not in source.labels:
            raise ValueError(
                f"{source.type}'s fields: {key!r} has no label in its source's labels."
            )
    return replace(
        found,
        title=found.title.strip()[:MAX_TITLE] or f"Untitled {source.label.lower()}",
        values=values,
        aside=_json(source, "aside", found.aside),
    )


def _fits(values: Mapping[str, Any]) -> bool:
    return len(json.dumps(values, ensure_ascii=False).encode("utf-8", "surrogatepass")) <= MAX_BYTES


def _key(type: str, id: uuid.UUID) -> str:
    return f"{type}:{id}"


async def _lock(db: AsyncSession, type: str, id: uuid.UUID) -> None:
    """One transaction at a time numbers a thing's versions. The module's own row
    is locked first, always: this only holds what has no row yet, or no more."""
    key = zlib.crc32(_key(type, id).encode()) - 2**31
    await db.execute(_LOCK, {"kind": LOCK_CLASS, "key": key})


async def _newest(db: AsyncSession, type: str, id: uuid.UUID) -> Revision | None:
    found: Revision | None = await db.scalar(
        select(Revision)
        .where(Revision.type == type, Revision.thing_id == id)
        .order_by(Revision.number.desc())
        .limit(1)
    )
    return found


# --- what a module's service calls ---------------------------------------------------------

#: Set while a version or a trashed thing is brought back, whose own version it
#: is: never the same as the save before it.
_alone: ContextVar[bool] = ContextVar("mechframe_revision_alone", default=False)


@contextmanager
def _a_version_of_its_own() -> Iterator[None]:
    token = _alone.set(True)
    try:
        yield
    finally:
        _alone.reset(token)


async def _add(
    db: AsyncSession,
    source: Source,
    id: uuid.UUID,
    now: Fields,
    *,
    number: int,
    by: uuid.UUID | None,
    at: datetime,
) -> None:
    db.add(
        Revision(
            type=source.type,
            thing_id=id,
            number=number,
            title=now.title,
            fields=dict(now.values) if _fits(now.values) else None,
            live=now.live,
            owner_id=now.owner,
            by_id=by,
            began_at=None if _alone.get() else at,
            at=at,
        )
    )
    await db.flush()
    if number > KEPT:
        await db.execute(
            delete(Revision)
            .where(
                Revision.type == source.type,
                Revision.thing_id == id,
                Revision.number <= number - KEPT,
            )
            .execution_options(synchronize_session=False)
        )


def _says(newest: Revision | None, now: Fields) -> bool:
    """Whether the newest version already holds the thing as it stands, going by
    the fields both have: a field added by an update isn't a change of anyone's.
    A version too big to keep can't be told apart, so it counts while the thing
    is still too big."""
    if newest is None:
        return False
    if newest.fields is None:
        return not _fits(now.values)
    both = newest.fields.keys() & now.values.keys()
    return all(newest.fields[key] == now.values[key] for key in both)


async def _before(db: AsyncSession, source: Source, id: uuid.UUID, now: Fields) -> None:
    newest = await _newest(db, source.type, id)
    if not _says(newest, now):
        at = now.saved_at or clock.now()
        if newest is not None:
            at = max(at, newest.at)
        number = newest.number + 1 if newest is not None else 1
        await _add(db, source, id, now, number=number, by=None, at=at)


async def before(db: AsyncSession, type: str, id: uuid.UUID) -> None:
    """Keeps the thing as it stands if no version says so yet: a save calls it
    once it holds the thing's row and before it changes anything. It costs a read
    when there's nothing to keep. In the caller's transaction."""
    source = _source(type)
    now = await _read(db, source, id)
    if now is not None:
        await _lock(db, type, id)
        await _before(db, source, id, now)


async def keep(db: AsyncSession, type: str, id: uuid.UUID, *, by: uuid.UUID | None) -> None:
    """Keeps the thing as this save, `by`'s, left it. Nothing when it changed
    nothing; the same version again for one person's saves within 10 minutes, but
    never one that was brought back, or that the site has shown or stopped showing
    since. In the caller's transaction, which its rollback takes with it."""
    source = _source(type)
    now = await _read(db, source, id)
    if now is None:
        return
    await _lock(db, type, id)
    newest = await _newest(db, type, id)
    if newest is not None and newest.fields is not None and newest.fields == now.values:
        if _alone.get() or newest.live != now.live:
            newest.began_at = None
            await db.flush()
        return
    at = clock.now()
    if (
        newest is not None
        and by is not None
        and newest.by_id == by
        and newest.live == now.live
        and newest.began_at is not None
        and at - newest.began_at <= TOGETHER
        and not _alone.get()
    ):
        newest.title = now.title
        newest.fields = dict(now.values) if _fits(now.values) else None
        newest.owner_id = now.owner
        newest.at = at
        await db.flush()
        return
    number = newest.number + 1 if newest is not None else 1
    await _add(db, source, id, now, number=number, by=by, at=at)


async def went_live(db: AsyncSession, type: str, id: uuid.UUID) -> None:
    """The thing is on the site from now: `kernel.lifecycle` says so as it
    publishes one, so no module has to. The version it reads as takes no later
    save, so what visitors saw is still there once somebody takes it down and
    writes over it. In the caller's transaction."""
    if type not in _sources:
        return
    newest = await _newest(db, type, id)
    if newest is not None:
        newest.began_at = None
        await db.flush()


async def trash(db: AsyncSession, type: str, id: uuid.UUID, *, by: uuid.UUID | None) -> None:
    """Holds the thing for 30 days: a delete calls it once it holds the thing's
    row and has checked the delete may happen, and before it takes any of its
    rows away. In the caller's transaction."""
    source = _source(type)
    now = await _read(db, source, id)
    if now is None:
        return
    await _lock(db, type, id)
    await _before(db, source, id, now)
    at = clock.now()
    db.add(
        Trash(
            type=type,
            thing_id=id,
            title=now.title,
            fields=dict(now.values),
            aside=dict(now.aside),
            holds=[_key(type, id), *(_key(*each) for each in now.holds)],
            live=now.live,
            owner_id=now.owner,
            by_id=by,
            at=at,
            until=at + HELD,
        )
    )
    audit.record(db, "kernel.trash.added", actor=by, target=(type, id))
    await db.flush()


async def forget(db: AsyncSession, type: str, id: uuid.UUID) -> None:
    """Every version of the thing, and the thing itself if it's in the trash,
    gone for good: for `delete_user_data`, where a thing is the erased person's.
    In the caller's transaction."""
    row = await db.scalar(
        select(Trash).where(Trash.type == type, Trash.thing_id == id).with_for_update()
    )
    if row is not None:
        await _let_go(db, row, by=None)
    await _drop_versions(db, type, id)


async def trashed(db: AsyncSession, type: str, ids: Iterable[uuid.UUID]) -> set[uuid.UUID]:
    """Those of `ids` that are in the trash, or inside something that is: they
    aren't gone, so what's kept about them stays (`reactions`' weekly sweep)."""
    wanted = {_key(type, each): each for each in ids}
    if not wanted:
        return set()
    held = await db.scalars(
        select(func.unnest(Trash.holds)).where(Trash.holds.overlap(list(wanted))).distinct()
    )
    return {wanted[each] for each in held if each in wanted}


# --- who may -----------------------------------------------------------------------------


def _forbidden() -> Problem:
    return Problem("kernel.forbidden", 403, "You don't have permission to do that.")


def _no_revision() -> Problem:
    return Problem("kernel.revision_not_found", 404, "There's no such version.")


def _not_in_trash() -> Problem:
    return Problem(
        "kernel.trash_not_found",
        404,
        "It isn't in the trash any more. Somebody restored it, or it's gone for good.",
    )


async def _may(
    db: AsyncSession, person: uuid.UUID, all_of_them: str, own: str | None, owner: uuid.UUID | None
) -> bool:
    if await can(db, person, all_of_them):
        return True
    return own is not None and owner == person and await can(db, person, own)


async def kinds(db: AsyncSession, person: uuid.UUID) -> dict[str, bool]:
    """The types `person` sees in the trash: True for every one of them, False
    for their own alone."""
    found: dict[str, bool] = {}
    for kind, source in sorted((await on(db)).items()):
        if await can(db, person, source.delete):
            found[kind] = True
        elif source.delete_own is not None and await can(db, person, source.delete_own):
            found[kind] = False
    return found


# --- the versions --------------------------------------------------------------------------


async def _open(
    db: AsyncSession, person: uuid.UUID, type: str, id: uuid.UUID
) -> tuple[Source, Fields]:
    """The thing whose versions are asked for, as it stands, for someone who may
    edit it: 404 for one that isn't there or whose module is off, else 403."""
    source = (await on(db)).get(type)
    if source is None:
        raise _no_revision()
    now = await _read(db, source, id)
    if not await _may(db, person, source.edit, source.edit_own, now.owner if now else None):
        raise _forbidden()
    if now is None:
        raise _no_revision()
    return source, now


@dataclass(frozen=True)
class Page:
    """A page of a thing's versions, newest first."""

    rows: Sequence[Revision]
    #: The number of the version the thing reads as now, if one does.
    now: int | None
    #: Whether the site shows the thing.
    live: bool
    next_cursor: str | None


async def listed(
    db: AsyncSession, person: uuid.UUID, type: str, id: uuid.UUID, *, cursor: str | None, limit: int
) -> Page:
    """A page of the thing's versions, for someone who may edit it."""
    _, now = await _open(db, person, type, id)
    statement = select(Revision).where(Revision.type == type, Revision.thing_id == id)
    if cursor is not None:
        if not (cursor.isascii() and cursor.isdecimal() and len(cursor) <= 9):
            raise _bad_cursor()
        statement = statement.where(Revision.number < int(cursor))
    rows = list(await db.scalars(statement.order_by(Revision.number.desc()).limit(limit + 1)))
    newest = rows[0] if cursor is None and rows else await _newest(db, type, id)
    shown = rows[:limit]
    return Page(
        rows=shown,
        now=newest.number if newest is not None and _says(newest, now) else None,
        live=now.live,
        next_cursor=str(shown[-1].number) if len(rows) > limit else None,
    )


def _bad_cursor() -> Problem:
    message = "Not a page of this list."
    return Problem(
        "kernel.invalid_request",
        422,
        "Some of what was sent isn't valid.",
        errors={"cursor": [message]},
    )


@dataclass(frozen=True)
class Change:
    """A field that reads differently now: as the version has it, and as the
    thing does."""

    key: str
    label: str
    then: str
    now: str


def plain(value: Any) -> str:
    """A value in words, where its source gives none."""
    match value:
        case None:
            return ""
        case bool():
            return "On" if value else "Off"
        case str():
            return value
        case int() | float():
            return str(value)
        case list() if all(isinstance(each, str | int | float) for each in value):
            return "\n".join(plain(each) for each in value)
        case _:
            return json.dumps(value, ensure_ascii=False) if value else ""


async def _version(
    db: AsyncSession, person: uuid.UUID, revision_id: uuid.UUID
) -> tuple[Revision, Source, Fields]:
    row = await db.get(Revision, revision_id)
    if row is None:
        raise _no_revision()
    source, now = await _open(db, person, row.type, row.thing_id)
    return row, source, now


async def _words(db: AsyncSession, source: Source, values: Mapping[str, Any]) -> Mapping[str, str]:
    """The source's words for its values, and the names of the people in them as
    staff know them. An account that's gone has none left to show."""
    ids = {key: uuid.UUID(values[key]) for key in source.people if values.get(key)}
    known = await people.by_ids(db, ids.values()) if ids else {}
    named = {
        key: (known[each].display_name or known[each].email) if each in known else ""
        for key, each in ids.items()
    }
    return {**named, **await source.words(db, values)}


async def shown(
    db: AsyncSession, person: uuid.UUID, revision_id: uuid.UUID
) -> tuple[Revision, list[Change], bool]:
    """A version, what's different now, field by field in the editor's order, and
    whether the site shows the thing. No changes for one too big to keep."""
    row, source, now = await _version(db, person, revision_id)
    if row.fields is None:
        return row, [], now.live
    different = [
        key
        for key in source.labels
        if key in row.fields and key in now.values and row.fields[key] != now.values[key]
    ]
    if not different:
        return row, [], now.live
    old_words = await _words(
        db, source, {k: v for k, v in row.fields.items() if k in source.labels}
    )
    new_words = await _words(db, source, now.values)
    changes = [
        Change(
            key,
            source.labels[key],
            old_words.get(key, plain(row.fields[key])),
            new_words.get(key, plain(now.values[key])),
        )
        for key in different
    ]
    return row, changes, now.live


async def bring_back(
    db: AsyncSession, person: uuid.UUID, revision_id: uuid.UUID, *, version: int
) -> Restored:
    """Saves a version over the thing as it stands, as a version of its own, so
    it can itself be undone. 409 as the module's own save says it when `version`
    isn't the thing's any more. In the caller's transaction."""
    row, source, now = await _version(db, person, revision_id)
    if row.fields is None:
        raise Problem(
            "kernel.revision_too_big",
            409,
            "That version was too big to keep, so it can't come back.",
        )
    # A field the version didn't have yet is as the thing has it now, and one the
    # type no longer has is dropped.
    values = {**now.values, **{k: v for k, v in row.fields.items() if k in source.labels}}
    with _a_version_of_its_own():
        restored = await source.put_back(db, row.thing_id, values, version=version, by=person)
        await keep(db, row.type, row.thing_id, by=person)
    audit.record(
        db,
        "kernel.revision.restored",
        actor=person,
        target=(row.type, row.thing_id),
        details={"number": row.number},
    )
    return restored


# --- the trash -----------------------------------------------------------------------------


def _cursor_of(row: Trash) -> str:
    return f"{row.at.isoformat()}~{row.id.hex}"


def _after(cursor: str) -> tuple[datetime, uuid.UUID]:
    at, tilde, ident = cursor.partition("~")
    try:
        moment = datetime.fromisoformat(at)
        if not tilde or moment.utcoffset() is None:
            raise ValueError(cursor)
        return moment, uuid.UUID(hex=ident)
    except (ValueError, OverflowError):
        raise _bad_cursor() from None


async def in_trash(
    db: AsyncSession,
    person: uuid.UUID,
    *,
    cursor: str | None = None,
    limit: int,
    type: str | None = None,
    thing: uuid.UUID | None = None,
) -> tuple[list[Trash], str | None]:
    """A page of what's in the trash that `person` may delete, newest first: of
    `type`, and the one `thing`, when they're named. 403 for someone who may
    delete nothing the trash holds."""
    mine = await kinds(db, person)
    if not mine:
        raise _forbidden()
    every = [kind for kind, all_of_them in mine.items() if all_of_them]
    own = [kind for kind, all_of_them in mine.items() if not all_of_them]
    statement = select(Trash).where(
        or_(Trash.type.in_(every), and_(Trash.type.in_(own), Trash.owner_id == person))
    )
    if type is not None:
        statement = statement.where(Trash.type == type)
    if thing is not None:
        statement = statement.where(Trash.thing_id == thing)
    if cursor is not None:
        statement = statement.where(tuple_(Trash.at, Trash.id) < _after(cursor))
    rows = list(
        await db.scalars(statement.order_by(Trash.at.desc(), Trash.id.desc()).limit(limit + 1))
    )
    page = rows[:limit]
    return page, _cursor_of(page[-1]) if len(rows) > limit else None


async def _held(db: AsyncSession, person: uuid.UUID, trash_id: uuid.UUID) -> tuple[Trash, Source]:
    """What's in the trash, its row locked, for someone who may delete it: the
    second of two people finds it gone."""
    row = await db.scalar(select(Trash).where(Trash.id == trash_id).with_for_update())
    source = (await on(db)).get(row.type) if row is not None else None
    if row is None or source is None:
        raise _not_in_trash()
    if not await _may(db, person, source.delete, source.delete_own, row.owner_id):
        raise _forbidden()
    return row, source


def _fields_of(row: Trash, source: Source) -> Fields:
    """What's in the trash as its source kept it, without the fields the type
    has lost since."""
    return Fields(
        title=row.title,
        live=row.live,
        values={key: value for key, value in row.fields.items() if key in source.labels},
        aside=dict(row.aside),
        owner=row.owner_id,
        holds=tuple(
            (kind, uuid.UUID(ident))
            for kind, _, ident in (each.partition(":") for each in row.holds)
            if (kind, ident) != (row.type, str(row.thing_id))
        ),
    )


async def restore(
    db: AsyncSession, person: uuid.UUID, trash_id: uuid.UUID
) -> tuple[Trash, Source, Restored]:
    """The thing back as a draft, under its own id. In the caller's transaction."""
    row, source = await _held(db, person, trash_id)
    with _a_version_of_its_own():
        restored = await source.make_again(db, row.thing_id, _fields_of(row, source), by=person)
        await db.delete(row)
        await keep(db, row.type, row.thing_id, by=person)
    now = await _read(db, source, row.thing_id)
    audit.record(db, "kernel.trash.restored", actor=person, target=(row.type, row.thing_id))
    return row, source, replace(restored, live=now is not None and now.live)


async def _drop_versions(db: AsyncSession, type: str, id: uuid.UUID) -> None:
    await db.execute(
        delete(Revision)
        .where(Revision.type == type, Revision.thing_id == id)
        .execution_options(synchronize_session=False)
    )


async def _let_go(db: AsyncSession, row: Trash, *, by: uuid.UUID | None) -> None:
    """The trashed thing whose row the caller holds, gone for good. One whose
    module the site no longer has only loses what's kept here."""
    source = _sources.get(row.type)
    if source is not None:
        await source.let_go(db, row.thing_id, _fields_of(row, source))
    await _drop_versions(db, row.type, row.thing_id)
    await db.delete(row)
    if source is not None:
        audit.record(db, "kernel.trash.let_go", actor=by, target=(row.type, row.thing_id))
    await db.flush()


async def delete_forever(db: AsyncSession, person: uuid.UUID, trash_id: uuid.UUID) -> None:
    """The thing gone for good now, and every version of it. In the caller's
    transaction."""
    row, _ = await _held(db, person, trash_id)
    await _let_go(db, row, by=person)


# --- the kernel's own ------------------------------------------------------------------------


async def forget_person(db: AsyncSession, user_id: uuid.UUID) -> None:
    """Everything kept about the things that are this account's, and what it had
    in the trash, gone, and its id out of the fields of everyone else's. Of a
    thing that's someone else's by now, only the versions from when it was this
    account's go. `erase_account` calls it before the account goes."""
    newer = aliased(Revision)
    theirs = await db.execute(
        select(Revision.type, Revision.thing_id)
        .where(
            Revision.owner_id == user_id,
            ~exists().where(
                newer.type == Revision.type,
                newer.thing_id == Revision.thing_id,
                newer.number > Revision.number,
            ),
            ~exists().where(Trash.type == Revision.type, Trash.thing_id == Revision.thing_id),
        )
        .union(select(Trash.type, Trash.thing_id).where(Trash.owner_id == user_id))
    )
    for kind, thing in sorted((row.type, row.thing_id) for row in theirs):
        await forget(db, kind, thing)
    await db.execute(
        delete(Revision)
        .where(Revision.owner_id == user_id)
        .execution_options(synchronize_session=False)
    )
    for source in _sources.values():
        for key in source.people:
            for model in (Revision, Trash):
                await db.execute(
                    update(model)
                    .where(model.type == source.type, model.fields[key].astext == str(user_id))
                    .values(fields=model.fields.concat({key: None}))
                    .execution_options(synchronize_session=False)
                )


async def hold_again(db: AsyncSession) -> int:
    """30 days again for everything in the trash of a database put back from a
    copy, whose days ran out while it was only a copy; how many there are."""
    held = await db.execute(
        update(Trash)
        .values(until=clock.now() + HELD)
        .execution_options(synchronize_session=False)
        .returning(Trash.id)
    )
    return len(held.all())


async def _empty(ctx: jobs.Context) -> None:
    """Lets go of each thing whose 30 days are up, in a transaction of its own:
    one whose module raises stays, and is tried the next day. A module switched
    off keeps its own, since nobody can restore them meanwhile."""
    async with ctx.sessions() as db:
        are_on = await on(db)
        due = (
            await db.execute(
                select(Trash.id, Trash.type)
                .where(Trash.until <= clock.now())
                .order_by(Trash.until, Trash.id)
            )
        ).all()
    for trash_id, kind in due:
        if kind in _sources and kind not in are_on:
            continue
        async with ctx.sessions() as db:
            row = await db.scalar(
                select(Trash)
                .where(Trash.id == trash_id, Trash.until <= clock.now())
                .with_for_update(skip_locked=True)
            )
            if row is None:
                continue
            thing = row.thing_id
            try:
                await _let_go(db, row, by=None)
                await db.commit()
            except Exception as error:  # the module's part: never its words, which may be private
                await db.rollback()
                log.error(
                    "%s %s stays in the trash until tomorrow: letting go of it raised %s.",
                    kind,
                    thing,
                    type(error).__name__,
                )


EMPTY = jobs.scheduled("23 4 * * *", "kernel.empty_trash", timeout=900)(_empty)

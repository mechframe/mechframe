"""Entitlements: one lock a module puts on a thing, opened by whichever module
sold or granted the way in (decision 0052, hook 9; contract
`dev plans/contracts/entitlements.md`; SPEC.md sections 5, 6, 7 and 8).

A module that can open a kind of thing (`downloads` its paid files,
`memberships` a member-only video) gives a source for each kind in its
`entitlements.py` and lists the kinds in `module.json`'s `grants`:

    class PaidFiles(entitlements.Source):
        kind = "downloads.file"

        async def grant(self, db, subject, resource_id):
            return entitlements.Grant("purchase") if await bought(db, subject, resource_id) else None

        async def offers(self, db, resource_id):  # optional: how to get in
            return [entitlements.Offer("Buy the file", f"/shop/files/{resource_id}")]

    GRANTS = (PaidFiles(),)

A kind is `<module id>.<name>` of the thing locked, and may be another
module's. A module that locks a thing asks `kernel.require_access(kind)` on
its route, or `entitlements.check` and `granted` in code, and never imports
the module that opens it; so a site holds any mix of them. A module that
neither locks nor opens anything gives no `entitlements.py` and loses nothing.

- **Deny by default.** A kind no module that's on opens is denied. The modules
  that are on are asked in id order, and the first grant wins.
- **Owners pass** every lock (reason `owner`), and so does anyone holding the
  `permission` a lock names (reason `permission`), so an editor may preview
  what they manage. The sources aren't asked for them.
- **A person is a `Subject`.** The account's id and its address only once the
  address is confirmed, so a guest's purchase kept by address can't open for
  whoever registers that address first. A module holding an address it has
  proved another way may ask with `Subject(None, address)`: it vouches for it.
- **A source's failure is no grant.** One that raises, or answers anything but
  a `Grant` or None, is logged by its module and its error's type, never its
  message, and the next source still answers. Each is asked in a savepoint, so
  a database error of its own leaves the request's transaction readable.
- **A grant is a check, never a spend.** A module that counts uses (a
  download's "3 left") spends in its own transaction and checks there again.
- **No table, no migration, no permission.** A grant lives in the granting
  module's own tables. These aren't 14.8's permissions: no role or override.
"""

from __future__ import annotations

import logging
import re
import uuid
from abc import ABC, abstractmethod
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
from typing import TYPE_CHECKING, Protocol

from sqlalchemy.ext.asyncio import AsyncSession

if TYPE_CHECKING:
    from kernel.auth.models import User
    from kernel.modules import InstalledModule

log = logging.getLogger(__name__)

#: A kind, `<module id>.<name>` of the thing locked, as `downloads.file`, and its longest.
KIND = re.compile(r"[a-z][a-z0-9-]*\.[a-z][a-z0-9_]*")
MAX_KIND = 80
#: The characters of a thing's id, and the most one `granted` is asked about.
MAX_ID = 200
MAX_IDS = 200
#: The most offers one thing shows, and the longest label and link.
MAX_OFFERS = 20
MAX_LABEL = 120
MAX_LINK = 500
#: What `GET /api/kernel/access` allows from one address.
PER_MINUTE = "60/1m"
#: A link on the site: a path from its root, with no second slash (a link to another host),
#: backslash (a browser reads it as a slash), whitespace or control character.
_PATH = re.compile(r"/(?!/)[^\s\\\x00-\x1f\x7f]*")


@dataclass(frozen=True)
class Subject:
    """Who asks: the account's id, and its address only once confirmed. A
    visitor is `Subject(None, None)`."""

    user_id: uuid.UUID | None
    email: str | None


@dataclass(frozen=True)
class Grant:
    """A way in. `reason` is for logs and for the module that locked the thing
    (`owner`, `permission`, or a source's own word); `until` is for a module
    that wants to say when it ends: the kernel doesn't judge it."""

    reason: str
    until: datetime | None = None


@dataclass(frozen=True)
class Offer:
    """How to get in, shown to someone without a grant: "Join Gold", and a
    path on the site."""

    label: str
    link: str


@dataclass(frozen=True)
class Offered:
    """An `Offer` with the module that made it, as the site shows it."""

    module: str
    label: str
    link: str


class Source(ABC):
    """A module's way in to the things of one kind, `kind`."""

    kind: str

    @abstractmethod
    async def grant(self, db: AsyncSession, subject: Subject, resource_id: str) -> Grant | None:
        """The way in this module gives `subject` to the thing `resource_id`,
        or None. A check only: it spends nothing."""

    async def offers(self, db: AsyncSession, resource_id: str) -> list[Offer]:
        """How to get in to the thing `resource_id`, shown to anyone without a
        grant. None by default."""
        return []


class _Switches(Protocol):
    async def on(self, db: AsyncSession, *, fresh: bool = False) -> frozenset[str]: ...


# --- the start's checks ------------------------------------------------------------------


def is_kind(kind: str) -> bool:
    """Whether `kind` is `<module id>.<name>`, at most MAX_KIND characters."""
    return len(kind) <= MAX_KIND and KIND.fullmatch(kind) is not None


def is_id(resource_id: str) -> bool:
    """Whether `resource_id` is 1 to MAX_ID characters."""
    return 1 <= len(resource_id) <= MAX_ID


def build(installed: Iterable[InstalledModule]) -> tuple[tuple[str, Source], ...]:
    """Every module's sources as (module id, source), by module id. ValueError,
    naming the module, for what isn't a source, a kind that isn't
    `<module id>.<name>`, a kind given twice, a source whose kind the
    manifest's `grants` doesn't list, a kind it lists that no source gives, and
    `grants` that isn't a list of kinds."""
    found: list[tuple[str, Source]] = []
    for module in sorted(installed, key=lambda each: each.id):
        listed = module.manifest.raw.get("grants")
        if listed is None:
            listed = []
        if not isinstance(listed, list) or not all(isinstance(kind, str) for kind in listed):
            raise ValueError(f"{module.id}'s grants in module.json isn't a list of kinds.")
        given: set[str] = set()
        for source in module.entitlements:
            if not isinstance(source, Source):
                raise ValueError(
                    f"{module.id}'s {source!r} in GRANTS isn't an entitlements.Source."
                )
            kind = getattr(source, "kind", None)
            if not isinstance(kind, str) or not is_kind(kind):
                raise ValueError(
                    f"{module.id} may only give <module id>.<name> kinds in GRANTS, "
                    f"{MAX_KIND} characters at most, not {kind!r}."
                )
            if kind in given:
                raise ValueError(f"The kind {kind} is given twice in {module.id}'s GRANTS.")
            given.add(kind)
            found.append((module.id, source))
        unlisted = sorted(given - set(listed))
        if unlisted:
            raise ValueError(
                f"{module.id}'s GRANTS gives {', '.join(unlisted)}, which its module.json's "
                "grants doesn't list."
            )
        missing = sorted(set(listed) - given)
        if missing:
            raise ValueError(
                f"{module.id}'s module.json lists {', '.join(missing)} in grants, but its "
                "entitlements.py's GRANTS gives no source for it."
            )
    return tuple(found)


_sources: tuple[tuple[str, Source], ...] = ()
_switches: _Switches | None = None


def install(sources: Iterable[tuple[str, Source]], switches: _Switches | None) -> None:
    """Sets the sources (asked in module id order) and the modules' switches
    it asks which are on: `assemble` calls it. Without switches, every module
    counts as on."""
    global _sources, _switches
    _sources = tuple(sorted(sources, key=lambda each: each[0]))
    _switches = switches


async def _asked(db: AsyncSession, kind: str) -> list[tuple[str, Source]]:
    """The sources of `kind` of the modules that are on, in module id order."""
    on = None if _switches is None else await _switches.on(db)
    return [
        (module, source)
        for module, source in _sources
        if source.kind == kind and (on is None or module in on)
    ]


def _checked(kind: str, resource_id: str | None = None) -> None:
    if not is_kind(kind):
        raise ValueError(f"{kind!r} isn't a kind: <module id>.<name>.")
    if resource_id is not None and not is_id(resource_id):
        raise ValueError(f"An id is 1 to {MAX_ID} characters.")


# --- the questions -----------------------------------------------------------------------


def subject_of(user: User | None) -> Subject:
    """The account as a source is asked about it: its address only once
    confirmed. A visitor (None) is no one."""
    if user is None:
        return Subject(None, None)
    return Subject(user.id, user.email if user.email_verified_at is not None else None)


async def _passes(db: AsyncSession, subject: Subject, permission: str | None) -> Grant | None:
    """The owner's pass and the named permission's, which no source is asked for."""
    if subject.user_id is None:
        return None
    from kernel.auth.permissions import OWNER, can, roles_of  # permissions read the user table

    if OWNER in await roles_of(db, subject.user_id):
        return Grant("owner")
    if permission is not None and await can(db, subject.user_id, permission):
        return Grant("permission")
    return None


async def _ask(
    db: AsyncSession, module: str, source: Source, subject: Subject, resource_id: str
) -> Grant | None:
    try:
        # A savepoint of its own: a database error rolls back only this source's
        # reads, and the next module's still run (as hook 8's, Codex on #110).
        async with db.begin_nested():
            answered = await source.grant(db, subject, resource_id)
    except Exception as error:  # a source's failure is no grant, never a 500
        log.warning(
            "%s's %s grant failed (%s): no grant.", module, source.kind, type(error).__name__
        )
        return None
    if answered is None or isinstance(answered, Grant):
        return answered
    log.warning(
        "%s's %s grant answered something that isn't an entitlements.Grant: no grant.",
        module,
        source.kind,
    )
    return None


async def check(
    db: AsyncSession,
    kind: str,
    resource_id: str,
    subject: Subject,
    *,
    permission: str | None = None,
) -> Grant | None:
    """The way in `subject` has to the thing `resource_id` of `kind`, or None
    (deny by default). An owner passes, and so does an account holding
    `permission` when it's given; otherwise the modules that are on are asked
    in id order and the first grant wins. A visitor has none. ValueError for a
    kind that isn't `<module id>.<name>` or an id outside 1 to MAX_ID characters."""
    _checked(kind, resource_id)
    if subject.user_id is None and subject.email is None:
        return None
    passed = await _passes(db, subject, permission)
    if passed is not None:
        return passed
    for module, source in await _asked(db, kind):
        granted_by = await _ask(db, module, source, subject, resource_id)
        if granted_by is not None:
            return granted_by
    return None


async def granted(
    db: AsyncSession,
    user: User | None,
    kind: str,
    resource_ids: Iterable[str],
    *,
    permission: str | None = None,
) -> set[str]:
    """Which of `resource_ids` the account may open, for a list: the same
    question as `check` for each id, asked once each. A visitor opens none.
    ValueError for a kind that isn't `<module id>.<name>`, an id outside 1 to
    MAX_ID characters, and past MAX_IDS ids."""
    _checked(kind)
    wanted = list(dict.fromkeys(resource_ids))
    for each in wanted:
        _checked(kind, each)
    if len(wanted) > MAX_IDS:
        raise ValueError(f"At most {MAX_IDS} ids are checked at once.")
    subject = subject_of(user)
    if not wanted or (subject.user_id is None and subject.email is None):
        return set()
    if await _passes(db, subject, permission) is not None:
        return set(wanted)
    sources = await _asked(db, kind)
    found: set[str] = set()
    for each in wanted:
        for module, source in sources:
            if await _ask(db, module, source, subject, each) is not None:
                found.add(each)
                break
    return found


def _fits(offer: object) -> bool:
    """Whether this is an `Offer` with words to show and a path on the site."""
    if not isinstance(offer, Offer):
        return False
    label, link = offer.label, offer.link
    return (
        isinstance(label, str)
        and bool(label.strip())
        and label.isprintable()
        and len(label) <= MAX_LABEL
        and isinstance(link, str)
        and len(link) <= MAX_LINK
        and _PATH.fullmatch(link) is not None
    )


async def offers(db: AsyncSession, kind: str, resource_id: str) -> list[Offered]:
    """How to get in to the thing `resource_id` of `kind`: the offers of the
    modules that are on, in id order, at most MAX_OFFERS. An offer that isn't
    words and a path on the site is dropped, and a source that raises or
    answers anything but a list is skipped, each logged by its module without
    the offer's words. ValueError as for `check`."""
    _checked(kind, resource_id)
    found: list[Offered] = []
    for module, source in await _asked(db, kind):
        try:
            async with db.begin_nested():
                made = await source.offers(db, resource_id)
        except Exception as error:  # one module's failure never hides another's offers
            log.warning("%s's %s offers failed (%s): skipped.", module, kind, type(error).__name__)
            continue
        if not isinstance(made, list):
            log.warning("%s's %s offers weren't a list: skipped.", module, kind)
            continue
        for offer in made:
            if not _fits(offer):
                log.warning(
                    "%s gave a %s offer that isn't words and a path on the site: dropped.",
                    module,
                    kind,
                )
                continue
            found.append(Offered(module, offer.label, offer.link))
            if len(found) == MAX_OFFERS:
                return found
    return found

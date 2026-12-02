"""Entitlements (decision 0052, hook 9; `dev plans/contracts/entitlements.md`):
a module's `entitlements.py`'s `GRANTS`, found by `load_module`, checked
against its manifest's `grants` at the start, and asked through
`kernel.entitlements` for the modules that are on, in id order.

Written before the code, seen failing. The sources here are fakes that record
what they were asked; the database is the run's, for the owner and permission
passes and for the savepoint a source's own database error rolls back to.
"""

from __future__ import annotations

import logging
import sys
import textwrap
import uuid
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

import kernel
from kernel import entitlements
from kernel.access import access_of
from kernel.auth.models import User, UserRole
from kernel.modules import InstalledModule, Manifest, load_module

PERSON = uuid.UUID("11111111-1111-4111-8111-111111111111")
KIND = "shop.file"
#: A manifest without `grants` at all, as every module before hook 9 has it.
ABSENT = object()


class Opens(entitlements.Source):
    """A module's way in to `kind`: it opens for the `users` and `emails` it
    holds (a resource among `only`, when that's given) and offers `offered`."""

    def __init__(
        self,
        reason: str,
        *,
        kind: str = KIND,
        users: tuple[uuid.UUID, ...] = (),
        emails: tuple[str, ...] = (),
        only: set[str] | None = None,
        offered: list[Any] | Any = (),
    ) -> None:
        self.kind = kind
        self.reason = reason
        self.users = set(users)
        self.emails = {each.casefold() for each in emails}
        self.only = only
        self.offered = offered
        self.error: Exception | None = None
        self.answer: Any = None
        self.asked: list[tuple[entitlements.Subject, str]] = []
        self.asked_offers: list[str] = []

    async def grant(
        self, db: AsyncSession, subject: entitlements.Subject, resource_id: str
    ) -> entitlements.Grant | None:
        self.asked.append((subject, resource_id))
        if self.error is not None:
            raise self.error
        if self.answer is not None:
            return self.answer  # type: ignore[no-any-return]
        if self.only is not None and resource_id not in self.only:
            return None
        known = subject.user_id in self.users or (
            subject.email is not None and subject.email.casefold() in self.emails
        )
        return entitlements.Grant(self.reason) if known else None

    async def offers(self, db: AsyncSession, resource_id: str) -> list[entitlements.Offer]:
        self.asked_offers.append(resource_id)
        if isinstance(self.offered, Exception):
            raise self.offered
        return self.offered  # type: ignore[no-any-return]


class Divides(entitlements.Source):
    """A source whose own query fails in the database, as a bad migration would."""

    kind = KIND

    async def grant(
        self, db: AsyncSession, subject: entitlements.Subject, resource_id: str
    ) -> entitlements.Grant | None:
        await db.execute(text("SELECT 1 / 0"))
        return entitlements.Grant("never")


def _module(module_id: str, *sources: Any, grants: Any = None) -> InstalledModule:
    raw: dict[str, Any] = {
        "id": module_id,
        "name": module_id.title(),
        "version": "0.1.0",
        "requires": {"modules": {}},
    }
    if grants is None and sources:
        raw["grants"] = sorted({getattr(each, "kind", "x.y") for each in sources})
    elif grants is not ABSENT and grants is not None:
        raw["grants"] = grants
    return InstalledModule(Manifest.from_dict(raw), entitlements=tuple(sources))


class Switches:
    """The modules on, as the registry answers."""

    def __init__(self, *on: str) -> None:
        self.on_now = frozenset(on)

    async def on(self, db: Any, *, fresh: bool = False) -> frozenset[str]:
        return self.on_now


@contextmanager
def _registered(
    sources: Iterable[tuple[str, entitlements.Source]], switches: Switches
) -> Iterator[None]:
    """`sources` installed for a block, and the registration that stood before put back
    after: an app built earlier in the session (the probe's, in the contract suite's) keeps
    its own, whichever tests ran in between (CodeRabbit on #200)."""
    before = (entitlements._sources, entitlements._switches)
    entitlements.install(sources, switches)
    try:
        yield
    finally:
        entitlements.install(*before)


@pytest.fixture
def pair() -> Iterator[tuple[Opens, Opens]]:
    """`aa`'s source and `bb`'s, both on, given in the other order: they're asked `aa` first."""
    first, second = Opens("first"), Opens("second")
    built = entitlements.build([_module("bb", second), _module("aa", first), _module("blog")])
    with _registered(built, Switches("aa", "bb", "blog")):
        yield first, second


async def _person(db: AsyncSession, *roles: str) -> User:
    user_id = uuid.uuid4()
    email = f"{user_id.hex[:12]}@site.test"
    user = User(id=user_id, email=email, email_normal=email, session_epoch=0, role_version=0)
    db.add(user)
    await db.flush()
    for role in roles or ("member",):
        db.add(UserRole(user_id=user_id, role_id=role))
    await db.commit()
    return user


# --- the start's checks ------------------------------------------------------------------


def test_only_the_module_that_takes_part_shows() -> None:
    found = entitlements.build([_module("shop", Opens("s")), _module("blog")])
    assert [(module, source.kind) for module, source in found] == [("shop", KIND)]


def test_a_module_may_open_another_modules_kind() -> None:
    found = entitlements.build([_module("memberships", Opens("m", kind="media.video"))])
    assert [(module, source.kind) for module, source in found] == [("memberships", "media.video")]


def test_the_sources_come_in_module_id_order() -> None:
    sources = [_module(each, Opens(each)) for each in ("cc", "aa", "bb")]
    assert [module for module, _ in entitlements.build(sources)] == ["aa", "bb", "cc"]


@pytest.mark.parametrize(
    "kind",
    ["file", "shop", "shop.File", "Shop.file", "shop.", ".file", "shop.file.x", "shop." + "f" * 80],
)
def test_a_kind_that_isnt_module_dot_name_is_refused(kind: str) -> None:
    with pytest.raises(ValueError, match="shop"):
        entitlements.build([_module("shop", Opens("s", kind=kind), grants=[kind])])


def test_a_source_the_manifest_doesnt_list_is_refused() -> None:
    with pytest.raises(ValueError, match=r"shop.*shop\.file.*grants"):
        entitlements.build([_module("shop", Opens("s"), grants=[])])
    with pytest.raises(ValueError, match=r"shop.*shop\.file.*grants"):
        entitlements.build([_module("shop", Opens("s"), grants=ABSENT)])


def test_a_kind_listed_with_no_source_is_refused() -> None:
    with pytest.raises(ValueError, match=r"shop.*shop\.file"):
        entitlements.build([_module("shop", grants=[KIND])])


def test_what_isnt_a_source_and_a_kind_given_twice_are_refused() -> None:
    with pytest.raises(ValueError, match=r"isn't an entitlements\.Source"):
        entitlements.build([_module("shop", object(), grants=[KIND])])
    with pytest.raises(ValueError, match="twice"):
        entitlements.build([_module("shop", Opens("a"), Opens("b"))])


def test_grants_that_arent_a_list_of_kinds_are_refused() -> None:
    with pytest.raises(ValueError, match=r"shop.*grants"):
        entitlements.build([_module("shop", Opens("a"), grants=KIND)])


def test_two_modules_may_open_the_same_kind() -> None:
    found = entitlements.build([_module("aa", Opens("a")), _module("bb", Opens("b"))])
    assert [module for module, _ in found] == ["aa", "bb"]


def test_load_module_finds_entitlements_py(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # Discovery itself: a test that builds InstalledModule by hand passes without it.
    package = tmp_path / "entitled"
    package.mkdir()
    (package / "__init__.py").write_text("")
    (package / "entitlements.py").write_text(textwrap.dedent("""
            from kernel import entitlements

            class Files(entitlements.Source):
                kind = "entitled.file"

                async def grant(self, db, subject, resource_id):
                    return None

            GRANTS = (Files(),)
            """))
    manifest = tmp_path / "module.json"
    manifest.write_text(
        '{"id": "entitled", "name": "Entitled", "version": "0.1.0", "grants": ["entitled.file"]}'
    )
    monkeypatch.syspath_prepend(str(tmp_path))
    try:
        found = load_module(manifest)
        assert [source.kind for source in found.entitlements] == ["entitled.file"]
        assert [source.kind for _, source in entitlements.build([found])] == ["entitled.file"]
    finally:
        for name in [each for each in sys.modules if each.startswith("entitled")]:
            del sys.modules[name]


def test_the_public_names_are_the_kernels() -> None:
    assert kernel.entitlements is entitlements
    assert callable(kernel.require_access)


# --- the subject -------------------------------------------------------------------------


def test_subject_of_leaves_an_unconfirmed_address_out() -> None:
    user = User(id=PERSON, email="Fan@Site.test", email_verified_at=None)
    assert entitlements.subject_of(user) == entitlements.Subject(PERSON, None)
    user.email_verified_at = datetime.now(UTC)
    assert entitlements.subject_of(user) == entitlements.Subject(PERSON, "Fan@Site.test")


def test_subject_of_a_visitor_is_no_one() -> None:
    assert entitlements.subject_of(None) == entitlements.Subject(None, None)


# --- the question ------------------------------------------------------------------------


async def test_the_first_module_in_id_order_to_grant_wins(
    db: AsyncSession, pair: tuple[Opens, Opens]
) -> None:
    first, second = pair
    first.users.add(PERSON)
    second.users.add(PERSON)
    found = await entitlements.check(db, KIND, "r1", entitlements.Subject(PERSON, None))
    assert found == entitlements.Grant("first")
    assert second.asked == []  # asked only when the one before didn't grant


async def test_install_asks_in_module_id_order_whatever_order_it_is_given(db: AsyncSession) -> None:
    first, second = Opens("first", users=(PERSON,)), Opens("second", users=(PERSON,))
    with _registered([("bb", second), ("aa", first)], Switches("aa", "bb")):
        found = await entitlements.check(db, KIND, "r1", entitlements.Subject(PERSON, None))
        assert found == entitlements.Grant("first")
        assert second.asked == []


async def test_a_module_that_doesnt_grant_leaves_it_to_the_next(
    db: AsyncSession, pair: tuple[Opens, Opens]
) -> None:
    first, second = pair
    second.users.add(PERSON)
    found = await entitlements.check(db, KIND, "r1", entitlements.Subject(PERSON, None))
    assert found == entitlements.Grant("second")
    assert [resource for _, resource in first.asked] == ["r1"]


async def test_nobody_granting_is_no_grant(db: AsyncSession, pair: tuple[Opens, Opens]) -> None:
    assert await entitlements.check(db, KIND, "r1", entitlements.Subject(PERSON, None)) is None


async def test_a_kind_no_module_opens_is_denied_and_asks_no_one(
    db: AsyncSession, pair: tuple[Opens, Opens]
) -> None:
    first, second = pair
    first.users.add(PERSON)
    assert (
        await entitlements.check(db, "shop.video", "r1", entitlements.Subject(PERSON, None)) is None
    )
    assert first.asked == second.asked == []


async def test_a_module_that_is_off_isnt_asked(db: AsyncSession, pair: tuple[Opens, Opens]) -> None:
    first, second = pair
    first.users.add(PERSON)
    second.users.add(PERSON)
    built = entitlements.build([_module("aa", first), _module("bb", second)])
    entitlements.install(built, Switches("bb"))
    found = await entitlements.check(db, KIND, "r1", entitlements.Subject(PERSON, None))
    assert found == entitlements.Grant("second")
    assert first.asked == []
    entitlements.install(built, Switches())
    assert await entitlements.check(db, KIND, "r1", entitlements.Subject(PERSON, None)) is None


async def test_a_visitor_asks_no_one_and_has_no_grant(
    db: AsyncSession, pair: tuple[Opens, Opens]
) -> None:
    first, second = pair
    first.users.add(PERSON)
    assert await entitlements.check(db, KIND, "r1", entitlements.Subject(None, None)) is None
    assert first.asked == second.asked == []


async def test_a_vouched_address_reaches_the_source_and_may_open(
    db: AsyncSession, pair: tuple[Opens, Opens]
) -> None:
    first, _ = pair
    first.emails.add("fan@site.test")
    found = await entitlements.check(db, KIND, "r1", entitlements.Subject(None, "Fan@Site.test"))
    assert found == entitlements.Grant("first")
    assert first.asked == [(entitlements.Subject(None, "Fan@Site.test"), "r1")]


async def test_a_source_that_raises_is_no_grant_and_the_next_still_answers(
    db: AsyncSession, pair: tuple[Opens, Opens], caplog: pytest.LogCaptureFixture
) -> None:
    first, second = pair
    first.error = RuntimeError("the buyer's card is 4242 4242 4242 4242")
    second.users.add(PERSON)
    with caplog.at_level(logging.WARNING, logger="kernel.entitlements"):
        found = await entitlements.check(db, KIND, "r1", entitlements.Subject(PERSON, None))
    assert found == entitlements.Grant("second")
    logged = caplog.text
    assert "aa" in logged
    assert "RuntimeError" in logged  # by the error's type, never its message
    assert "4242" not in logged


async def test_a_source_that_alone_raises_is_denied(
    db: AsyncSession, pair: tuple[Opens, Opens]
) -> None:
    first, second = pair
    first.error = second.error = ValueError("boom")
    assert await entitlements.check(db, KIND, "r1", entitlements.Subject(PERSON, None)) is None


async def test_a_database_error_in_a_source_leaves_the_transaction_readable(
    db: AsyncSession,
) -> None:
    after = Opens("after", users=(PERSON,))
    built = entitlements.build([_module("aa", Divides(), grants=[KIND]), _module("bb", after)])
    with _registered(built, Switches("aa", "bb")):
        found = await entitlements.check(db, KIND, "r1", entitlements.Subject(PERSON, None))
        assert found == entitlements.Grant("after")
        assert await db.scalar(text("SELECT 1")) == 1  # not "current transaction is aborted"


@pytest.mark.parametrize("wrong", [True, "yes", {"reason": "x"}])
async def test_an_answer_that_isnt_a_grant_is_no_grant(
    db: AsyncSession, pair: tuple[Opens, Opens], wrong: Any
) -> None:
    first, second = pair
    first.answer = second.answer = wrong
    assert await entitlements.check(db, KIND, "r1", entitlements.Subject(PERSON, None)) is None


async def test_a_grant_keeps_its_until(db: AsyncSession, pair: tuple[Opens, Opens]) -> None:
    first, _ = pair
    until = datetime(2027, 1, 1, tzinfo=UTC)
    first.answer = entitlements.Grant("trial", until)
    found = await entitlements.check(db, KIND, "r1", entitlements.Subject(PERSON, None))
    assert found == entitlements.Grant("trial", until)


async def test_a_kind_or_an_id_that_isnt_one_is_refused(
    db: AsyncSession, pair: tuple[Opens, Opens]
) -> None:
    subject = entitlements.Subject(PERSON, None)
    with pytest.raises(ValueError, match="kind"):
        await entitlements.check(db, "file", "r1", subject)
    with pytest.raises(ValueError, match="id"):
        await entitlements.check(db, KIND, "r" * 201, subject)
    with pytest.raises(ValueError, match="id"):
        await entitlements.check(db, KIND, "", subject)


# --- owners and the permission ------------------------------------------------------------


async def test_an_owner_passes_with_no_grant_and_no_source_asked(
    db: AsyncSession, pair: tuple[Opens, Opens]
) -> None:
    owner = await _person(db, "owner")
    found = await entitlements.check(db, KIND, "r1", entitlements.subject_of(owner))
    assert found == entitlements.Grant("owner")
    assert pair[0].asked == pair[1].asked == []


async def test_a_holder_of_the_permission_passes_and_a_member_doesnt(
    db: AsyncSession, pair: tuple[Opens, Opens]
) -> None:
    permission = "kernel.settings.manage"  # an admin's, not an editor's or a member's
    admin = await _person(db, "admin")
    editor = await _person(db, "editor")
    member = await _person(db, "member")
    for person, passes in ((admin, True), (editor, False), (member, False)):
        found = await entitlements.check(
            db, KIND, "r1", entitlements.subject_of(person), permission=permission
        )
        assert found == (entitlements.Grant("permission") if passes else None), person.email


async def test_the_permission_must_be_named_to_count(
    db: AsyncSession, pair: tuple[Opens, Opens]
) -> None:
    admin = await _person(db, "admin")
    assert await entitlements.check(db, KIND, "r1", entitlements.subject_of(admin)) is None


async def test_a_holder_who_is_granted_too_is_a_permission_pass_first(
    db: AsyncSession, pair: tuple[Opens, Opens]
) -> None:
    admin = await _person(db, "admin")
    pair[0].users.add(admin.id)
    found = await entitlements.check(
        db, KIND, "r1", entitlements.subject_of(admin), permission="kernel.settings.manage"
    )
    assert found == entitlements.Grant("permission")


async def test_a_vouched_address_is_never_an_owner(
    db: AsyncSession, pair: tuple[Opens, Opens]
) -> None:
    owner = await _person(db, "owner")
    found = await entitlements.check(db, KIND, "r1", entitlements.Subject(None, owner.email))
    assert found is None


# --- a list: which of these ids -----------------------------------------------------------


async def test_granted_answers_the_ids_the_person_may_open(
    db: AsyncSession, pair: tuple[Opens, Opens]
) -> None:
    person = await _person(db)
    pair[0].users.add(person.id)
    pair[0].only = {"r1", "r2"}
    found = await entitlements.granted(db, person, KIND, ["r1", "r2", "r3", "r1"])
    assert found == {"r1", "r2"}
    assert [resource for _, resource in pair[0].asked].count("r1") == 1  # each id asked once


async def test_granted_asks_the_second_module_for_what_the_first_left(
    db: AsyncSession, pair: tuple[Opens, Opens]
) -> None:
    person = await _person(db)
    pair[0].users.add(person.id)
    pair[0].only = {"r1"}
    pair[1].users.add(person.id)
    pair[1].only = {"r3"}
    assert await entitlements.granted(db, person, KIND, ["r1", "r2", "r3"]) == {"r1", "r3"}


async def test_granted_gives_an_owner_everything_without_asking(
    db: AsyncSession, pair: tuple[Opens, Opens]
) -> None:
    owner = await _person(db, "owner")
    assert await entitlements.granted(db, owner, KIND, ["a", "b"]) == {"a", "b"}
    assert pair[0].asked == pair[1].asked == []


async def test_granted_gives_a_visitor_nothing(db: AsyncSession, pair: tuple[Opens, Opens]) -> None:
    pair[0].users.add(PERSON)
    assert await entitlements.granted(db, None, KIND, ["a", "b"]) == set()
    assert pair[0].asked == []


async def test_granted_with_the_permission(db: AsyncSession, pair: tuple[Opens, Opens]) -> None:
    admin = await _person(db, "admin")
    member = await _person(db, "member")
    permission = "kernel.settings.manage"
    assert await entitlements.granted(db, admin, KIND, ["a"], permission=permission) == {"a"}
    assert await entitlements.granted(db, member, KIND, ["a"], permission=permission) == set()


async def test_granted_refuses_too_many_ids_and_a_bad_one(
    db: AsyncSession, pair: tuple[Opens, Opens]
) -> None:
    person = await _person(db)
    assert await entitlements.granted(db, person, KIND, []) == set()
    with pytest.raises(ValueError, match="200"):
        await entitlements.granted(db, person, KIND, [str(each) for each in range(201)])
    with pytest.raises(ValueError, match="id"):
        await entitlements.granted(db, person, KIND, ["fine", "r" * 201])


# --- the offers ---------------------------------------------------------------------------


async def test_offers_name_their_module_and_keep_only_paths_on_the_site(
    db: AsyncSession, pair: tuple[Opens, Opens], caplog: pytest.LogCaptureFixture
) -> None:
    first, second = pair
    first.offered = [
        entitlements.Offer("Join Gold", "/join/gold"),
        entitlements.Offer("Elsewhere", "https://evil.test/join"),
        entitlements.Offer("Same scheme", "//evil.test/join"),
        entitlements.Offer("Script", "javascript:alert(1)"),
        entitlements.Offer("Relative", "join"),
        entitlements.Offer("Backslash", "/\\evil.test"),
        entitlements.Offer("Tab", "/join\t/gold"),
        entitlements.Offer("Nothing to say", ""),
        entitlements.Offer("", "/join/empty"),
        entitlements.Offer("Too long", "/" + "a" * 500),
    ]
    second.offered = [entitlements.Offer("Buy it", "/buy?thing=r1")]
    with caplog.at_level(logging.WARNING, logger="kernel.entitlements"):
        found = await entitlements.offers(db, KIND, "r1")
    assert found == [
        entitlements.Offered("aa", "Join Gold", "/join/gold"),
        entitlements.Offered("bb", "Buy it", "/buy?thing=r1"),
    ]
    assert "evil.test" not in caplog.text  # what's dropped is logged by module, never by its link
    assert first.asked_offers == second.asked_offers == ["r1"]


async def test_a_source_whose_offers_fail_or_are_not_a_list_is_skipped(
    db: AsyncSession, pair: tuple[Opens, Opens]
) -> None:
    first, second = pair
    first.offered = RuntimeError("down")
    second.offered = [entitlements.Offer("Buy it", "/buy"), "not an offer", None]
    assert await entitlements.offers(db, KIND, "r1") == [
        entitlements.Offered("bb", "Buy it", "/buy")
    ]
    first.offered = "a string"
    assert await entitlements.offers(db, KIND, "r1") == [
        entitlements.Offered("bb", "Buy it", "/buy")
    ]


async def test_offers_are_capped_and_a_module_that_is_off_offers_nothing(
    db: AsyncSession, pair: tuple[Opens, Opens]
) -> None:
    first, second = pair
    first.offered = [entitlements.Offer(f"Plan {each}", f"/plan/{each}") for each in range(50)]
    found = await entitlements.offers(db, KIND, "r1")
    assert len(found) == entitlements.MAX_OFFERS
    assert found[0] == entitlements.Offered("aa", "Plan 0", "/plan/0")
    entitlements.install(
        entitlements.build([_module("aa", first), _module("bb", second)]), Switches("bb")
    )
    assert await entitlements.offers(db, KIND, "r1") == []
    assert first.asked_offers == ["r1"]  # only the once, before it was off


async def test_a_kind_nobody_opens_offers_nothing(
    db: AsyncSession, pair: tuple[Opens, Opens]
) -> None:
    assert await entitlements.offers(db, "shop.video", "r1") == []


# --- the route dependency -----------------------------------------------------------------


def test_require_access_marks_the_route_for_the_audit() -> None:
    assert access_of(kernel.require_access(KIND)) == "entitlement"
    assert (
        access_of(kernel.require_access(KIND, param="thing", permission="shop.file.edit"))
        == "entitlement"
    )


def test_require_access_refuses_a_kind_that_isnt_one_when_declared() -> None:
    with pytest.raises(ValueError, match="kind"):
        kernel.require_access("file")

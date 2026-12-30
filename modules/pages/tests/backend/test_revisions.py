"""A page's versions and the trash (`pages.revisions`, hook 15, decision 0134):
a version brought back, its address when somebody has it now, and a deleted
page back as it was, as a draft."""

from __future__ import annotations

import uuid
from datetime import timedelta
from typing import Any

import pytest
from pages import service
from pages.models import MAX_ADDRESS, Move, Page
from sqlalchemy import delete, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import Problem, clock, revisions, server_copy
from kernel.models import Revision, Trash

from ..conftest import address, make_person
from .test_service import _routes

pytestmark = pytest.mark.db

TYPE = "pages.page"


@pytest.fixture
def later(monkeypatch: pytest.MonkeyPatch) -> Any:
    """`later(minutes)`: the clock that much on, past the ten minutes that make
    one person's saves one version."""
    ahead = timedelta(0)
    real = clock.now

    def move(minutes: float) -> None:
        nonlocal ahead
        ahead += timedelta(minutes=minutes)

    monkeypatch.setattr(clock, "now", lambda: real() + ahead)
    return move


async def _editor(db: AsyncSession) -> uuid.UUID:
    person = await make_person(db, "Ana Editor")
    await db.execute(
        text("INSERT INTO auth_user_role (user_id, role_id) VALUES (:id, 'editor')"),
        {"id": person},
    )
    await db.commit()
    return person


async def _new(db: AsyncSession, by: uuid.UUID, *, live: bool = False, **fields: Any) -> Page:
    page = await service.create(
        db,
        {"title": "About", "address": address(), "body": "We make music.", **fields},
        by=by,
        routes=None,
    )
    if live:
        await service.publish(db, page.id, None, by=by)
    await db.commit()
    return page


async def _save(db: AsyncSession, page: Page, by: uuid.UUID, **fields: Any) -> Page:
    saved = await service.change(db, page.id, page.version, fields, by=by, routes=None)
    await db.commit()
    return saved


async def _versions(db: AsyncSession, page_id: uuid.UUID) -> list[Revision]:
    return list(
        await db.scalars(
            select(Revision)
            .where(Revision.type == TYPE, Revision.thing_id == page_id)
            .order_by(Revision.number)
        )
    )


async def _bring_back(
    db: AsyncSession, by: uuid.UUID, page_id: uuid.UUID, number: int
) -> tuple[Page, list[str]]:
    row = next(each for each in await _versions(db, page_id) if each.number == number)
    now = await service.get(db, page_id)
    restored = await revisions.bring_back(db, by, row.id, version=now.version)
    await db.commit()
    page = await service.get(db, page_id)
    assert restored.version == page.version
    return page, list(restored.left_out)


async def _delete(db: AsyncSession, by: uuid.UUID, page_id: uuid.UUID) -> uuid.UUID:
    """Deletes the page, and gives its row in the trash."""
    await service.remove(db, page_id, by=by)
    await db.commit()
    found = await db.scalar(select(Trash.id).where(Trash.type == TYPE, Trash.thing_id == page_id))
    assert found is not None
    return found


async def _restore(db: AsyncSession, by: uuid.UUID, trash_id: uuid.UUID) -> tuple[Page, list[str]]:
    row, _, restored = await revisions.restore(db, by, trash_id)
    await db.commit()
    return await service.get(db, row.thing_id), list(restored.left_out)


async def test_a_version_shows_what_changed_and_comes_back_whole(
    db: AsyncSession, later: Any
) -> None:
    ana = await _editor(db)
    page = await _new(db, ana, live=True, in_footer=True, menu_order=2)
    old = page.address
    later(11)
    new = address()
    await _save(db, page, ana, address=new, body="We make films.", in_footer=False, menu_order=0)

    was = (await _versions(db, page.id))[0]
    _, changes, _ = await revisions.shown(db, ana, was.id)
    assert [(each.label, each.then, each.now) for each in changes] == [
        ("Page", "We make music.", "We make films."),
        ("Address", old, new),
        ("In the footer", "On", "Off"),
        ("Place", "2", "0"),
    ]
    back, left = await _bring_back(db, ana, page.id, 1)
    assert left == []
    assert (back.address, back.body, back.in_footer, back.menu_order) == (
        old,
        "We make music.",
        True,
        2,
    )
    assert await service.moves_of(db, page.id) == [new]  # live, so the newer address leads here


async def test_a_page_keeps_its_address_when_the_one_it_had_is_taken(
    db: AsyncSession, later: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    ana = await _editor(db)
    page = await _new(db, ana)
    old = page.address
    later(11)
    page = await _save(db, page, ana, title="Who we are", address=(now := address()))
    await _new(db, ana, address=old)
    back, left = await _bring_back(db, ana, page.id, 1)
    assert (back.title, back.address, left) == ("About", now, [f"the address {old}"])

    # The site answers /blog itself since: a module turned on after the page left it.
    blog = await _new(db, ana, address=f"/blog-{uuid.uuid4().hex[:6]}")
    (row,) = await _versions(db, blog.id)
    row.fields = {**(row.fields or {}), "address": "/blog"}
    await db.commit()
    monkeypatch.setattr(server_copy, "routes", _routes)
    kept = blog.address
    back, left = await _bring_back(db, ana, blog.id, 1)
    assert (back.address, left) == (kept, ["the address /blog"])


async def test_a_page_saved_meanwhile_isnt_written_over(db: AsyncSession, later: Any) -> None:
    ana = await _editor(db)
    page = await _new(db, ana)
    later(11)
    await _save(db, page, ana, title="Theirs")
    row = (await _versions(db, page.id))[0]
    with pytest.raises(Problem) as refused:
        await revisions.bring_back(db, ana, row.id, version=1)
    await db.rollback()
    assert (refused.value.code, refused.value.status) == ("pages.changed", 409)


async def test_an_older_page_loses_nothing_to_its_first_save(db: AsyncSession) -> None:
    ana = await _editor(db)
    page = await _new(db, ana)
    await db.execute(delete(Revision).where(Revision.thing_id == page.id))  # before hook 15
    await db.commit()
    await _save(db, page, ana, title="Who we are")
    assert [(each.fields["title"], each.by_id) for each in await _versions(db, page.id)] == [
        ("About", None),
        ("Who we are", ana),
    ]


async def test_a_deleted_page_comes_back_whole_as_a_draft(db: AsyncSession) -> None:
    ana = await _editor(db)
    page = await _new(
        db,
        ana,
        live=True,
        in_header=True,
        menu_order=4,
        search_title="About us",
        search_description="Who we are.",
    )
    old = page.address
    page = await _save(db, page, ana, address=address())
    was = await service.full(db, await service.get(db, page.id))
    dates = (page.created_at, page.published_at)

    trashed = await _delete(db, ana, page.id)
    assert await service.live(db, was["address"]) is None
    assert await service.live(db, old) is None
    assert page.id not in {each.id for each in await service.menu(db, "header")}

    back, left = await _restore(db, ana, trashed)
    assert left == []
    now = await service.full(db, back)
    assert {key for key in was if was[key] != now[key]} == {"status", "version", "updated_at"}
    assert (now["status"], back.version) == ("draft", was["version"] + 1)
    assert (back.created_at, back.published_at) == dates
    assert await service.moves_of(db, page.id) == [old]

    await service.publish(db, back.id, None, by=ana)
    await db.commit()
    found = await service.live(db, old)
    assert isinstance(found, Move)
    assert await service.moved_to(db, found) == was["address"]


async def test_a_restored_page_takes_no_address_that_is_someones(
    db: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Another page's, one that leads to another page, or the site's own."""
    ana = await _editor(db)
    page = await _new(db, ana, live=True)
    first = page.address
    page = await _save(db, page, ana, address=(second := address()))
    trashed = await _delete(db, ana, page.id)
    await _new(db, ana, address=second)
    leads = await _new(db, ana, live=True, address=f"{second}-2")
    await _save(db, leads, ana, address=address())
    await _new(db, ana, address=first)

    back, left = await _restore(db, ana, trashed)
    assert (back.address, left) == (f"{second}-3", [f"the address {second}"])
    assert await service.moves_of(db, page.id) == []

    trashed = await _delete(db, ana, page.id)
    row = await db.get(Trash, trashed)
    assert row is not None
    row.fields = {**row.fields, "address": "/contact"}
    await db.commit()
    monkeypatch.setattr(server_copy, "routes", _routes)
    back, left = await _restore(db, ana, trashed)
    assert left == ["the address /contact"]
    assert back.address.startswith("/contact-")


async def test_a_numbered_address_still_fits(db: AsyncSession) -> None:
    ana = await _editor(db)
    long = f"/{uuid.uuid4().hex}{'a' * (MAX_ADDRESS - 33)}"
    assert len(long) == MAX_ADDRESS
    await _new(db, ana, address=long)
    found = await service.next_free(db, long, None)
    assert found == f"{long[: MAX_ADDRESS - 2]}-2"


async def test_an_older_releases_page_comes_back_without_the_fields_it_never_had(
    db: AsyncSession,
) -> None:
    ana = await _editor(db)
    page = await _new(db, ana)
    trashed = await _delete(db, ana, page.id)
    row = await db.get(Trash, trashed)
    assert row is not None
    row.fields = {key: row.fields[key] for key in ("title", "address")}
    row.aside = {}
    await db.commit()
    back, left = await _restore(db, ana, trashed)
    assert (back.title, back.body, back.in_header, left) == ("About", "", False, [])


async def test_deleted_forever_nothing_of_it_is_left(db: AsyncSession) -> None:
    ana = await _editor(db)
    page = await _new(db, ana)
    trashed = await _delete(db, ana, page.id)
    await revisions.delete_forever(db, ana, trashed)
    await db.commit()
    assert await _versions(db, page.id) == []
    assert await db.get(Trash, trashed) is None

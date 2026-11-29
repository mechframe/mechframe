"""roster's hooks and public surface (`dev plans/contracts/roster.md` §2, §7):
item references, the server copy, `public.py`, search, export and erase, and
the settings."""

from __future__ import annotations

import json
import uuid
from typing import Any

import pytest
from pydantic import ValidationError
from roster import privacy as roster_privacy
from roster import public, service
from roster import refs as roster_refs
from roster.models import Profile
from roster.schemas import Settings
from roster.search import SEARCH
from roster.server_copy import PAGES
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import load_module, privacy, refs, server_copy

from ..conftest import make_image, make_person, make_role, new_discipline, slug
from .conftest import Things

pytestmark = pytest.mark.db

(MEMBERS,) = roster_refs.REFS
STAFF = uuid.UUID("00000000-0000-0000-0000-00000000aaaa")


async def _profile(db: AsyncSession, *, shown: bool = True, **fields: Any) -> Profile:
    profile = await service.create(
        db, {"name": fields.pop("name", "J Tone"), "slug": slug()}, by=STAFF
    )
    await db.commit()
    changed = await service.change(
        db,
        profile.id,
        1,
        {"shown": shown, "line": "MC and producer", **fields},
        by=STAFF,
        manages=True,
        edits=True,
    )
    await db.commit()
    return changed


# --- item references (hook 11) ---------------------------------------------------------------


async def test_members_are_pointed_at_live_while_shown(db: AsyncSession) -> None:
    photo = await make_image(db)
    shown = await _profile(db, photo_id=str(photo))
    hidden = await _profile(db, shown=False)
    found = await MEMBERS.find(db, [shown.id, hidden.id, uuid.uuid4()])
    assert set(found) == {shown.id, hidden.id}
    ref = found[shown.id]
    assert (ref.title, ref.line, ref.live, ref.path) == (
        "J Tone",
        "MC and producer",
        True,
        service.path(shown),
    )
    assert ref.image is not None
    assert (found[hidden.id].live, found[hidden.id].path) == (False, None)


async def test_the_picker_finds_members_by_name_hidden_ones_too(db: AsyncSession) -> None:
    name = f"Danja {uuid.uuid4().hex[:6]}"
    one = await _profile(db, name=name, shown=False)
    two = await _profile(db, name=f"{name} Rus")
    page = await MEMBERS.pick(db, name, cursor=None, limit=1)
    assert [ref.id for ref in page["items"]] == [two.id]
    assert page["next_cursor"] is not None
    rest = await MEMBERS.pick(db, name, cursor=page["next_cursor"], limit=5)
    assert [ref.id for ref in rest["items"]] == [one.id]
    with pytest.raises(ValueError, match="isn't a page"):
        await MEMBERS.pick(db, None, cursor="nonsense", limit=5)


def test_the_kernel_takes_roster_s_one_type() -> None:
    from pathlib import Path

    module = load_module(Path(__file__).resolve().parents[2] / "module.json")
    assert refs.build([module]).keys() == {"roster.profile"}


# --- the server copy (SPEC 9) ----------------------------------------------------------------


async def test_a_member_s_page_is_read_without_javascript(db: AsyncSession, things: Things) -> None:
    discipline = await new_discipline(db, "Poetry")
    profile = await _profile(
        db,
        bio="In my own words.\n\nA second thought.",
        links=["https://soundcloud.com/j-tone"],
        disciplines=[discipline],
        photo_id=str(await make_image(db)),
        work=[{"type": things.type, "id": str(things.add("Catalyst"))}],
    )
    assert PAGES is not None
    page = await PAGES.page(db, service.path(profile), {"slug": profile.slug})
    assert isinstance(page, server_copy.Page)
    assert page.title.startswith("J Tone")
    assert page.description == "In my own words. A second thought."
    words = str(page.words)
    for said in (
        "<h1>J Tone</h1>",
        "MC and producer",
        "Poetry",
        "A second thought.",
        "https://soundcloud.com/j-tone",
        ">Things<",
        ">Catalyst<",
        'href="/collective"',
    ):
        assert said in words, said
    (data,) = page.data
    assert data["@type"] == "ProfilePage"
    person = data["mainEntity"]
    assert (person["@type"], person["name"], person["description"]) == (
        "Person",
        "J Tone",
        "MC and producer",
    )
    assert person["sameAs"] == ["https://soundcloud.com/j-tone"]
    assert page.image is not None
    assert page.kind == "profile"


async def test_a_hidden_member_is_a_real_404_and_an_old_slug_a_move(db: AsyncSession) -> None:
    assert PAGES is not None
    hidden = await _profile(db, shown=False)
    assert await PAGES.page(db, service.path(hidden), {"slug": hidden.slug}) is None
    moving = await _profile(db)
    old = moving.slug
    moved = await service.change(
        db, moving.id, moving.version, {"slug": slug()}, by=STAFF, manages=True, edits=True
    )
    await db.commit()
    found = await PAGES.page(db, f"/collective/{old}", {"slug": old})
    assert isinstance(found, server_copy.Moved)
    assert found.path == service.path(moved)


async def test_the_collective_page_lists_the_shown_members(db: AsyncSession) -> None:
    shown = await _profile(db, name=f"Shown {uuid.uuid4().hex[:6]}")
    hidden = await _profile(db, name=f"Hidden {uuid.uuid4().hex[:6]}", shown=False)
    assert PAGES is not None
    page = await PAGES.page(db, "/collective", {})
    assert isinstance(page, server_copy.Page)
    words = str(page.words)
    assert shown.name in words
    assert hidden.name not in words
    assert "<h1>Members</h1>" in words
    (collection,) = page.data
    assert collection["@type"] == "CollectionPage"
    entries = {entry.path for entry in await PAGES.sitemap(db)}
    assert {"/collective", service.path(shown)} <= entries
    assert service.path(hidden) not in entries


# --- public.py, search, export and erase -----------------------------------------------------


async def test_profile_cards_are_the_shown_members_in_the_order_asked(db: AsyncSession) -> None:
    first, second = await _profile(db), await _profile(db)
    hidden = await _profile(db, shown=False)
    cards = await public.profile_cards(db, [second.id, hidden.id, first.id])
    assert [card.id for card in cards] == [str(second.id), str(first.id)]
    assert "user_id" not in cards[0].model_dump()


async def test_search_reads_shown_members_alone(db: AsyncSession) -> None:
    shown = await _profile(db, bio="Rhymes about the river.")
    hidden = await _profile(db, shown=False)
    (source,) = SEARCH
    document = await source.document(db, shown.id)
    assert document is not None
    assert "Rhymes about the river." in document.body
    assert await source.document(db, hidden.id) is None
    found = [each.id async for each in source.documents(db)]
    assert shown.id in found
    assert hidden.id not in found


async def test_an_export_gives_the_linked_profile_and_an_erase_keeps_the_page(
    db: AsyncSession,
) -> None:
    member = await make_person(db, "OrigiNaliti", role=await make_role(db, service.EDIT))
    profile = await _profile(db, user_id=str(member), bio="My words.")
    subject = privacy.Subject(user_id=member, email="x@example.test")
    exported = await roster_privacy.export_user_data(db, subject)
    (only,) = exported["profiles"]
    assert (only["id"], only["bio"], only["address"]) == (
        str(profile.id),
        "My words.",
        service.path(profile),
    )
    await roster_privacy.delete_user_data(db, subject)
    await db.commit()
    await db.refresh(profile)
    assert profile.user_id is None
    assert profile.shown
    assert (await roster_privacy.export_user_data(db, subject))["profiles"] == []


# --- the settings ----------------------------------------------------------------------------


def test_the_settings_hold_a_title_a_lead_a_booking_link_and_tab_names() -> None:
    found = Settings.model_validate(
        {
            "title": " The collective ",
            "booking_link": "/contact",
            "tab_names": {"discography.release": "Music", "blog.post": "  "},
        }
    )
    assert (found.title, found.booking_link) == ("The collective", "/contact")
    assert found.tab_names == {"discography.release": "Music"}
    for bad in (
        {"booking_link": "javascript:alert(1)"},
        {"booking_link": "//elsewhere.test"},
        {"title": ""},
        {"lead": "two\nlines"},
        {"tab_names": {"nodot": "Music"}},
    ):
        with pytest.raises(ValidationError):
            Settings.model_validate(bad)


def test_the_manifest_and_the_settings_agree() -> None:
    from pathlib import Path

    manifest = json.loads(
        (Path(__file__).resolve().parents[2] / "module.json").read_text(encoding="utf-8")
    )
    declared = {each["key"]: each["default"] for each in manifest["settings"]}
    assert declared == Settings().model_dump()

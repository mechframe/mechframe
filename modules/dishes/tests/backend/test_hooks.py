"""dishes' hooks and public surface (`dev plans/contracts/dishes.md` §2, §7):
item references to a dish and a version, search, the server copy and what a
site takes from it, `public.py`, export and erase, the seed, and that nothing
it keeps, takes or answers is an amount."""

from __future__ import annotations

import json
import re
import uuid
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from dishes import privacy as dishes_privacy
from dishes import public, service
from dishes import seed as dishes_seed
from dishes.models import Dish, Part, Version
from dishes.refs import REFS
from dishes.schemas import DishChange
from dishes.search import SEARCH
from dishes.server_copy import PAGES
from media import public as media
from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import load_module, privacy, refs, seed, server_copy

from .conftest import FILES, make_image, make_person, new_dish

pytestmark = pytest.mark.db

DISHES, VERSIONS = REFS
MODULE = Path(__file__).resolve().parents[2] / "module.json"
#: What a recipe has and a dish never does (decision 0124).
AMOUNTS = re.compile(
    r"amount|quantity|ratio|gram|weight|measure|temperature|minutes|duration|method|step|"
    r"ingredient|serving|yield|unit"
)


# --- item references (hook 11) ---------------------------------------------------------------


def test_the_kernel_takes_its_two_types() -> None:
    assert refs.build([load_module(MODULE)]).keys() == {"dishes.dish", "dishes.version"}


async def test_a_dish_and_its_versions_are_live_while_its_published(db: AsyncSession) -> None:
    image = await make_image(db)
    dish = await new_dish(db, name="Banana bread", picture={"image_id": str(image)}, parts=[])
    draft = await new_dish(db, live=False)
    one = (await service.one(db, dish))["versions"][0]
    hidden = (await service.one(db, draft))["versions"][0]
    found = await DISHES.find(db, [dish.id, draft.id, uuid.uuid4()])
    assert set(found) == {dish.id, draft.id}
    shown = found[dish.id]
    assert (shown.title, shown.line) == ("Banana bread", "Late summer, on a plate.")
    assert (shown.live, shown.path) == (True, f"/dishes/{dish.slug}")
    assert shown.image is not None
    assert shown.image.startswith(FILES)
    assert " " not in shown.image
    assert (found[draft.id].live, found[draft.id].path) == (False, None)
    assert found[draft.id].image == "/renders/tart.webp"
    ids = [uuid.UUID(one["id"]), uuid.UUID(hidden["id"])]
    versions = await VERSIONS.find(db, ids)
    first = versions[ids[0]]
    assert (first.title, first.line) == ("Banana bread: Dairy-free", "Almond cheese instead")
    assert (first.live, first.path, first.image) == (True, shown.path, shown.image)
    assert (versions[ids[1]].live, versions[ids[1]].path) == (False, None)


async def test_each_carries_the_dishs_allergen_line_and_when_it_was_signed_off(
    db: AsyncSession,
) -> None:
    dish = await new_dish(db)
    draft = await new_dish(db, live=False, allergens="")
    version = uuid.UUID((await service.one(db, dish))["versions"][0]["id"])
    hidden = uuid.UUID((await service.one(db, draft))["versions"][0]["id"])
    signed = dish.signed_off_at
    assert signed is not None
    shown = (await DISHES.find(db, [dish.id]))[dish.id]
    assert (shown.caution, shown.changed) == (dish.allergens, signed)
    one = (await VERSIONS.find(db, [version]))[version]
    assert (one.caution, one.changed) == (dish.allergens, signed)
    picked = (await VERSIONS.pick(db, dish.name, cursor=None, limit=5))["items"]
    assert {(each.caution, each.changed) for each in picked if each.id == version} == {
        (dish.allergens, signed)
    }
    # A draft nobody has signed off says no time, and an empty line isn't one.
    for found in (
        (await DISHES.find(db, [draft.id]))[draft.id],
        (await VERSIONS.find(db, [hidden]))[hidden],
    ):
        assert (found.caution, found.changed) == (None, None)


async def test_only_a_change_to_what_a_dish_says_moves_its_time(db: AsyncSession) -> None:
    dish = await new_dish(db)
    signer = await make_person(db)
    before = (await DISHES.find(db, [dish.id]))[dish.id].changed
    # Its place on the home page is where it goes, not what it is; and a save that changes nothing.
    await service.change(db, dish.id, dish.version, {"home": "wide"}, by=signer, signs=True)
    await service.change(
        db, dish.id, dish.version, {"allergens": dish.allergens}, by=signer, signs=True
    )
    assert (await DISHES.find(db, [dish.id]))[dish.id].changed == before
    said = "Contains wheat, milk and egg."
    await service.change(db, dish.id, dish.version, {"allergens": said}, by=signer, signs=True)
    after = (await DISHES.find(db, [dish.id]))[dish.id]
    assert after.caution == said
    assert after.changed is not None
    assert after.changed != before


async def test_the_pickers_find_by_name_a_page_at_a_time(db: AsyncSession) -> None:
    word = f"Tart{uuid.uuid4().hex[:8]}"
    first = await new_dish(db, live=False, name=f"{word} 100%")
    second = await new_dish(db, name=f"{word} two")
    page = await DISHES.pick(db, word, cursor=None, limit=1)
    assert [each.id for each in page["items"]] == [second.id]
    after = await DISHES.pick(db, word, cursor=page["next_cursor"], limit=1)
    assert [each.id for each in after["items"]] == [first.id]
    assert after["next_cursor"] is None
    assert [
        each.id for each in (await DISHES.pick(db, f"{word} 100%", cursor=None, limit=5))["items"]
    ] == [first.id]
    assert (await DISHES.pick(db, f"{word}_two", cursor=None, limit=5))["items"] == []
    seen: list[str] = []
    cursor = None
    while True:
        rows = await VERSIONS.pick(db, f"{word} two: ", cursor=cursor, limit=1)
        seen += [each.title for each in rows["items"]]
        cursor = rows["next_cursor"]
        if cursor is None:
            break
    assert sorted(seen) == [f"{word} two: Dairy-free", f"{word} two: Small plates"]
    everything = await DISHES.pick(db, None, cursor=None, limit=50)
    assert second.id in {each.id for each in everything["items"]}
    for source in REFS:
        for wrong in ("nope", "2026-01-01~x", f"2026-01-01T00:00:00~{uuid.uuid4()}"):
            with pytest.raises(ValueError, match=r".+"):
                await source.pick(db, word, cursor=wrong, limit=1)


# --- search (hook 3) -------------------------------------------------------------------------


async def test_search_reads_every_word_of_a_published_dish(db: AsyncSession) -> None:
    dish, draft = await new_dish(db), await new_dish(db, live=False)
    (source,) = SEARCH
    found = await source.document(db, dish.id)
    assert found is not None
    assert (found.title, found.path) == ("Tomato tart", f"/dishes/{dish.slug}")
    for said in ("Late summer", "Slow-roasted", "Stays crisp", "Almond cheese", "wheat and milk"):
        assert said in found.body
    assert await source.document(db, draft.id) is None
    every = {each.id async for each in source.documents(db)}
    assert dish.id in every
    assert draft.id not in every


# --- the server copy (SPEC 9) ----------------------------------------------------------------


async def test_a_dishs_page_is_read_without_javascript(db: AsyncSession) -> None:
    dish = await new_dish(db)
    assert PAGES is not None
    page = await PAGES.page(db, service.path(dish), {"slug": dish.slug})
    assert isinstance(page, server_copy.Page)
    assert page.title.startswith("Tomato tart")
    assert page.description == "A crisp open tart. Slow-roasted tomatoes on top."
    words = str(page.words)
    for said in (
        "<h1>Tomato tart</h1>",
        "<p>A crisp open tart.</p>",
        "Roasted tomatoes: Bring the sweetness",
        "Dairy-free: Almond cheese instead",
        "<h2>Allergens</h2>",
        "Contains wheat and milk.",
        'href="/dishes"',
    ):
        assert said in words, said
    assert page.image == "/renders/tart.webp"
    assert page.thing == ("dishes.dish", dish.id)
    assert page.modified == dish.signed_off_at
    (data,) = page.data
    # A dish, never a recipe, and no word of nutrition, diets, health or prices.
    assert data["@type"] == "MenuItem"
    assert set(data) == {
        "@context",
        "@type",
        "name",
        "description",
        "url",
        "mainEntityOfPage",
        "image",
    }
    assert "Recipe" not in json.dumps(data)


async def test_a_long_summary_is_cut_at_a_word(db: AsyncSession) -> None:
    dish = await new_dish(db, summary="Slow roasted tomatoes " * 12, tagline="", versions=[])
    page = await public.page(db, dish.slug)
    assert page is not None
    assert len(page.description) <= 160
    assert re.search(r"(slow|roasted|tomatoes)…$", page.description, re.I)
    assert "Versions" not in str(page.words)


async def test_the_list_and_the_sitemap_hold_published_dishes_only(db: AsyncSession) -> None:
    dish, draft = await new_dish(db, name="Harvest pie"), await new_dish(db, live=False)
    assert PAGES is not None
    page = await PAGES.page(db, "/dishes", {})
    assert isinstance(page, server_copy.Page)
    assert f'href="/dishes/{dish.slug}"' in str(page.words)
    assert draft.slug not in str(page.words)
    (data,) = page.data
    assert data["@type"] == "CollectionPage"
    listed = [each["url"] for each in data["mainEntity"]["itemListElement"]]
    assert sum(url.endswith(f"/dishes/{dish.slug}") for url in listed) == 1
    entries = {entry.path: entry for entry in await PAGES.sitemap(db)}
    assert entries[f"/dishes/{dish.slug}"].modified == dish.signed_off_at
    assert "/dishes" in entries
    assert f"/dishes/{draft.slug}" not in entries
    assert await PAGES.page(db, service.path(draft), {"slug": draft.slug}) is None
    assert await PAGES.page(db, "/dishes/NOPE", {"slug": "NOPE"}) is None


async def test_with_nothing_published_the_list_says_so_and_isnt_in_the_sitemap(
    db: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def none(db: AsyncSession, *, home: bool = False) -> list[Dish]:
        return []

    monkeypatch.setattr(service, "published", none)
    assert "Nothing here yet." in str((await public.list_page(db)).words)
    assert await public.entries(db) == []


async def test_a_site_writes_its_own_words_over_the_modules_page(db: AsyncSession) -> None:
    """A site's pattern wins over a module's: its page keeps the head, picture
    and JSON-LD, and its sitemap lists each address once."""
    dish = await new_dish(db)

    class Site(server_copy.Pages):
        async def page(self, db: AsyncSession, path: str, params: object) -> server_copy.Page:
            theirs = await public.page(db, dish.slug)
            assert theirs is not None
            words = server_copy.article(server_copy.h1("Ours"))
            return replace(theirs, title="Ours", words=words)

        async def sitemap(self, db: AsyncSession) -> list[server_copy.Entry]:
            return await public.entries(db)

    patterns = ("/dishes", "/dishes/:slug")
    routes = server_copy.build(
        [load_module(MODULE)], server_copy.SitePages(public=patterns, pages=Site())
    )
    path = f"/dishes/{dish.slug}"
    match = routes.resolve(path)
    assert match is not None
    assert match.module == "site"
    page = await routes.pages_of("site").page(db, path, match.params)
    module = await public.page(db, dish.slug)
    assert isinstance(page, server_copy.Page)
    assert module is not None
    assert (page.title, page.image, page.data) == ("Ours", module.image, module.data)
    assert page.thing == ("dishes.dish", dish.id)
    listed = [
        entry.path for _, entry in await server_copy.entries(db, routes, frozenset({"dishes"}))
    ]
    assert listed.count(path) == listed.count("/dishes") == 1


# --- public.py -------------------------------------------------------------------------------


async def test_public_answers_published_dishes_only(db: AsyncSession) -> None:
    wide, other = await new_dish(db, home="wide"), await new_dish(db)
    draft = await new_dish(db, live=False, home="wide")
    cards = [each.id for each in await public.dish_cards(db)]
    assert {str(wide.id), str(other.id)} <= set(cards)
    assert str(draft.id) not in cards
    home = [each.id for each in await public.dish_cards(db, home=True)]
    assert str(wide.id) in home
    assert not {str(other.id), str(draft.id)} & set(home)
    found = await public.dish(db, wide.slug)
    assert found is not None
    assert found.allergens == "Contains wheat and milk."
    assert "signed" not in found.model_dump_json()
    assert await public.dish(db, draft.slug) is None
    assert await public.page(db, draft.slug) is None


# --- export and erase (hook 7) ---------------------------------------------------------------


async def test_a_signers_sign_offs_are_exported_and_their_name_erased(db: AsyncSession) -> None:
    signer = await make_person(db, "Ana Ruiz")
    dish = await new_dish(db, by=signer)
    signed_at = dish.signed_off_at
    subject = privacy.Subject(user_id=signer, email="ana@example.test")
    kept = await dishes_privacy.export_user_data(db, subject)
    assert isinstance(kept, dict)
    (line,) = kept["sign_offs"]
    assert (line["dish_id"], line["address"]) == (str(dish.id), f"/dishes/{dish.slug}")
    await dishes_privacy.delete_user_data(db, subject)
    await db.commit()
    await db.refresh(dish)
    assert (dish.status, dish.signed_off_by) == ("published", None)
    assert signed_at is not None
    assert dish.signed_off_at == signed_at
    assert (await service.one(db, dish))["signed_off"]["by"] is None


# --- the seed (hook 4) -----------------------------------------------------------------------


async def test_the_seed_is_two_invented_dishes_once(
    db: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    kept: dict[str, media.Picture] = {}

    async def store(db: AsyncSession, data: bytes, *, filename: str, **_: object) -> media.Picture:
        assert data.startswith(b"\x89PNG")
        if filename not in kept:
            image = await make_image(db)
            kept[filename] = (await media.pictures(db, [image]))[image]
        return kept[filename]

    async def user(role: str) -> uuid.UUID:
        assert role in {"admin", "editor"}  # never an owner
        return admin

    admin = await make_person(db, "Seeded Admin")
    monkeypatch.setattr(media, "storage_on", lambda: True)
    monkeypatch.setattr(media, "store", store)
    ctx: Any = SimpleNamespace(now=seed.NOW, user=user)
    # The kernel's own seed test runs every module's seed on this database first.
    slugs = [dishes_seed.TART["slug"], dishes_seed.SOUP["slug"]]
    for dish_id in list(await db.scalars(select(Dish.id).where(Dish.slug.in_(slugs)))):
        await service.take_down(db, dish_id, by=admin)
        await service.remove(db, dish_id, by=admin)
    await db.commit()
    before = await db.scalar(select(func.count()).select_from(Dish))
    for _ in range(2):
        await dishes_seed.seed(db, ctx)
        await db.commit()
    assert await db.scalar(select(func.count()).select_from(Dish)) == (before or 0) + 2
    tart = await service.live(db, "tomato-tart")
    assert tart is not None
    assert tart.signed_off_by == admin
    shown = await service.shown(db, tart)
    assert shown["picture"]["blink"] is not None
    assert len(shown["parts"]) == 3
    assert await service.live(db, "mushroom-broth") is None


# --- no amounts, anywhere (decision 0124) ----------------------------------------------------


def test_no_column_is_named_for_an_amount() -> None:
    for table in (Dish, Part, Version):
        names = [column.name for column in table.__table__.columns]
        assert [each for each in names if AMOUNTS.search(each)] == []


@pytest.mark.parametrize(
    "body",
    [
        {"ingredients": ["200 g flour"]},
        {"parts": [{"name": "Crust", "job": "Crisp", "picture": None, "amount": "200 g"}]},
        {"versions": [{"name": "Small", "change": "Less", "ratio": "1:2"}]},
        {"method": "Bake it."},
    ],
)
def test_a_save_that_brings_an_amount_is_refused(body: dict[str, object]) -> None:
    with pytest.raises(ValidationError, match="extra_forbidden"):
        DishChange.model_validate({"version": 1, **body})

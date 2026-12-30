"""A dish's versions, and the trash (kernel.revisions, hook 15, decision 0134;
`dev plans/contracts/revisions.md`). "Version" is said of two things here: an
earlier save of a dish, which this is about, and a version of the dish that
exists, such as the dairy-free one, which is one of its fields.

**An earlier save** holds what the editor saves: the dish's words, its address,
its allergen line, its picture, what's in it, its versions with their ids, its
color and its place on the home page. Who signed it off, and when, is never in
one: a sign-off is given to the words on the page now, not to words of before.
Nor is its place in the order, which is set for all the dishes at once.

**Brought back** onto a dish that's on the site, it's a change to what's showing:
only someone who may sign off can, and it's their sign-off, as their save is. One
that lacks what the site needs, such as an allergen line, is refused there.
A version of the dish that was taken off since comes back with the id it had.
What can't come leaves the dish as it is now there, and is named: a picture the
library or the site's code no longer has, a color or a home page place the site's
code no longer names, an address another dish took, or any other address once
the dish has been on the site, since links to it keep working.

**Out of the trash,** a dish is a draft with its id, its versions with theirs, and
no sign-off. Only a draft is ever deleted.

**Let go,** its photos are free, and other modules hear that it and its versions
are gone.
"""

from __future__ import annotations

import uuid
from collections.abc import Container, Iterable, Mapping, Sequence
from datetime import datetime
from typing import Any, ClassVar

from media import public as media
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from dishes import options, service
from dishes.events import DishDeleted, VersionDeleted
from dishes.models import Dish, Part, Version
from dishes.schemas import MAX_DISHES
from kernel import Problem, clock, events, lifecycle, revisions
from kernel import people as kernel_people

VERSION_TYPE = "dishes.version"


def _when(at: datetime | None) -> str | None:
    return at.isoformat() if at is not None else None


def _at(text: str | None) -> datetime | None:
    return datetime.fromisoformat(text) if text else None


# --- pictures --------------------------------------------------------------------------------


def _held(choice: Mapping[str, Any] | None) -> service.Held:
    """A picture as a version keeps it, as the dish's row does."""
    if choice is None:
        return service.NO_PICTURE
    render, image, blink = (choice[key] for key in ("render", "image_id", "blink_image_id"))
    return (
        render,
        uuid.UUID(image) if image else None,
        uuid.UUID(blink) if blink else None,
    )


def _chosen(values: Mapping[str, Any]) -> list[Mapping[str, Any] | None]:
    """The dish's picture, then each part's."""
    return [values.get("picture"), *(each["picture"] for each in values.get("parts") or [])]


async def _library(
    db: AsyncSession, choices: Iterable[Mapping[str, Any] | None]
) -> dict[uuid.UUID, media.Picture]:
    held = [_held(each) for each in choices]
    wanted = {each for _render, image, blink in held for each in (image, blink) if each}
    return await media.pictures(db, wanted) if wanted else {}


def _still(
    choice: Mapping[str, Any] | None,
    of: str,
    library: Mapping[uuid.UUID, media.Picture],
    had: Container[service.Held] = (),
) -> tuple[Mapping[str, Any] | None, list[str]]:
    """The picture as it can come now, and the words for what can't of it. One
    the dish has today (`had`) comes as it is, whether it's still there or not."""
    held = _held(choice)
    render, image, blink = held
    if held == service.NO_PICTURE or held in had:
        return choice, []
    if render is not None:
        there = options.given().render(render) is not None
        return (choice, []) if there else (None, [f"the picture of {of}"])
    if image is None or image not in library:
        return None, [f"the picture of {of}"]
    if blink is None:
        return choice, []
    first, second = library[image], library.get(blink)
    if second is None or (first.width, first.height) != (second.width, second.height):
        return service.choice_of((None, image, None)), [f"the blink picture of {of}"]
    return choice, []


def _parts(
    parts: Sequence[Mapping[str, Any]],
    library: Mapping[uuid.UUID, media.Picture],
    had: Container[service.Held] = (),
) -> tuple[list[dict[str, Any]], list[str]]:
    """The parts with the pictures that can come, and the words for those that can't."""
    kept, left = [], []
    for each in parts:
        picture, gone = _still(each["picture"], each["name"], library, had)
        kept.append({**each, "picture": picture})
        left += gone
    return kept, left


# --- a dish ----------------------------------------------------------------------------------


class Dishes(revisions.Source):
    type = service.CONTENT_TYPE
    label = "Dish"
    edit = service.MANAGE
    delete = service.MANAGE
    link = "/admin/dishes/{id}"
    #: As the editor's fields read (`web/editing.ts`).
    labels: ClassVar[Mapping[str, str]] = {
        "name": "Name",
        "slug": "Address",
        "tagline": "Tagline",
        "summary": "Summary",
        "allergens": "Allergens",
        "parts": "What's in it",
        "versions": "Versions",
        "picture": "Picture",
        "color": "Color",
        "home": "On the home page",
    }

    async def fields(self, db: AsyncSession, id: uuid.UUID) -> revisions.Fields | None:
        dish = await db.get(Dish, id)
        if dish is None:
            return None
        parts = (await service.parts_of(db, [id]))[id]
        versions = (await service.versions_of(db, [id]))[id]
        return revisions.Fields(
            title=dish.name,
            live=dish.status == lifecycle.PUBLISHED,
            values={
                "name": dish.name,
                "slug": dish.slug,
                "tagline": dish.tagline,
                "summary": dish.summary,
                "allergens": dish.allergens,
                "parts": [
                    {
                        "name": part.name,
                        "job": part.job,
                        "picture": service.choice_of(service.held_of(part)),
                    }
                    for part in parts
                ],
                "versions": [
                    {"id": str(each.id), "name": each.name, "change": each.change}
                    for each in versions
                ],
                "picture": service.choice_of(service.held_of(dish)),
                "color": dish.color,
                "home": dish.home,
            },
            aside={
                "version": dish.version,
                "position": dish.position,
                "created_at": _when(dish.created_at),
                "published_at": _when(dish.published_at),
            },
            holds=tuple((VERSION_TYPE, each.id) for each in versions),
            saved_at=dish.updated_at,
        )

    async def words(self, db: AsyncSession, values: Mapping[str, Any]) -> Mapping[str, str]:
        site, found = options.given(), dict[str, str]()
        if values.get("slug"):
            found["slug"] = f"{service.PREFIX}{values['slug']}"
        held = [_held(each) for each in _chosen(values)]
        images = {each for _render, image, blink in held for each in (image, blink) if each}
        names = await media.names(db, images)

        def picture(choice: Mapping[str, Any]) -> str:
            render, image, blink = _held(choice)
            if render is not None:
                named = site.render(render)
                return named.label if named else "A deleted picture"
            first = names.get(image, "A deleted picture") if image else "A deleted picture"
            if blink is None:
                return first
            return f"{first}, with a blink: {names.get(blink, 'a deleted picture')}"

        if values.get("picture"):
            found["picture"] = picture(values["picture"])
        if values.get("parts"):
            found["parts"] = "\n".join(
                "".join(
                    [
                        each["name"],
                        f": {each['job']}" if each["job"] else "",
                        f" ({picture(each['picture'])})" if each["picture"] else "",
                    ]
                )
                for each in values["parts"]
            )
        if values.get("versions"):
            found["versions"] = "\n".join(
                f"{each['name']}: {each['change']}" if each["change"] else each["name"]
                for each in values["versions"]
            )
        if values.get("color"):
            color = site.color(values["color"])
            found["color"] = color.label if color else "A color the site no longer has"
        if values.get("home"):
            place = site.place(values["home"])
            found["home"] = place.label if place else "A place the site no longer has"
        return found

    async def put_back(
        self,
        db: AsyncSession,
        id: uuid.UUID,
        values: Mapping[str, Any],
        *,
        version: int,
        by: uuid.UUID,
    ) -> revisions.Restored:
        dish = await service.get(db, id, lock=True)
        parts = (await service.parts_of(db, [id]))[id]
        kept, left = dict(values), []
        if kept["slug"] != dish.slug and (
            dish.published_at is not None or await service.taken_by(db, kept["slug"], id)
        ):
            left.append(f"the address {service.PREFIX}{kept.pop('slug')}")
        site = options.given()
        if kept["color"] not in (None, dish.color) and site.color(kept["color"]) is None:
            left.append("the color")
            del kept["color"]
        if kept["home"] not in (None, dish.home) and site.place(kept["home"]) is None:
            left.append("its place on the home page")
            del kept["home"]
        had = [service.held_of(dish), *(service.held_of(part) for part in parts)]
        library = await _library(db, _chosen(values))
        picture, gone = _still(kept["picture"], "the dish", library, had)
        if picture is None and kept["picture"] is not None:
            del kept["picture"]
        else:
            kept["picture"] = picture
        kept["parts"], unsaid = _parts(kept["parts"], library, had)
        there = {each.id for each in (await service.versions_of(db, [id]))[id]}
        saved = await service.change(
            db,
            id,
            version,
            kept,
            by=by,
            signs=await kernel_people.can(db, by, service.SIGN_OFF),
            again={uuid.UUID(each["id"]) for each in kept["versions"]} - there,
        )
        return revisions.Restored(saved.version, left + gone + unsaid)

    async def make_again(
        self, db: AsyncSession, id: uuid.UUID, fields: revisions.Fields, *, by: uuid.UUID
    ) -> revisions.Restored:
        await service.one_at_a_time(db)  # as an add does, for its address and the count
        if (await db.scalar(select(func.count()).select_from(Dish)) or 0) >= MAX_DISHES:
            raise Problem(
                "dishes.too_many",
                409,
                f"A site holds {MAX_DISHES} dishes at most. Delete one, then restore this one.",
            )
        values, aside, left = fields.values, fields.aside, []
        slug = await service.unique_slug(db, values["slug"])
        if slug != values["slug"]:
            left.append(f"the address {service.PREFIX}{values['slug']}")
        site = options.given()
        color, home = values.get("color"), values.get("home")
        if color is not None and site.color(color) is None:
            left.append("the color")
            color = None
        if home is not None and site.place(home) is None:
            left.append("its place on the home page")
            home = None
        library = await _library(db, _chosen(values))
        picture, gone = _still(values.get("picture"), "the dish", library)
        parts, unsaid = _parts(values.get("parts") or [], library)
        dish = Dish(
            id=id,
            # One more than an editor left open on it holds: its save is asked about, not taken.
            version=aside.get("version", 0) + 1,
            name=values["name"],
            slug=slug,
            tagline=values.get("tagline", ""),
            summary=values.get("summary", ""),
            allergens=values.get("allergens", ""),
            color=color,
            home=home,
            position=aside.get("position", 0),
            published_at=_at(aside.get("published_at")),
            created_at=_at(aside.get("created_at")) or clock.now(),
            updated_at=clock.now(),
        )
        service.hold(dish, _held(picture))
        db.add(dish)
        await db.flush()
        held = [_held(picture), *(_held(each["picture"]) for each in parts)]
        for number, each in enumerate(parts):
            part = Part(dish_id=id, position=number, name=each["name"], job=each["job"])
            service.hold(part, _held(each["picture"]))
            db.add(part)
        for number, each in enumerate(values.get("versions") or []):
            db.add(
                Version(
                    id=uuid.UUID(each["id"]),
                    dish_id=id,
                    position=number,
                    name=each["name"],
                    change=each["change"],
                )
            )
        await db.flush()
        await service.place_images(db, dish, held)
        return revisions.Restored(dish.version, left + gone + unsaid)

    async def let_go(self, db: AsyncSession, id: uuid.UUID, fields: revisions.Fields) -> None:
        await media.release(db, owner=service.owner(id))
        for each in fields.values.get("versions") or []:
            await events.emit(
                db, "dishes.version.deleted", VersionDeleted(id=uuid.UUID(each["id"]))
            )
        await events.emit(db, "dishes.dish.deleted", DishDeleted(id=id))


REVISIONS: tuple[revisions.Source, ...] = (Dishes(),)

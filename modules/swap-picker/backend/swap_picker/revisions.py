"""A picker's versions, and the trash (kernel.revisions, hook 15, decision 0134;
`dev plans/contracts/revisions.md`).

**A version** is what the editor saves: the title, the line under it, and the
choices with their ids, each with its name, picture, color, notes, allergen line
and what it is on the site. When someone last approved a choice against its dish
isn't in it.

**Brought back** onto a picker that's on the site, it's a change to what's
showing: only someone who may put one live can, as with a save. A choice removed
since comes back with the id it had. What can't come leaves the choice as it is
now there, and is named: a picture the library or the site's code no longer has,
a color the site's code no longer names, a dish deleted since.

**An allergen line of before was written for the dish as it was then.** So a
choice that comes back other than it is now counts as not read beside its dish:
on the site it's flagged until someone looks, and a draft is read as it's put
live.

**Out of the trash,** a picker is a draft, back in its place with its id and its
choices with theirs, each still what it was on the site unless that's deleted: a
thing whose module is only off is kept, as in a picker that was never deleted. A
place with a new picker keeps that one: this one waits in the trash. Only a
draft is ever deleted.

**Let go,** its photos are free.
"""

from __future__ import annotations

import uuid
from collections.abc import Container, Mapping, Sequence
from datetime import datetime
from typing import Any, ClassVar

from media import public as media
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import Problem, clock, lifecycle, refs, revisions
from kernel import people as kernel_people
from swap_picker import options, service
from swap_picker.models import Choice, Picker


def _when(at: datetime | None) -> str | None:
    return at.isoformat() if at is not None else None


def _at(text: str | None) -> datetime | None:
    return datetime.fromisoformat(text) if text else None


def _held(picture: Mapping[str, Any] | None) -> service.Held:
    """A picture as a version keeps it, as the choice's row does."""
    if picture is None:
        return service.NO_PICTURE
    render, image, blink = (picture[key] for key in ("render", "image_id", "blink_image_id"))
    return (render, uuid.UUID(image) if image else None, uuid.UUID(blink) if blink else None)


def _thing(about: Mapping[str, str] | None) -> service.Thing | None:
    return (about["type"], uuid.UUID(about["id"])) if about else None


def _kept(choice: Choice) -> dict[str, Any]:
    """A choice as a version keeps it: what the editor saves of it."""
    thing = service.thing_of(choice)
    return {
        "id": str(choice.id),
        "name": choice.name,
        "picture": service.kept_picture(service.held_of(choice)),
        "color": choice.color,
        "notes": [{"heading": each["heading"], "text": each["text"]} for each in choice.notes],
        "allergens": {"heading": choice.allergens_heading, "text": choice.allergens},
        "about": {"type": thing[0], "id": str(thing[1])} if thing else None,
    }


async def _images(
    db: AsyncSession, choices: Sequence[Mapping[str, Any]]
) -> dict[uuid.UUID, media.Picture]:
    held = [_held(each["picture"]) for each in choices]
    wanted = {each for _render, image, blink in held for each in (image, blink) if each}
    return await media.pictures(db, wanted) if wanted else {}


def _still(
    picture: Mapping[str, Any] | None, library: Mapping[uuid.UUID, media.Picture]
) -> tuple[Mapping[str, Any] | None, str]:
    """The picture as it can come now, and the word for what can't of it, if anything."""
    render, image, blink = held = _held(picture)
    if held == service.NO_PICTURE:
        return None, ""
    if render is not None:
        there = options.given().render(render) is not None
        return (picture, "") if there else (None, "picture")
    if image is None or image not in library:
        return None, "picture"
    if blink is None:
        return picture, ""
    first, second = library[image], library.get(blink)
    if second is None or (first.width, first.height) != (second.width, second.height):
        return service.kept_picture((None, image, None)), "blink picture"
    return picture, ""


async def _as_they_can(
    db: AsyncSession,
    choices: Sequence[Mapping[str, Any]],
    today: Sequence[Mapping[str, Any]] | None,
) -> tuple[list[dict[str, Any]], list[str]]:
    """The choices as they can come now, and the words for what can't. What a
    choice of `today`'s has is kept as it is, there or not, and where something
    can't come, the same choice's of today stands in for it. None for a picker
    out of the trash, whose choices keep a thing whose module is only off."""
    deleted, today = today is None, today or ()
    library = await _images(db, choices)
    things = {thing for each in choices if (thing := _thing(each["about"])) is not None}
    found = await service.things_of(db, things)
    now = {each["id"]: each for each in today}
    pictures: Container[service.Held] = [_held(each["picture"]) for each in today]
    colors = [None, *(each["color"] for each in today)]
    linked = [None, *(_thing(each["about"]) for each in today)]
    out, left = [], list[str]()
    for each in choices:
        mine = now.get(each["id"], {})
        kept = dict(each)
        if _held(each["picture"]) not in pictures:
            kept["picture"], gone = _still(each["picture"], library)
            if gone:
                left.append(f"the {gone} of {each['name']}")
                kept["picture"] = kept["picture"] or mine.get("picture")
        if each["color"] not in colors and options.given().color(each["color"]) is None:
            left.append(f"the color of {each['name']}")
            kept["color"] = mine.get("color")
        thing = _thing(each["about"])
        there = thing is None or thing in linked or isinstance(found[thing], refs.Ref)
        if not there and not (deleted and thing and found[thing] is service.OFF):
            left.append(f"what {each['name']} is on this site")
            kept["about"] = mine.get("about")
        out.append(kept)
    return out, left


def _taken(place: str) -> Problem:
    return Problem(
        "swap-picker.place_taken",
        409,
        f"{service.name_of(place)} has another picker now. "
        "Delete that one, then restore this one.",
    )


class Pickers(revisions.Source):
    type = service.CONTENT_TYPE
    label = "Swap picker"
    edit = service.MANAGE
    delete = service.MANAGE
    #: Its page finds it by its id, and goes on to its place's address.
    link = f"{service.ADMIN}/{{id}}"
    #: As the editor's fields read (`web/editing.ts`).
    labels: ClassVar[Mapping[str, str]] = {
        "title": "Title",
        "lead": "Line under it",
        "choices": "Choices",
    }

    async def fields(self, db: AsyncSession, id: uuid.UUID) -> revisions.Fields | None:
        picker = await db.get(Picker, id)
        if picker is None:
            return None
        choices = (await service.choices_of(db, [id]))[id]
        return revisions.Fields(
            # Its place's, as the admin calls it: a title may be blank, and says less.
            title=service.name_of(picker.place),
            live=picker.status == lifecycle.PUBLISHED,
            values={
                "title": picker.title,
                "lead": picker.lead,
                "choices": [_kept(each) for each in choices],
            },
            aside={
                "place": picker.place,
                "version": picker.version,
                "created_at": _when(picker.created_at),
                "published_at": _when(picker.published_at),
            },
            saved_at=picker.updated_at,
        )

    async def words(self, db: AsyncSession, values: Mapping[str, Any]) -> Mapping[str, str]:
        choices = values.get("choices") or []
        if not choices:
            return {}
        site = options.given()
        held = [_held(each["picture"]) for each in choices]
        images = {each for _render, image, blink in held for each in (image, blink) if each}
        names = await media.names(db, images)
        things = {thing for each in choices if (thing := _thing(each["about"])) is not None}
        found = await service.things_of(db, things)

        def picture(kept: service.Held) -> str:
            render, image, blink = kept
            if render is not None:
                named = site.render(render)
                return named.label if named else "a deleted picture"
            first = names.get(image, "a deleted picture") if image else "a deleted picture"
            if blink is None:
                return first
            return f"{first}, with a blink: {names.get(blink, 'a deleted picture')}"

        def thing_words(thing: service.Thing) -> str:
            there = found[thing]
            if isinstance(there, refs.Ref):
                return there.title
            return "something deleted" if there is None else "something from a feature that's off"

        said = []
        for each in choices:
            lines = [each["name"]]
            if each["picture"]:
                lines.append(f"Picture: {picture(_held(each['picture']))}")
            if each["color"]:
                color = site.color(each["color"])
                lines.append(f"Color: {color.label if color else 'one the site no longer has'}")
            for note in each["notes"]:
                lines.append(f"{note['heading'] or 'Note'}: {note['text']}")
            allergens = each["allergens"]
            if allergens["text"]:
                lines.append(f"{allergens['heading'] or 'Allergens'}: {allergens['text']}")
            thing = _thing(each["about"])
            if thing is not None:
                lines.append(f"On this site: {thing_words(thing)}")
            said.append("\n".join(lines))
        return {"choices": "\n\n".join(said)}

    async def put_back(
        self,
        db: AsyncSession,
        id: uuid.UUID,
        values: Mapping[str, Any],
        *,
        version: int,
        by: uuid.UUID,
    ) -> revisions.Restored:
        picker = await db.get(Picker, id)
        if picker is None:
            raise Problem("swap-picker.picker_not_found", 404, "There's no such picker.")
        picker = await service.get(db, picker.place)  # held until this ends
        had = {str(each.id): each for each in (await service.choices_of(db, [id]))[id]}
        today = {key: _kept(each) for key, each in had.items()}
        choices, left = await _as_they_can(db, values["choices"], list(today.values()))
        for each in choices:
            if each["about"] is not None:
                same = each == today.get(each["id"])
                # Read beside its dish only as it stands: any other line has to be looked at.
                each["about"] = {
                    **each["about"],
                    "seen": _when(had[each["id"]].about_seen) if same else None,
                }
        saved = await service.save(
            db,
            picker.place,
            {**values, "choices": choices, "version": version},
            by=by,
            publishes=await kernel_people.can(db, by, service.PUBLISH),
            again={uuid.UUID(each["id"]) for each in choices if each["id"] not in had},
        )
        return revisions.Restored(saved.version, left)

    async def make_again(
        self, db: AsyncSession, id: uuid.UUID, fields: revisions.Fields, *, by: uuid.UUID
    ) -> revisions.Restored:
        values, aside = fields.values, fields.aside
        place = aside["place"]
        if await service.at(db, place) is not None:
            raise _taken(place)
        choices, left = await _as_they_can(db, values.get("choices") or [], None)
        picker = Picker(
            id=id,
            place=place,
            # One more than an editor left open on it holds: its save is asked about, not taken.
            version=aside.get("version", 0) + 1,
            title=values.get("title", ""),
            lead=values.get("lead", ""),
            published_at=_at(aside.get("published_at")),
            created_at=_at(aside.get("created_at")) or clock.now(),
            updated_at=clock.now(),
        )
        try:
            async with db.begin_nested():
                db.add(picker)
                await db.flush()
        except IntegrityError as error:
            if service.PLACE_CONSTRAINT not in str(error.orig):
                raise
            raise _taken(place) from None  # someone's first save got there meanwhile
        rows = []
        for number, each in enumerate(choices):
            render, image, blink = _held(each["picture"])
            thing = _thing(each["about"])
            rows.append(
                Choice(
                    id=uuid.UUID(each["id"]),
                    picker_id=id,
                    position=number,
                    name=each["name"],
                    render=render,
                    image_id=image,
                    blink_image_id=blink,
                    color=each["color"],
                    notes=[dict(note) for note in each["notes"]],
                    allergens_heading=each["allergens"]["heading"],
                    allergens=each["allergens"]["text"],
                    about_type=thing[0] if thing else None,
                    about_id=thing[1] if thing else None,
                )
            )
        db.add_all(rows)
        await db.flush()
        await service.place_images(db, picker, rows)
        return revisions.Restored(picker.version, left)

    async def let_go(self, db: AsyncSession, id: uuid.UUID, fields: revisions.Fields) -> None:
        await media.release(db, owner=service.owner(id))


REVISIONS: tuple[revisions.Source, ...] = (Pickers(),)

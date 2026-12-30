"""swap-picker's logic (`dev plans/contracts/swap-picker.md` §2): save, publish,
take down and delete the picker of a place the site's code names; read a live
one; list them all.

**Every allergen line is a person's.** Nothing here adds two together, takes
one away or guesses, and a picker with a blank one doesn't go live. Where a
choice is a dish's version, the dish's own line (`refs.Ref.caution`) is
answered beside the choice's, and neither is compared with the other.

**When that dish changes later,** the live picker is flagged and stays up:
taking it down is a person's call. A choice's `about_seen` is the thing's
`changed` as it stood on the screen of whoever last approved the picker, so a
change made while they were reading flags it again.

**Putting one live, and changing one that is, take `PUBLISH`.** Either
permission takes one down.

**A choice keeps its id** from save to save, and its pictures are renders the
site's code names (`options`) or media's images, answered in `dishes`' shape.

**Every save of a picker is kept** (`revisions.py`, the kernel's hook 15), and a
deleted one waits in the trash for 30 days: its photos stay in use until then.
"""

from __future__ import annotations

import uuid
from collections.abc import Collection, Iterable, Mapping, Sequence
from datetime import datetime
from typing import Any

from media import public as media
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import Problem, audit, clock, lifecycle, refs, revisions
from swap_picker import options
from swap_picker.models import MIN_CHOICES, Choice, Picker

CONTENT_TYPE = "swap-picker.picker"
MANAGE = "swap-picker.picker.manage"
PUBLISH = "swap-picker.picker.publish"
ADMIN = "/admin/swap-picker"
#: The place's own unique constraint: two first saves at once.
PLACE_CONSTRAINT = "uq_swap_picker_picker_place"

#: What a picture keeps: a render's key, an image and its second frame.
Held = tuple[str | None, uuid.UUID | None, uuid.UUID | None]
NO_PICTURE: Held = (None, None, None)

#: A thing, as a choice keeps it.
Thing = tuple[str, uuid.UUID]


class Off:
    """What a thing is while no module on gives its type."""


OFF = Off()
Found = refs.Ref | Off | None


def invalid(field: str, code: str, message: str) -> Problem:
    return Problem(code, 422, message, errors={field: [message]})


def uuid_of(value: str, field: str) -> uuid.UUID:
    try:
        return uuid.UUID(value)
    except ValueError:
        raise invalid(field, "kernel.invalid_request", "That isn't an id.") from None


def _not_found() -> Problem:
    return Problem("swap-picker.picker_not_found", 404, "There's no such picker.")


def link(place: str) -> str:
    """The picker's editor."""
    return f"{ADMIN}/{place}"


def owner(picker_id: uuid.UUID) -> str:
    """The picker as the media library names a place an image is used."""
    return f"{CONTENT_TYPE}:{picker_id}"


def name_of(place: str) -> str:
    """A place's key in words: "home-swap" is "Home swap"."""
    return place.replace("-", " ").capitalize()


async def at(db: AsyncSession, place: str, *, lock: bool = False) -> Picker | None:
    """The place's picker as it is now, or None while it has none."""
    statement = select(Picker).where(Picker.place == place)
    if lock:
        statement = statement.with_for_update().execution_options(populate_existing=True)
    found: Picker | None = await db.scalar(statement)
    return found


async def get(db: AsyncSession, place: str) -> Picker:
    """The place's picker, held until this transaction ends, or 404."""
    found = await at(db, place, lock=True)
    if found is None:
        raise _not_found()
    return found


async def choices_of(db: AsyncSession, ids: Sequence[uuid.UUID]) -> dict[uuid.UUID, list[Choice]]:
    found: dict[uuid.UUID, list[Choice]] = {each: [] for each in ids}
    if ids:
        for choice in await db.scalars(
            select(Choice)
            .where(Choice.picker_id.in_(ids))
            .order_by(Choice.picker_id, Choice.position)
        ):
            found[choice.picker_id].append(choice)
    return found


# --- pictures (dishes') ----------------------------------------------------------------------


def held_of(choice: Choice) -> Held:
    return (choice.render, choice.image_id, choice.blink_image_id)


def _images(held: Iterable[Held]) -> list[uuid.UUID]:
    """The library's images among them, each once, in order."""
    return list(
        dict.fromkeys(
            each for _render, image, blink in held for each in (image, blink) if each is not None
        )
    )


def _rendered(render: options.Render) -> dict[str, Any]:
    size = {"srcset": "", "width": render.width, "height": render.height}
    return {
        "kind": "render",
        "id": render.key,
        "url": render.src,
        **size,
        "alt": render.alt,
        "decorative": render.alt == "",
        "blink": {"url": render.blink, **size} if render.blink is not None else None,
    }


def _photographed(picture: media.Picture, blink: media.Picture | None) -> dict[str, Any]:
    def frame(each: media.Picture) -> dict[str, Any]:
        return {
            "url": each.url,
            "srcset": each.srcset,
            "width": each.width,
            "height": each.height,
        }

    return {
        "kind": "photo",
        "id": str(picture.id),
        **frame(picture),
        "alt": picture.alt,
        "decorative": picture.decorative,
        "blink": frame(blink) if blink is not None else None,
    }


def picture_of(held: Held, library: Mapping[uuid.UUID, media.Picture]) -> dict[str, Any] | None:
    """A render or a photo in the one shape a page draws, or None when it has
    none, or the site's code or the library no longer has it."""
    render, image, blink = held
    if render is not None:
        found = options.given().render(render)
        return None if found is None else _rendered(found)
    if image is None or image not in library:
        return None
    return _photographed(library[image], library.get(blink) if blink is not None else None)


async def _library(db: AsyncSession, choices: Iterable[Choice]) -> dict[uuid.UUID, media.Picture]:
    return await media.pictures(db, _images(held_of(each) for each in choices))


async def _checked_picture(
    db: AsyncSession, sent: Mapping[str, Any] | None, field: str, had: Sequence[Held]
) -> Held:
    """The picture `sent` as it's kept, or 422. One the picker has already
    (`had`) isn't judged again, so a render the site's code has dropped, or an
    image the library lost, doesn't hold up a save that doesn't touch it."""
    if sent is None:
        return NO_PICTURE
    render: str | None = sent.get("render")
    image = uuid_of(sent["image_id"], field) if sent.get("image_id") else None
    blink = uuid_of(sent["blink_image_id"], field) if sent.get("blink_image_id") else None
    held: Held = (render, image, blink)
    if held in had:
        return held
    if render is not None:
        if options.given().render(render) is None:
            raise invalid(field, "swap-picker.unknown_render", "The site has no such picture.")
        return held
    found = await media.pictures(db, _images([held]))
    if any(each not in found for each in _images([held])):
        raise invalid(field, "swap-picker.image_not_found", "The media library has no such image.")
    if image is not None and blink is not None:
        first, second = found[image], found[blink]
        if (first.width, first.height) != (second.width, second.height):
            raise invalid(
                field,
                "swap-picker.blink_size",
                "The second frame has to be exactly the picture's size: "
                f"{first.width} by {first.height}.",
            )
    return held


# --- what a choice is ------------------------------------------------------------------------


async def things(
    db: AsyncSession, kind: str | None, q: str | None, cursor: str | None
) -> dict[str, Any]:
    """The types a choice may be, every one the modules on offer, and a page of
    `kind`'s things, each with what to keep in sight beside it."""
    offered = await refs.types(db)
    listed = [{"type": each, "label": label} for each, label in offered.items()]
    if kind is None:
        return {"types": listed, "items": [], "next_cursor": None}
    try:
        page = await refs.pick(db, kind, q, cursor=cursor)
    except refs.UnknownType:
        raise invalid(
            "type", "swap-picker.about_not_found", "Nothing on the site offers that."
        ) from None
    except ValueError:
        raise invalid("cursor", "kernel.invalid_request", "Not a page of these things.") from None
    return {
        "types": listed,
        "items": [
            {
                "type": kind,
                "id": str(ref.id),
                "title": ref.title,
                "line": ref.line,
                "live": ref.live,
                "caution": ref.caution,
                "changed": _when(ref.changed),
            }
            for ref in page["items"]
        ],
        "next_cursor": page["next_cursor"],
    }


async def things_of(db: AsyncSession, wanted: Iterable[Thing]) -> dict[Thing, Found]:
    """The things named, one read a type: each one's Ref, OFF while no module
    on gives its type, or None once it's gone (nutrition-facts')."""
    by_kind: dict[str, list[uuid.UUID]] = {}
    for kind, ident in dict.fromkeys(wanted):
        by_kind.setdefault(kind, []).append(ident)
    out: dict[Thing, Found] = {}
    for kind, ids in by_kind.items():
        for start in range(0, len(ids), refs.MAX_IDS):
            some = ids[start : start + refs.MAX_IDS]
            try:
                found = await refs.find(db, kind, some)
            except refs.UnknownType:
                out.update({(kind, each): OFF for each in some})
                continue
            out.update({(kind, each): found.get(each) for each in some})
    return out


def thing_of(choice: Choice) -> Thing | None:
    if choice.about_type is None or choice.about_id is None:
        return None
    return choice.about_type, choice.about_id


async def _abouts(db: AsyncSession, choices: Iterable[Choice]) -> dict[Thing, Found]:
    return await things_of(db, [each for each in map(thing_of, choices) if each is not None])


def _when(at: datetime | None) -> str | None:
    return at.isoformat() if at is not None else None


def _changed_since(picker: Picker, choice: Choice, found: Mapping[Thing, Found]) -> bool:
    """Whether a live picker's choice is something that isn't as it was when
    someone last approved it."""
    thing = thing_of(choice)
    now = found.get(thing) if thing is not None else None
    return (
        picker.status == lifecycle.PUBLISHED
        and isinstance(now, refs.Ref)
        and now.changed is not None
        and now.changed != choice.about_seen
    )


def _about(picker: Picker, choice: Choice, found: Mapping[Thing, Found]) -> dict[str, Any] | None:
    thing = thing_of(choice)
    if thing is None:
        return None
    now = found.get(thing)
    ref = now if isinstance(now, refs.Ref) else None
    if ref is not None:
        state = "live" if ref.live else "hidden"
    else:
        state = "hidden" if isinstance(now, Off) else "gone"
    return {
        "type": thing[0],
        "id": str(thing[1]),
        "title": ref.title if ref else None,
        "line": ref.line if ref else "",
        "state": state,
        "path": ref.path if ref and ref.live else None,
        "caution": ref.caution if ref else None,
        "changed": _when(ref.changed) if ref else None,
        "changed_since": _changed_since(picker, choice, found),
    }


# --- what the site shows ---------------------------------------------------------------------


def _said(choice: Choice) -> dict[str, Any]:
    return {
        "notes": [{"heading": each["heading"], "text": each["text"]} for each in choice.notes],
        "allergens": {"heading": choice.allergens_heading, "text": choice.allergens},
    }


async def live(db: AsyncSession, place: str) -> dict[str, Any] | None:
    """The place's picker as the site shows it, or None: a draft, or a place
    the site's code doesn't name."""
    if options.given().place(place) is None:
        return None
    picker = await db.scalar(select(Picker).where(Picker.place == place, lifecycle.visible(Picker)))
    if picker is None:
        return None
    choices = (await choices_of(db, [picker.id]))[picker.id]
    library = await _library(db, choices)
    abouts = await _abouts(db, choices)
    site = options.given()
    shown = []
    for choice in choices:
        about = _about(picker, choice, abouts)
        shown.append(
            {
                "id": str(choice.id),
                "name": choice.name,
                "picture": picture_of(held_of(choice), library),
                # A key the site's code no longer names is none: its pages have nothing for it.
                "color": choice.color if site.color(choice.color) else None,
                **_said(choice),
                "about": (
                    {key: about[key] for key in ("type", "id", "title", "path")}
                    if about is not None and about["state"] == "live"
                    else None
                ),
            }
        )
    return {"place": place, "title": picker.title, "lead": picker.lead, "choices": shown}


# --- the admin's reads -----------------------------------------------------------------------


def _missing(
    picker: Picker,
    choices: Sequence[Choice],
    library: Mapping[uuid.UUID, media.Picture] | None,
) -> list[dict[str, Any]]:
    """What the picker needs before it can go live, in the editor's order.
    With no `library`, a picture counts though it's gone from the site."""
    lacks: list[dict[str, Any]] = []
    if not picker.title:
        lacks.append({"choice": None, "what": "title"})
    if len(choices) < MIN_CHOICES:
        lacks.append({"choice": None, "what": "choices"})
    for choice in choices:
        held = held_of(choice)
        there = held != NO_PICTURE if library is None else picture_of(held, library) is not None
        if not there:
            lacks.append({"choice": str(choice.id), "what": "picture"})
        if not choice.allergens:
            lacks.append({"choice": str(choice.id), "what": "allergens"})
    return lacks


def kept_picture(held: Held) -> dict[str, Any] | None:
    """A picture as the editor sends it back."""
    if held == NO_PICTURE:
        return None
    render, image, blink = held
    return {
        "render": render,
        "image_id": str(image) if image else None,
        "blink_image_id": str(blink) if blink else None,
    }


async def _full(db: AsyncSession, pickers: Sequence[Picker]) -> list[dict[str, Any]]:
    """Pickers as their editor shows them, in the order given."""
    by_picker = await choices_of(db, [each.id for each in pickers])
    every_choice = [choice for each in by_picker.values() for choice in each]
    library = await _library(db, every_choice)
    abouts = await _abouts(db, every_choice)
    return [
        {
            "id": str(picker.id),
            "place": picker.place,
            "title": picker.title,
            "lead": picker.lead,
            "choices": [
                {
                    "id": str(choice.id),
                    "name": choice.name,
                    "picture": picture_of(held_of(choice), library),
                    "held": kept_picture(held_of(choice)),
                    "color": choice.color,
                    **_said(choice),
                    "about": _about(picker, choice, abouts),
                }
                for choice in by_picker[picker.id]
            ],
            "status": picker.status,
            "missing": _missing(picker, by_picker[picker.id], library),
            "needs_look": any(
                _changed_since(picker, choice, abouts) for choice in by_picker[picker.id]
            ),
            "version": picker.version,
            "updated_at": picker.updated_at.isoformat(),
        }
        for picker in pickers
    ]


async def one(db: AsyncSession, picker: Picker) -> dict[str, Any]:
    (found,) = await _full(db, [picker])
    return found


async def every(db: AsyncSession) -> dict[str, Any]:
    """Every place the site's code names, in its order, with its picker or
    none; then the pickers whose place it no longer names, to take down and
    delete; and the renders and colours a choice may have."""
    site = options.given()
    pickers = list(await db.scalars(select(Picker).order_by(Picker.place)))
    shown = {each["place"]: each for each in await _full(db, pickers)}
    places = [
        {
            "place": each.key,
            "name": name_of(each.key),
            "where": each.where,
            "picker": shown.pop(each.key, None),
        }
        for each in site.places
    ]
    places += [
        {"place": key, "name": name_of(key), "where": None, "picker": picker}
        for key, picker in shown.items()
    ]
    return {
        "places": places,
        "renders": [
            {"key": each.key, "label": each.label, "picture": _rendered(each)}
            for each in site.renders
        ],
        "colors": [
            {"key": each.key, "label": each.label, "swatch": each.swatch} for each in site.colors
        ],
    }


async def to_look_at(db: AsyncSession) -> int:
    """The live pickers with a choice whose thing has changed since they were approved."""
    pickers = list(await db.scalars(select(Picker).where(lifecycle.visible(Picker))))
    by_picker = await choices_of(db, [each.id for each in pickers])
    abouts = await _abouts(db, [choice for each in by_picker.values() for choice in each])
    return sum(
        any(_changed_since(picker, choice, abouts) for choice in by_picker[picker.id])
        for picker in pickers
    )


# --- changing --------------------------------------------------------------------------------


def _changed(now: dict[str, Any] | None) -> Problem:
    said = (
        "Someone deleted this picker since you opened it."
        if now is None
        else "Someone saved this picker since you opened it. Here is how it reads now."
    )
    return Problem("swap-picker.changed", 409, said, extra={"picker": now})


async def _stale(db: AsyncSession, picker: Picker, version: int) -> None:
    if version != picker.version:
        raise _changed(await one(db, picker))


def _named(place: str) -> None:
    if options.given().place(place) is None:
        raise Problem(
            "swap-picker.unknown_place", 422, "The site has no place of that name for a picker."
        )


def _not_ready(lacks: Sequence[Mapping[str, Any]], choices: Sequence[Choice]) -> Problem:
    said = {
        "title": "Give it a title.",
        "choices": f"Give it at least {MIN_CHOICES} choices.",
        "picture": "Choose a picture that's on the site.",
        "allergens": "Write the allergen line, even when there's nothing to warn about.",
    }
    numbers = {str(choice.id): number for number, choice in enumerate(choices)}
    return Problem(
        "swap-picker.not_ready",
        422,
        f"A picker on the site needs a title and at least {MIN_CHOICES} choices, "
        "each with a picture and an allergen line.",
        errors={
            (
                each["what"]
                if each["choice"] is None
                else f"choices.{numbers[each['choice']]}.{each['what']}"
            ): [said[each["what"]]]
            for each in lacks
        },
    )


def _seen(text: str | None, field: str) -> datetime | None:
    if text is None:
        return None
    try:
        at = datetime.fromisoformat(text)
    except ValueError:
        at = None
    if at is None or at.utcoffset() is None:
        raise invalid(field, "kernel.invalid_request", "A time with its zone, as it was read.")
    return at


def _color(value: str | None, field: str, had: Iterable[str | None]) -> str | None:
    """A colour's key the site's code names, one the picker has already, or none."""
    if value is not None and value not in had and options.given().color(value) is None:
        raise invalid(field, "swap-picker.unknown_color", "The site has no such color.")
    return value


async def _checked(
    db: AsyncSession,
    sent: Sequence[Mapping[str, Any]],
    had: Sequence[Choice],
    again: Collection[uuid.UUID],
) -> list[tuple[uuid.UUID | None, dict[str, Any]]]:
    """The choices sent, each as its row keeps it, with the id of the one it
    changes or had (`again`), or None for a new one; 422 for what the site
    doesn't have."""
    mine = {each.id for each in had} | set(again)
    pictures = [held_of(each) for each in had]
    colors = [each.color for each in had]
    linked = {thing_of(each) for each in had}
    out: list[tuple[uuid.UUID | None, dict[str, Any]]] = []
    new: dict[Thing, str] = {}
    for number, each in enumerate(sent):
        field = f"choices.{number}"
        ident = uuid_of(each["id"], field) if each.get("id") else None
        about = each.get("about")
        thing = (about["type"], uuid_of(about["id"], f"{field}.about")) if about else None
        if thing is not None and thing not in linked:
            new.setdefault(thing, f"{field}.about")
        render, image, blink = await _checked_picture(
            db, each.get("picture"), f"{field}.picture", pictures
        )
        out.append(
            (
                ident,
                {
                    "position": number,
                    "name": each["name"],
                    "render": render,
                    "image_id": image,
                    "blink_image_id": blink,
                    "color": _color(each.get("color"), f"{field}.color", colors),
                    "notes": [dict(note) for note in each["notes"]],
                    "allergens_heading": each["allergens"]["heading"],
                    "allergens": each["allergens"]["text"],
                    "about_type": thing[0] if thing else None,
                    "about_id": thing[1] if thing else None,
                    "about_seen": _seen(about["seen"], f"{field}.about") if about else None,
                },
            )
        )
    named = [ident for ident, _row in out if ident is not None]
    if len(set(named)) != len(named) or not set(named) <= mine:
        raise invalid(
            "choices",
            "swap-picker.unknown_choice",
            "A choice is one this picker has, named once, or a new one without an id.",
        )
    found = await things_of(db, new)
    for thing, field in new.items():
        if not isinstance(found[thing], refs.Ref):
            raise invalid(field, "swap-picker.about_not_found", "That isn't there any more.")
    return out


async def _keep(
    db: AsyncSession,
    picker: Picker,
    rows: Sequence[tuple[uuid.UUID | None, dict[str, Any]]],
    had: Sequence[Choice],
) -> list[Choice]:
    """The picker's choices, each row that stays changed in place, its id kept."""
    mine = {each.id: each for each in had}
    kept = {ident for ident, _row in rows if ident is not None}
    for gone in had:
        if gone.id not in kept:
            await db.delete(gone)
    now = []
    for ident, row in rows:
        choice = mine.get(ident) if ident is not None else None
        if choice is None:  # a new one, or one removed that comes back with its id
            choice = Choice(id=ident or uuid.uuid4(), picker_id=picker.id, **row)
            db.add(choice)
        else:
            for name, value in row.items():
                setattr(choice, name, value)
        now.append(choice)
    return now


async def place_images(db: AsyncSession, picker: Picker, choices: Sequence[Choice]) -> None:
    """Each image recorded as the picker's use, and every other one it placed let go."""
    images = _images(held_of(each) for each in choices)
    for image in images:
        await media.use(
            db,
            image,
            owner=owner(picker.id),
            label=picker.title or name_of(picker.place),
            link=link(picker.place),
        )
    await media.release(db, owner=owner(picker.id), keep=images)


async def save(
    db: AsyncSession,
    place: str,
    body: Mapping[str, Any],
    *,
    by: uuid.UUID,
    publishes: bool,
    again: Collection[uuid.UUID] = (),
) -> Picker:
    """Saves the whole picker, made at its first save. 409 `swap-picker.changed`
    on a stale `version`, with the picker now. A live one changes on the site
    at once, only for someone who may put one live, and their save approves it
    again: each thing's `seen` is what was on their screen. `again` names the
    choices removed before that an earlier save of the picker brings back, each
    with the id it had."""
    _named(place)
    picker = await at(db, place, lock=True)
    version = body["version"]
    if picker is None:
        if version != 0:
            raise _changed(None)
        picker = await _first(db, place)
        had: list[Choice] = []
    else:
        await _stale(db, picker, version)
        await revisions.before(db, CONTENT_TYPE, picker.id)
        had = (await choices_of(db, [picker.id]))[picker.id]
    is_live = picker.status == lifecycle.PUBLISHED
    if is_live and not publishes:
        raise Problem(
            "swap-picker.needs_publish",
            403,
            "This picker is on the site. Take it down to change it, "
            "or ask someone who may put one live.",
        )
    rows = await _checked(db, body["choices"], had, again)
    picker.title, picker.lead = body["title"], body["lead"]
    choices = await _keep(db, picker, rows, had)
    if is_live:
        # A picture that's gone since doesn't hold up a corrected allergen line:
        # one this save chose was checked above.
        lacks = _missing(picker, choices, None)
        if lacks:
            raise _not_ready(lacks, choices)
    if version != 0:
        picker.version += 1
    picker.updated_at = clock.now()
    await db.flush()
    await place_images(db, picker, choices)
    await revisions.keep(db, CONTENT_TYPE, picker.id, by=by)
    audit.record(
        db,
        "swap-picker.picker.created" if version == 0 else "swap-picker.picker.changed",
        actor=by,
        target=(CONTENT_TYPE, picker.id),
        details={"place": place, "live": is_live},
    )
    return picker


async def _first(db: AsyncSession, place: str) -> Picker:
    """An empty picker for `place`; 409 when someone's first save got there meanwhile."""
    now = clock.now()
    picker = Picker(
        id=uuid.uuid4(), place=place, version=1, title="", lead="", created_at=now, updated_at=now
    )
    try:
        async with db.begin_nested():
            db.add(picker)
            await db.flush()
    except IntegrityError as error:
        if PLACE_CONSTRAINT not in str(error.orig):
            raise
        theirs = await at(db, place)
        raise _changed(await one(db, theirs) if theirs is not None else None) from None
    return picker


def _approve(choices: Sequence[Choice], seen: Mapping[str, str | None]) -> None:
    """Each choice's thing as it was on its approver's screen."""
    mine = {str(each.id) for each in choices}
    if not set(seen) <= mine:
        raise invalid("seen", "swap-picker.unknown_choice", "This picker has no such choice.")
    for each in choices:
        if thing_of(each) is not None:
            each.about_seen = _seen(seen.get(str(each.id)), "seen")


async def publish(
    db: AsyncSession,
    place: str,
    version: int,
    seen: Mapping[str, str | None],
    *,
    by: uuid.UUID,
) -> Picker:
    """The picker as its approver read it, on the site from now. One that's
    live already is left as it is, so a second tap changes nothing. 409 when a
    draft was saved, or taken down, since it was read, and 422
    `swap-picker.not_ready` while it lacks something. It moves `version`, so
    whoever read the draft hears that their save would now show on the site."""
    _named(place)
    picker = await get(db, place)
    if picker.status == lifecycle.PUBLISHED:
        return picker
    await _stale(db, picker, version)
    choices = (await choices_of(db, [picker.id]))[picker.id]
    lacks = _missing(picker, choices, await _library(db, choices))
    if lacks:
        raise _not_ready(lacks, choices)
    _approve(choices, seen)
    picker.version += 1
    await lifecycle.publish(db, picker)
    audit.record(db, "swap-picker.picker.published", actor=by, target=(CONTENT_TYPE, picker.id))
    return picker


async def still_right(
    db: AsyncSession,
    place: str,
    version: int,
    seen: Mapping[str, str | None],
    *,
    by: uuid.UUID,
) -> Picker:
    """Someone looked: every choice is right for what it is as it was on their screen."""
    picker = await get(db, place)
    await _stale(db, picker, version)
    if picker.status != lifecycle.PUBLISHED:
        raise Problem("swap-picker.not_live", 409, "This picker isn't on the site.")
    _approve((await choices_of(db, [picker.id]))[picker.id], seen)
    await db.flush()
    audit.record(db, "swap-picker.picker.checked", actor=by, target=(CONTENT_TYPE, picker.id))
    return picker


async def unpublish(db: AsyncSession, place: str, *, by: uuid.UUID) -> Picker:
    """Off the site, a draft again. It moves `version`, so the publish it ends
    can't be sent again and put it back."""
    picker = await get(db, place)
    if picker.status == lifecycle.PUBLISHED:
        picker.version += 1
        await lifecycle.unpublish(db, picker)
        audit.record(
            db, "swap-picker.picker.unpublished", actor=by, target=(CONTENT_TYPE, picker.id)
        )
    return picker


async def remove(db: AsyncSession, place: str, *, by: uuid.UUID) -> None:
    """A draft into the trash (`revisions.py`), its photos in use until it's gone
    for good; 409 `swap-picker.live` for one on the site."""
    picker = await get(db, place)
    if picker.status == lifecycle.PUBLISHED:
        raise Problem("swap-picker.live", 409, "This picker is on the site. Take it down first.")
    ident = picker.id
    await revisions.trash(db, CONTENT_TYPE, ident, by=by)
    await db.delete(picker)
    await db.flush()
    audit.record(
        db,
        "swap-picker.picker.deleted",
        actor=by,
        target=(CONTENT_TYPE, ident),
        details={"place": place},
    )

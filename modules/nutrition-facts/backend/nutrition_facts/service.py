"""nutrition-facts' logic (`dev plans/contracts/nutrition-facts.md` §2): add,
save, publish, take down and delete a panel; read the live ones for some
things; list them all.

**What a panel is for** is another module's thing, `{type, id}`, read through
`kernel.refs` each time: its name is never copied. A panel for a draft or a
deleted thing is answered to nobody. It's no use of the thing
(`refs.Pointer`), so it never holds a delete.

**Visitors get rounded amounts only** (`nutrients`). An amount as typed is
answered to staff alone: a panel exact to a tenth of a gram helps someone work
a recipe back.

**An estimate is the default,** and with a food database among the sources
every value is one, whatever the body says.

**When the thing changes later,** a live panel is flagged (`needs_look`) and
stays up. `about_seen` is the thing's `changed` as it stood on the screen of
whoever last said the numbers are right, so a change made while they were
reading flags it again.

**Putting one live, and changing one that is, take `PUBLISH`.** Either
permission takes one down.

**Every save of a panel is kept** (`revisions.py`, the kernel's hook 15), and a
deleted one waits in the trash for 30 days.
"""

from __future__ import annotations

import uuid
from collections.abc import Container, Iterable, Mapping, Sequence
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import Problem, audit, clock, lifecycle, refs, revisions
from nutrition_facts import options
from nutrition_facts.models import Panel
from nutrition_facts.nutrients import BY_KEY, NUTRIENTS, percent, printed

CONTENT_TYPE = "nutrition-facts.panel"
MANAGE = "nutrition-facts.panel.manage"
PUBLISH = "nutrition-facts.panel.publish"
ADMIN = "/admin/nutrition-facts"
#: The things one public read may ask for.
MAX_ASKED = 20
#: The panels a site may hold: the admin's list reads them all.
MAX_PANELS = 1000
ABOUT_CONSTRAINT = "uq_nutrition_facts_panel_about"

#: A source's kind in words, as a page and the admin say it.
SOURCE_WORDS = {
    "lab": "A lab's analysis",
    "label": "The product's label",
    "database": "A food database",
}

#: A thing, as a panel keeps it.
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


async def get(db: AsyncSession, panel_id: uuid.UUID, *, lock: bool = False) -> Panel:
    statement = select(Panel).where(Panel.id == panel_id)
    found = await db.scalar(statement.with_for_update() if lock else statement)
    if found is None:
        raise Problem("nutrition-facts.panel_not_found", 404, "There's no such panel.")
    return found


# --- what a panel is for ---------------------------------------------------------------------


async def kinds(db: AsyncSession) -> dict[str, str]:
    """The types a panel may be for, by type: its label. The ones the site's
    code names, else every type the modules on offer."""
    offered = await refs.types(db)
    named = options.given().about
    if named is None:
        return dict(offered)
    return {kind: offered[kind] for kind in named if kind in offered}


def _not_allowed(field: str, kind: str) -> Problem:
    return invalid(field, "nutrition-facts.about_not_allowed", f"A panel here can't be for {kind}.")


async def choices(
    db: AsyncSession, kind: str | None, q: str | None, cursor: str | None
) -> dict[str, Any]:
    """The types a panel may be for, and a page of `kind`'s things, each with the panel it has."""
    offered = await kinds(db)
    listed = [{"type": each, "label": label} for each, label in offered.items()]
    if kind is None:
        return {"types": listed, "items": [], "next_cursor": None}
    if kind not in offered:
        raise _not_allowed("type", kind)
    try:
        page = await refs.pick(db, kind, q, cursor=cursor)
    except refs.UnknownType:
        raise _not_allowed("type", kind) from None
    except ValueError:
        raise invalid("cursor", "kernel.invalid_request", "Not a page of these things.") from None
    ids = [ref.id for ref in page["items"]]
    rows = await db.execute(
        select(Panel.about_id, Panel.id).where(Panel.about_type == kind, Panel.about_id.in_(ids))
    )
    have = {row.about_id: row.id for row in rows}
    return {
        "types": listed,
        "items": [
            {
                "type": kind,
                "id": str(ref.id),
                "title": ref.title,
                "line": ref.line,
                "live": ref.live,
                "panel": str(have[ref.id]) if ref.id in have else None,
            }
            for ref in page["items"]
        ],
        "next_cursor": page["next_cursor"],
    }


async def things_of(db: AsyncSession, things: Iterable[Thing]) -> dict[Thing, Found]:
    """The things named, one read a type: each one's Ref, OFF while no module
    on gives its type, or None once it's gone."""
    wanted: dict[str, list[uuid.UUID]] = {}
    for kind, ident in things:
        wanted.setdefault(kind, []).append(ident)
    out: dict[Thing, Found] = {}
    for kind, ids in wanted.items():
        for start in range(0, len(ids), refs.MAX_IDS):
            some = ids[start : start + refs.MAX_IDS]
            try:
                found = await refs.find(db, kind, some)
            except refs.UnknownType:
                out.update({(kind, each): OFF for each in some})
                continue
            out.update({(kind, each): found.get(each) for each in some})
    return out


def thing_of(panel: Panel) -> Thing:
    return panel.about_type, panel.about_id


def _when(at: datetime | None) -> str | None:
    return at.isoformat() if at is not None else None


def _about(panel: Panel, found: Found) -> dict[str, Any]:
    shown = found if isinstance(found, refs.Ref) else None
    if shown is not None:
        state = "live" if shown.live else "hidden"
    else:
        state = "hidden" if isinstance(found, Off) else "gone"
    return {
        "type": panel.about_type,
        "id": str(panel.about_id),
        "title": shown.title if shown else None,
        "line": shown.line if shown else "",
        "state": state,
        "path": shown.path if shown and shown.live else None,
        "changed": _when(shown.changed) if shown else None,
    }


def needs_look(panel: Panel, found: Found) -> bool:
    """A live panel whose thing isn't as it was when someone last said the numbers are right."""
    return (
        panel.status == lifecycle.PUBLISHED
        and isinstance(found, refs.Ref)
        and found.changed is not None
        and found.changed != panel.about_seen
    )


# --- the panel as a page prints it -----------------------------------------------------------


def _from_a_database(sources: Sequence[Mapping[str, Any]]) -> bool:
    return any(each["kind"] == "database" for each in sources)


def rows_of(panel: Panel) -> list[dict[str, Any]]:
    """The rows visitors see, in the label's order: only what was entered, rounded."""
    every = _from_a_database(panel.sources)
    out = []
    for nutrient in NUTRIENTS:
        held = panel.amounts.get(nutrient.key)
        if held is None:
            continue
        value = Decimal(str(held["amount"]))
        rounded = nutrient.rule(value)
        out.append(
            {
                "key": nutrient.key,
                "name": nutrient.name,
                "amount": printed(nutrient, rounded),
                "percent": percent(nutrient, value, rounded),
                "estimated": every or bool(held["estimated"]),
                "level": nutrient.level,
                "section": nutrient.section,
            }
        )
    return out


def _sources(panel: Panel) -> list[dict[str, Any]]:
    return [
        {
            "kind": each["kind"],
            "words": SOURCE_WORDS.get(each["kind"]),
            "name": each["name"],
            "url": each.get("url"),
            "date": each.get("date"),
        }
        for each in panel.sources
    ]


async def live(db: AsyncSession, kind: str, ids: Sequence[uuid.UUID]) -> list[tuple[Panel, str]]:
    """The live panels for `ids`, in that order, each with its thing's name:
    only for the things the site shows now."""
    found = {
        panel.about_id: panel
        for panel in await db.scalars(
            select(Panel).where(
                lifecycle.visible(Panel), Panel.about_type == kind, Panel.about_id.in_(list(ids))
            )
        )
    }
    if not found:
        return []
    things = await things_of(db, [(kind, each) for each in found])
    out = []
    for ident in dict.fromkeys(ids):
        thing = things.get((kind, ident))
        if ident in found and isinstance(thing, refs.Ref) and thing.live:
            out.append((found[ident], thing.title))
    return out


def shown(panel: Panel) -> dict[str, Any]:
    """A live panel as the site shows it."""
    rows = rows_of(panel)
    return {
        "about": {"type": panel.about_type, "id": str(panel.about_id)},
        "serving": panel.serving,
        "sources": _sources(panel),
        "rows": rows,
        "any_estimated": any(row["estimated"] for row in rows),
    }


# --- the admin's reads -----------------------------------------------------------------------


def nutrients() -> list[dict[str, Any]]:
    return [
        {
            "key": each.key,
            "name": each.name,
            "unit": each.unit,
            "level": each.level,
            "section": each.section,
            "within": each.within,
            "usual": each.usual,
        }
        for each in NUTRIENTS
    ]


def missing(panel: Panel, found: Found) -> list[str]:
    """What the panel still needs before it can go live, in the editor's order."""
    needs = {
        "about": found is not None,
        "serving": bool(panel.serving),
        # Every source with its kind and its name, so none is left half written on the site.
        "source": bool(panel.sources)
        and all(each["kind"] and each["name"] for each in panel.sources),
        "calories": "calories" in panel.amounts,
    }
    return [name for name, there in needs.items() if not there]


def _summary(panel: Panel, found: Found) -> dict[str, Any]:
    return {
        "id": str(panel.id),
        "about": _about(panel, found),
        "status": panel.status,
        "missing": missing(panel, found),
        "needs_look": needs_look(panel, found),
        "version": panel.version,
        "updated_at": panel.updated_at.isoformat(),
    }


async def one(db: AsyncSession, panel: Panel) -> dict[str, Any]:
    """The panel as its editor shows it."""
    found = (await things_of(db, [thing_of(panel)]))[thing_of(panel)]
    return {
        **_summary(panel, found),
        "serving": panel.serving,
        "sources": _sources(panel),
        "values": {
            key: {"amount": float(held["amount"]), "estimated": bool(held["estimated"])}
            for key, held in panel.amounts.items()
        },
        "all_estimated": _from_a_database(panel.sources),
        "rows": rows_of(panel),
    }


async def every(
    db: AsyncSession, *, kind: str | None = None, q: str | None = None
) -> list[dict[str, Any]]:
    """Every panel by its thing's name, those for `kind` and those whose thing's
    name has `q` in it when they're given. The names are other modules', so
    they're read and matched here; the ones with none come last."""
    statement = select(Panel)
    if kind is not None:
        statement = statement.where(Panel.about_type == kind)
    panels = list(await db.scalars(statement.order_by(Panel.id)))
    things = await things_of(db, [thing_of(panel) for panel in panels])
    found = [_summary(panel, things[thing_of(panel)]) for panel in panels]
    words = (q or "").strip().casefold()
    if words:
        found = [each for each in found if words in (each["about"]["title"] or "").casefold()]
    return sorted(
        found,
        key=lambda each: (
            each["about"]["title"] is None,
            (each["about"]["title"] or "").casefold(),
            each["id"],
        ),
    )


async def to_look_at(db: AsyncSession) -> tuple[int, int]:
    """The live panels whose thing has changed since, and those whose thing is gone."""
    panels = list(await db.scalars(select(Panel).where(lifecycle.visible(Panel))))
    things = await things_of(db, [thing_of(panel) for panel in panels])
    changed = sum(needs_look(panel, things[thing_of(panel)]) for panel in panels)
    return changed, sum(things[thing_of(panel)] is None for panel in panels)


# --- changing --------------------------------------------------------------------------------


def _exists(panel_id: uuid.UUID | None) -> Problem:
    said = "It has a panel already."
    return Problem(
        "nutrition-facts.exists",
        409,
        said,
        errors={"about": [said]},
        extra={"panel": str(panel_id) if panel_id else None},
    )


async def added(db: AsyncSession, panel: Panel) -> None:
    """The panel in the table; 409 `nutrition-facts.exists` when what it's for
    has one, and 422 on a site that holds all it may."""
    has = await db.scalar(
        select(Panel.id).where(
            Panel.about_type == panel.about_type, Panel.about_id == panel.about_id
        )
    )
    if has is not None:
        raise _exists(has)
    if (await db.scalar(select(func.count()).select_from(Panel)) or 0) >= MAX_PANELS:
        raise invalid(
            "about", "nutrition-facts.too_many", f"A site holds {MAX_PANELS} panels at most."
        )
    try:
        async with db.begin_nested():
            db.add(panel)
            await db.flush()
    except IntegrityError as error:
        if ABOUT_CONSTRAINT in str(error.orig):  # someone added it meanwhile
            raise _exists(None) from None
        raise


async def create(db: AsyncSession, about: Mapping[str, str], *, by: uuid.UUID) -> Panel:
    """A draft for `about`; 409 `nutrition-facts.exists` when it has one."""
    kind, ident = about["type"], uuid_of(about["id"], "about")
    if kind not in await kinds(db):
        raise _not_allowed("about", kind)
    if (await things_of(db, [(kind, ident)]))[(kind, ident)] is None:
        raise invalid("about", "nutrition-facts.about_not_found", "That isn't there any more.")
    now = clock.now()
    panel = Panel(
        id=uuid.uuid4(),
        version=1,
        about_type=kind,
        about_id=ident,
        serving="",
        sources=[],
        amounts={},
        created_at=now,
        updated_at=now,
    )
    await added(db, panel)
    await revisions.keep(db, CONTENT_TYPE, panel.id, by=by)
    audit.record(db, "nutrition-facts.panel.created", actor=by, target=(CONTENT_TYPE, panel.id))
    return panel


async def _stale(db: AsyncSession, panel: Panel, version: int) -> None:
    if version != panel.version:
        raise Problem(
            "nutrition-facts.changed",
            409,
            "Someone saved this panel since you opened it. Here is how it reads now.",
            extra={"panel": await one(db, panel)},
        )


def _checked_values(sent: Mapping[str, Mapping[str, Any]]) -> dict[str, dict[str, Any]]:
    """The amounts sent, by nutrient; 422 for a nutrient the module doesn't
    know, or a part that's more than its whole."""
    unknown = sorted(set(sent) - set(BY_KEY))
    if unknown:
        raise invalid("values", "nutrition-facts.unknown_nutrient", "A panel has no such row.")
    errors: dict[str, list[str]] = {}
    for key, held in sent.items():
        within = BY_KEY[key].within
        if within is not None and within in sent and held["amount"] > sent[within]["amount"]:
            part, whole = BY_KEY[key].name, BY_KEY[within].name
            errors.setdefault(key, []).append(f"More than {whole}, which it's a part of.")
            errors.setdefault(within, []).append(f"Less than {part}, which is a part of it.")
    if errors:
        raise Problem(
            "nutrition-facts.doesnt_add_up",
            422,
            "A part can't be more than its whole.",
            errors=errors,
        )
    return {
        key: {"amount": held["amount"], "estimated": held["estimated"]}
        for key, held in sent.items()
    }


#: What `missing` calls each field a save changes.
_NEEDED = {"serving": "serving", "sources": "source", "values": "calories"}


def _not_ready(lacks: Sequence[str]) -> Problem:
    said = {
        "about": "What this panel is for was deleted.",
        "serving": "Say what one serving is.",
        "source": "Say where the numbers came from: each source's kind and its name.",
        "calories": "Enter the calories.",
    }
    return Problem(
        "nutrition-facts.not_ready",
        422,
        "A panel on the site needs its serving, a source with its kind and name, and its calories.",
        errors={each: [said[each]] for each in lacks},
    )


async def _still_ready(db: AsyncSession, panel: Panel, among: Container[str] | None = None) -> None:
    """422 while it lacks what a panel on the site needs; with `among`, only for those."""
    lacks = missing(panel, (await things_of(db, [thing_of(panel)]))[thing_of(panel)])
    if among is not None:
        lacks = [each for each in lacks if each in among]
    if lacks:
        raise _not_ready(lacks)


def _seen(text: str | None) -> datetime | None:
    if text is None:
        return None
    try:
        at = datetime.fromisoformat(text)
    except ValueError:
        at = None
    if at is None or at.utcoffset() is None:
        raise invalid("seen", "kernel.invalid_request", "A time with its zone, as it was read.")
    return at


async def change(
    db: AsyncSession,
    panel_id: uuid.UUID,
    version: int,
    fields: Mapping[str, Any],
    *,
    by: uuid.UUID,
    publishes: bool,
) -> Panel:
    """Saves the fields sent; 409 `nutrition-facts.changed` on a stale
    `version`, with the panel now. A live one changes on the site at once, and
    only for someone who may put one live."""
    panel = await get(db, panel_id, lock=True)
    await _stale(db, panel, version)
    is_live = panel.status == lifecycle.PUBLISHED
    if is_live and not publishes:
        raise Problem(
            "nutrition-facts.needs_publish",
            403,
            "This panel is on the site. Take it down to change it, "
            "or ask someone who may put one live.",
        )
    await revisions.before(db, CONTENT_TYPE, panel.id)
    changed: list[str] = []
    if fields.get("serving") is not None and fields["serving"] != panel.serving:
        panel.serving = fields["serving"]
        changed.append("serving")
    if fields.get("sources") is not None and fields["sources"] != panel.sources:
        panel.sources = [dict(each) for each in fields["sources"]]
        changed.append("sources")
    amounts = panel.amounts
    if fields.get("values") is not None:
        amounts = _checked_values(fields["values"])
    if _from_a_database(panel.sources):
        amounts = {key: {**held, "estimated": True} for key, held in amounts.items()}
    if amounts != panel.amounts:
        panel.amounts = amounts
        changed.append("values")
    if is_live:
        # Only what this save changes: a thing that's gone doesn't hold up a corrected number.
        await _still_ready(db, panel, {_NEEDED[each] for each in changed})
        if "seen" in fields:
            panel.about_seen = _seen(fields["seen"])
    panel.version += 1
    panel.updated_at = clock.now()
    await db.flush()
    await revisions.keep(db, CONTENT_TYPE, panel.id, by=by)
    audit.record(
        db,
        "nutrition-facts.panel.changed",
        actor=by,
        target=(CONTENT_TYPE, panel.id),
        details={"fields": sorted(changed), "live": is_live},
    )
    return panel


async def publish(
    db: AsyncSession, panel_id: uuid.UUID, version: int, seen: str | None, *, by: uuid.UUID
) -> Panel:
    """The panel as its publisher read it, on the site from now. One that's
    live already is left as it is, so a second tap changes nothing. 409 when a
    draft was saved, or taken down, since it was read, and 422
    `nutrition-facts.not_ready` while it lacks something. It moves `version`,
    so whoever read the draft hears that their save would now show on the site
    (dishes', #324)."""
    panel = await get(db, panel_id, lock=True)
    if panel.status == lifecycle.PUBLISHED:
        return panel
    await _stale(db, panel, version)
    await _still_ready(db, panel)
    panel.about_seen = _seen(seen)
    panel.version += 1
    await lifecycle.publish(db, panel)
    audit.record(db, "nutrition-facts.panel.published", actor=by, target=(CONTENT_TYPE, panel.id))
    return panel


async def still_right(
    db: AsyncSession, panel_id: uuid.UUID, version: int, seen: str | None, *, by: uuid.UUID
) -> Panel:
    """Someone looked: the numbers are right for the thing as it was on their screen."""
    panel = await get(db, panel_id, lock=True)
    await _stale(db, panel, version)
    if panel.status != lifecycle.PUBLISHED:
        raise Problem("nutrition-facts.not_live", 409, "This panel isn't on the site.")
    panel.about_seen = _seen(seen)
    await db.flush()
    audit.record(db, "nutrition-facts.panel.checked", actor=by, target=(CONTENT_TYPE, panel.id))
    return panel


async def unpublish(db: AsyncSession, panel_id: uuid.UUID, *, by: uuid.UUID) -> Panel:
    """Off the site, a draft again. It moves `version`, so the publish it ends
    can't be sent again and put it back."""
    panel = await get(db, panel_id, lock=True)
    if panel.status == lifecycle.PUBLISHED:
        panel.version += 1
        await lifecycle.unpublish(db, panel)
        audit.record(
            db, "nutrition-facts.panel.unpublished", actor=by, target=(CONTENT_TYPE, panel.id)
        )
    return panel


async def remove(db: AsyncSession, panel_id: uuid.UUID, *, by: uuid.UUID) -> None:
    """A draft into the trash (`revisions.py`); 409 `nutrition-facts.live` for
    one on the site."""
    panel = await get(db, panel_id, lock=True)
    if panel.status == lifecycle.PUBLISHED:
        raise Problem("nutrition-facts.live", 409, "This panel is on the site. Take it down first.")
    details = {"about": f"{panel.about_type}:{panel.about_id}"}
    await revisions.trash(db, CONTENT_TYPE, panel_id, by=by)
    await db.delete(panel)
    await db.flush()
    audit.record(
        db,
        "nutrition-facts.panel.deleted",
        actor=by,
        target=(CONTENT_TYPE, panel_id),
        details=details,
    )

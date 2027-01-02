"""A panel's versions, and the trash (kernel.revisions, hook 15, decision 0134;
`dev plans/contracts/revisions.md`).

**A version** is what the editor saves: the serving, where the numbers came
from, and each amount as typed. What the panel is for never changes, and when
someone last said the numbers are right isn't in it.

**Brought back** onto a panel that's on the site, it's a change to what's
showing: only someone who may put one live can, as with a save, and it's refused
whole when it lacks what a panel there needs. **Numbers of before were typed for
the dish as it was then,** so the panel is flagged until someone looks.

**Out of the trash,** a panel is a draft with its id, even while what it's for
is in the trash itself. A dish with a new panel keeps that one: this one waits.
Only a draft is ever deleted.
"""

from __future__ import annotations

import uuid
from collections.abc import Mapping
from datetime import date, datetime
from decimal import Decimal
from typing import Any, ClassVar

from sqlalchemy.ext.asyncio import AsyncSession

from kernel import Problem, clock, lifecycle, refs, revisions
from kernel import people as kernel_people
from nutrition_facts import service
from nutrition_facts.models import Panel
from nutrition_facts.nutrients import NUTRIENTS


def _when(at: datetime | None) -> str | None:
    return at.isoformat() if at is not None else None


def _at(text: str | None) -> datetime | None:
    return datetime.fromisoformat(text) if text else None


async def _name(db: AsyncSession, thing: service.Thing) -> str:
    """What the panel is for, as the admin says it (`web/api.ts`)."""
    found = (await service.things_of(db, [thing]))[thing]
    if isinstance(found, refs.Ref):
        return found.title
    return (
        "Something that's been deleted" if found is None else "Something from a feature that's off"
    )


def _source_words(source: Mapping[str, Any]) -> str:
    kind = service.SOURCE_WORDS.get(source["kind"], "No kind picked")
    said = [f"{kind}: {source['name'] or 'not named'}"]
    if source.get("date"):
        day = date.fromisoformat(source["date"])
        said.append(f"{day:%B} {day.day}, {day.year}")
    if source.get("url"):
        said.append(source["url"])
    return ", ".join(said)


class Panels(revisions.Source):
    type = service.CONTENT_TYPE
    label = "Nutrition panel"
    edit = service.MANAGE
    delete = service.MANAGE
    link = f"{service.ADMIN}/{{id}}"
    #: As the editor's fields read (`web/components/PanelEditor.tsx`).
    labels: ClassVar[Mapping[str, str]] = {
        "serving": "Serving size",
        "sources": "Sources",
        "values": "Amounts in one serving",
    }

    async def fields(self, db: AsyncSession, id: uuid.UUID) -> revisions.Fields | None:
        panel = await db.get(Panel, id)
        if panel is None:
            return None
        return revisions.Fields(
            title=await _name(db, service.thing_of(panel)),
            live=panel.status == lifecycle.PUBLISHED,
            values={
                "serving": panel.serving,
                "sources": [dict(each) for each in panel.sources],
                "values": {key: dict(held) for key, held in panel.amounts.items()},
            },
            aside={
                "about": {"type": panel.about_type, "id": str(panel.about_id)},
                "version": panel.version,
                "created_at": _when(panel.created_at),
                "published_at": _when(panel.published_at),
            },
            saved_at=panel.updated_at,
        )

    async def words(self, db: AsyncSession, values: Mapping[str, Any]) -> Mapping[str, str]:
        amounts = values.get("values") or {}
        lines = []
        for nutrient in NUTRIENTS:  # in the label's order, as the editor has them
            held = amounts.get(nutrient.key)
            if held is not None:
                typed = f"{Decimal(str(held['amount'])).normalize():f} {nutrient.unit}".rstrip()
                lines.append(
                    f"{nutrient.name}: {typed}" + (", an estimate" if held["estimated"] else "")
                )
        return {
            "sources": "\n".join(_source_words(each) for each in values.get("sources") or []),
            "values": "\n".join(lines),
        }

    async def put_back(
        self,
        db: AsyncSession,
        id: uuid.UUID,
        values: Mapping[str, Any],
        *,
        version: int,
        by: uuid.UUID,
    ) -> revisions.Restored:
        panel = await service.change(
            db,
            id,
            version,
            # Nobody has read these numbers beside the dish as it is now.
            {**values, "seen": None},
            by=by,
            publishes=await kernel_people.can(db, by, service.PUBLISH),
        )
        return revisions.Restored(panel.version)

    async def make_again(
        self, db: AsyncSession, id: uuid.UUID, fields: revisions.Fields, *, by: uuid.UUID
    ) -> revisions.Restored:
        values, aside = fields.values, fields.aside
        thing = (aside["about"]["type"], uuid.UUID(aside["about"]["id"]))
        panel = Panel(
            id=id,
            # One more than an editor left open on it holds: its save is asked about, not taken.
            version=aside.get("version", 0) + 1,
            about_type=thing[0],
            about_id=thing[1],
            serving=values.get("serving", ""),
            sources=[dict(each) for each in values.get("sources") or []],
            amounts={key: dict(held) for key, held in (values.get("values") or {}).items()},
            published_at=_at(aside.get("published_at")),
            created_at=_at(aside.get("created_at")) or clock.now(),
            updated_at=clock.now(),
        )
        try:
            await service.added(db, panel)
        except Problem as problem:
            if problem.code != "nutrition-facts.exists":
                raise
            raise Problem(
                problem.code,
                409,
                f"{await _name(db, thing)} has another panel now. "
                "Delete that one, then restore this one.",
                extra=problem.extra,
            ) from None
        return revisions.Restored(panel.version)

    async def let_go(self, db: AsyncSession, id: uuid.UUID, fields: revisions.Fields) -> None:
        """Nothing of the panel's is anywhere else: it's no use of what it's for."""


REVISIONS: tuple[revisions.Source, ...] = (Panels(),)

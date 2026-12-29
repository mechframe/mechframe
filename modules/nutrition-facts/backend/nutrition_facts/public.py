"""What other modules may call (SPEC 7), when they list `nutrition-facts` in
`requires`, and what a site's own code may: the live panels for some things,
as `GET /api/nutrition-facts/panels` answers them; the same panels in words,
for the server copy of the page that draws them; and `Options`, for its
`app/site/options.py` (hook 12)."""

from __future__ import annotations

import uuid
from collections.abc import Sequence

from sqlalchemy.ext.asyncio import AsyncSession

from kernel import server_copy
from nutrition_facts import service
from nutrition_facts.options import Options
from nutrition_facts.schemas import LivePanel, PanelRow, PanelSource

__all__ = ["DAILY_VALUE", "ESTIMATE", "LivePanel", "Options", "panels", "words"]

#: What a page says under a panel, the same words the web's `NutritionPanel` prints.
ESTIMATE = "“est.” marks an estimate: a number worked out, not measured."
DAILY_VALUE = (
    "The % Daily Value tells you how much a nutrient in a serving of food contributes to a "
    "daily diet. 2,000 calories a day is used for general nutrition advice."
)


async def panels(db: AsyncSession, type: str, ids: Sequence[uuid.UUID]) -> list[LivePanel]:
    """The live panels for `ids`, in that order, for the things the site shows now."""
    found = await service.live(db, type, ids)
    return [LivePanel.model_validate(service.shown(panel)) for panel, _title in found]


def row_words(row: PanelRow) -> str:
    """A row as a sentence says it: "Total Fat 12 g est., 15% Daily Value"."""
    mark = " est." if row.estimated else ""
    said = (
        f"Includes {row.amount} Added Sugars{mark}"
        if row.key == "added_sugars"
        else f"{row.name} {row.amount}{mark}"
    )
    return said if row.percent is None else f"{said}, {row.percent}% Daily Value"


def source_words(source: PanelSource) -> str:
    """A source as a page says it: "A food database: USDA FoodData Central"."""
    return f"{source.words}: {source.name}"


async def words(db: AsyncSession, type: str, ids: Sequence[uuid.UUID]) -> list[server_copy.Html]:
    """The same panels for the server copy of the page that draws them, each a
    section under an `h2` that names its thing."""
    out = []
    for panel, title in await service.live(db, type, ids):
        shown = LivePanel.model_validate(service.shown(panel))
        out.append(
            server_copy.section(
                server_copy.h2(f"Nutrition Facts: {title}"),
                server_copy.p(f"Serving size {shown.serving}"),
                server_copy.ul(*(row_words(row) for row in shown.rows)),
                server_copy.p(ESTIMATE) if shown.any_estimated else "",
                (
                    server_copy.p(DAILY_VALUE)
                    if any(row.percent is not None for row in shown.rows)
                    else ""
                ),
                *(
                    server_copy.p(
                        "Source: ",
                        (
                            server_copy.link(source_words(each), each.url)
                            if each.url
                            else source_words(each)
                        ),
                    )
                    for each in shown.sources
                ),
            )
        )
    return out

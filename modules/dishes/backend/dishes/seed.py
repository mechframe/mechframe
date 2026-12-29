"""dishes: its seed data (kernel.seed, hook 4, decision 0052), both invented:
a draft with no picture yet and, while the media library can store images, a
published dish whose picture and its second frame are made here, see-through
at the corners. Each dish has a fixed id, so a second run finds them and
changes nothing; a slug another dish has is left to it."""

from __future__ import annotations

import asyncio
import io
import uuid

import sqlalchemy as sa
from media import public as media
from PIL import Image, ImageDraw
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from dishes import service
from dishes.models import Dish, Part, Version
from kernel import lifecycle
from kernel import seed as seeding

_NAMESPACE = uuid.UUID("5d2c7e8a-41f3-4b0e-9a76-c13e0f9b52d4")
SIZE = (1200, 900)

TART = {
    "slug": "tomato-tart",
    "name": "Tomato tart",
    "tagline": "Late summer, on a plate.",
    "summary": "A crisp open tart of slow-roasted tomatoes over soft herbed cheese.",
    "allergens": "Contains wheat and milk. Made in a kitchen that also handles nuts.",
}
PARTS = (
    ("Roasted tomatoes", "Bring the sweetness"),
    ("Herbed cheese", "Keeps the base dry and the middle soft"),
    ("Rye crust", "Holds it all and stays crisp"),
)
VERSIONS = (
    ("Dairy-free", "Almond cheese in place of the herbed one"),
    ("Small plates", "The same tart, made four to a tray"),
)
SOUP = {
    "slug": "mushroom-broth",
    "name": "Mushroom broth",
    "tagline": "Still being worked on.",
    "summary": "",
    "allergens": "",
}


def _made(glaze: tuple[int, int, int]) -> bytes:
    """A round tart seen from above on a see-through ground, as a PNG: fixed pixels."""
    image = Image.new("RGBA", SIZE, (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    draw.ellipse((200, 50, 1000, 850), fill=(196, 146, 88, 255))
    draw.ellipse((250, 100, 950, 800), fill=(*glaze, 255))
    out = io.BytesIO()
    image.save(out, "PNG")
    return out.getvalue()


async def _new(db: AsyncSession, ctx: seeding.Context, fields: dict[str, str]) -> Dish | None:
    dish_id = uuid.uuid5(_NAMESPACE, fields["slug"])
    taken = await db.scalar(
        select(Dish.id).where(or_(Dish.id == dish_id, Dish.slug == fields["slug"]))
    )
    if taken is not None:
        return None
    last = await db.scalar(select(func.max(Dish.position)))
    dish = Dish(
        id=dish_id,
        version=1,
        position=0 if last is None else last + 1,
        created_at=ctx.now,
        updated_at=ctx.now,
        **fields,
    )
    db.add(dish)
    await db.flush()
    return dish


async def seed(db: AsyncSession, ctx: seeding.Context) -> None:
    await db.execute(sa.text("SELECT pg_advisory_xact_lock(hashtext('dishes.dish.order'))"))
    admin = await ctx.user("admin")
    tart = await _new(db, ctx, TART) if media.storage_on() else None
    if tart is not None:
        alt = "A round tomato tart seen from above"
        whole, lit = await asyncio.gather(
            asyncio.to_thread(_made, (198, 60, 40)), asyncio.to_thread(_made, (226, 92, 60))
        )
        picture = await media.store(db, whole, filename="tomato-tart.png", alt=alt, by=admin)
        blink = await media.store(db, lit, filename="tomato-tart-blink.png", alt=alt, by=admin)
        tart.image_id, tart.blink_image_id = picture.id, blink.id
        for number, (name, job) in enumerate(PARTS):
            db.add(Part(dish_id=tart.id, position=number, name=name, job=job))
        for number, (name, change) in enumerate(VERSIONS):
            db.add(
                Version(
                    id=uuid.uuid5(tart.id, name),
                    dish_id=tart.id,
                    position=number,
                    name=name,
                    change=change,
                )
            )
        for each in (picture.id, blink.id):
            await media.use(
                db,
                each,
                owner=service.owner(tart.id),
                label=tart.name,
                link=f"/admin/dishes/{tart.id}",
            )
        tart.signed_off_by, tart.signed_off_at = admin, ctx.now
        tart.published_at = ctx.now  # publish keeps it: the seed's own fixed instant
        await lifecycle.publish(db, tart)
    await _new(db, ctx, SOUP)

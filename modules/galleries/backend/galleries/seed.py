"""galleries: its seed data (kernel.seed, hook 4, decision 0052): while the
media library can store images, a live album of nine photos and a draft of
three, each photo a picture drawn here, wide, tall and square, and kept
through `media.public.store` (the same bytes again answer the image already
kept). Each album has a fixed id, so a second run finds them and changes
nothing; a slug another album has is left to it."""

from __future__ import annotations

import asyncio
import io
import uuid
from datetime import timedelta

from media import public as media
from PIL import Image, ImageDraw
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from galleries import service
from galleries.models import Album, Photo
from kernel import lifecycle
from kernel import seed as seeding

_NAMESPACE = uuid.UUID("5a0c7d1e-93b4-4f26-8d57-2be41c6f9a08")

Colour = tuple[int, int, int]
WIDE, TALL, SQUARE, LONG = (1200, 800), (800, 1200), (1000, 1000), (1600, 700)
DUSK: tuple[Colour, Colour] = ((38, 44, 92), (240, 150, 96))
NOON: tuple[Colour, Colour] = ((96, 168, 220), (232, 240, 226))
NIGHT: tuple[Colour, Colour] = ((14, 16, 34), (74, 52, 120))
LEAF: tuple[Colour, Colour] = ((40, 92, 70), (196, 214, 120))

#: Slug, title, place, credit, days before the seed's clock, live, the words, and
#: the photos: shape, colours, hills, alt text and caption.
ALBUMS = (
    (
        "open-day-at-the-farm",
        "Open day at the farm",
        "The north field",
        "Sam",
        12,
        True,
        "Four hundred people, two tractors and one runaway goat.\n\nThank you to everyone who came.",
        (
            (WIDE, NOON, 3, "Green hills under a pale blue sky", "Before the gates opened."),
            (TALL, LEAF, 2, "A tall stand of green hills", ""),
            (SQUARE, DUSK, 4, "Hills in front of an orange sky", "The light at seven."),
            (LONG, NOON, 5, "A long line of hills at midday", "The whole of the north field."),
            (WIDE, LEAF, 4, "Green slopes in the shade", ""),
            (TALL, DUSK, 3, "Two hills and an evening sky", "Last one out."),
            (WIDE, DUSK, 2, "A low hill as the sun goes down", ""),
            (SQUARE, NIGHT, 3, "Dark hills at night", "The barn dance started here."),
            (WIDE, NIGHT, 5, "A row of hills under a purple night sky", ""),
        ),
    ),
    (
        "the-workshop",
        "The workshop, so far",
        "",
        "",
        2,
        False,
        "",
        (
            (WIDE, LEAF, 2, "Two green hills", ""),
            (SQUARE, NOON, 3, "Three hills at midday", ""),
            (TALL, NIGHT, 4, "Hills after dark", ""),
        ),
    ),
)


def _mixed(first: Colour, second: Colour, part: float) -> Colour:
    red, green, blue = (round(a + (b - a) * part) for a, b in zip(first, second, strict=True))
    return red, green, blue


def _drawn(size: tuple[int, int], colours: tuple[Colour, Colour], hills: int) -> bytes:
    """A sky fading from one colour to the other behind a few hills: fixed pixels."""
    width, height = size
    top, low = colours
    fade = Image.linear_gradient("L").resize(size)
    sky = Image.composite(Image.new("RGB", size, low), Image.new("RGB", size, top), fade)
    draw = ImageDraw.Draw(sky)
    draw.ellipse(
        (width * 0.68, height * 0.16, width * 0.68 + height * 0.14, height * 0.3),
        fill=_mixed(low, (255, 255, 255), 0.55),
    )
    for hill in range(hills):
        part = (hill + 1) / hills
        middle = width * ((hill * 0.37 + 0.18) % 1)
        reach = width * (0.75 - 0.05 * hill)
        rise = height * (0.62 + 0.3 * part)
        draw.ellipse(
            (middle - reach, rise - height * 0.12, middle + reach, rise + height),
            fill=_mixed(_mixed(top, low, 0.4), (12, 18, 24), 0.25 + 0.5 * part),
        )
    out = io.BytesIO()
    sky.save(out, "PNG")
    return out.getvalue()


async def seed(db: AsyncSession, ctx: seeding.Context) -> None:
    if not media.storage_on():
        return
    editor = await ctx.user("editor")
    for slug, title, place, credit, days, live, about, photos in ALBUMS:
        album_id = uuid.uuid5(_NAMESPACE, slug)
        taken = await db.scalar(
            select(Album.id).where(or_(Album.id == album_id, Album.slug == slug))
        )
        if taken is not None:
            continue
        album = Album(
            id=album_id,
            version=1,
            title=title,
            slug=slug,
            date=(ctx.now - timedelta(days=days)).date(),
            place=place,
            credit=credit,
            about=about,
            created_at=ctx.now,
            updated_at=ctx.now,
        )
        db.add(album)
        await db.flush()
        placed = []
        for number, (size, colours, hills, alt, caption) in enumerate(photos, start=1):
            data = await asyncio.to_thread(_drawn, size, colours, hills)
            picture = await media.store(
                db, data, filename=f"{slug}-{number:02}.png", alt=alt, by=editor
            )
            placed.append(
                Photo(
                    id=uuid.uuid5(_NAMESPACE, f"{slug}/{number}"),
                    album_id=album_id,
                    image_id=picture.id,
                    caption=caption,
                    position=number,
                    created_at=ctx.now,
                )
            )
        db.add_all(placed)
        await db.flush()
        await service.place_photos(db, album, placed)
        if live:
            album.published_at = ctx.now  # publish keeps it: the seed's own fixed instant
            await lifecycle.publish(db, album)

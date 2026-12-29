"""dishes' tables (`dev plans/contracts/dishes.md` §3).

`dishes_dish` is one dish, published through the kernel's lifecycle and only
once it's signed off: the table itself refuses a published row without a
sign-off. `dishes_part` is what it's made of, each with the job it does, and
`dishes_version` the versions that exist, each with an id other modules may
point at, kept from save to save. No column here holds an amount, a ratio, a
temperature, a time or a method, and none is ever added (decision 0124).
"""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    PrimaryKeyConstraint,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from kernel import Base, lifecycle

#: A slug: lowercase letters and digits, single hyphens between them (blog's and portfolio's).
SLUG_PATTERN = r"^[a-z0-9]+(-[a-z0-9]+)*$"
MAX_SLUG = 120
MAX_NAME = 80
MAX_TAGLINE = 160
#: A dish in a few sentences, its line breaks kept.
MAX_SUMMARY = 600
#: What someone with an allergy must know, in the site's own words.
MAX_ALLERGENS = 500
#: What a part is there to do: "Holds the filling together".
MAX_JOB = 160
#: What a version changes: "Oat cream in place of dairy".
MAX_CHANGE = 200
#: The parts one dish has, and the versions.
MAX_PARTS = 12
MAX_VERSIONS = 12
#: A key of the site's options: a render's, a colour's or a home page place's.
MAX_KEY = 80

#: A picture is a render or a photo, never both, and a second frame of its own
#: stands only beside a photo: a render's ships with it.
ONE_PICTURE = "render IS NULL OR image_id IS NULL"
BLINK_WITH_PHOTO = "blink_image_id IS NULL OR image_id IS NOT NULL"


class Dish(lifecycle.Publishable, Base):
    __tablename__ = "dishes_dish"
    __content_type__ = "dishes.dish"
    __table_args__ = (
        CheckConstraint(f"slug ~ '{SLUG_PATTERN}'", name="slug_rule"),
        CheckConstraint("btrim(name) <> ''", name="named"),
        CheckConstraint(f"char_length(summary) <= {MAX_SUMMARY}", name="summary_length"),
        CheckConstraint(f"char_length(allergens) <= {MAX_ALLERGENS}", name="allergens_length"),
        CheckConstraint(ONE_PICTURE, name="one_picture"),
        CheckConstraint(BLINK_WITH_PHOTO, name="blink_with_photo"),
        CheckConstraint("position >= 0", name="position_positive"),
        CheckConstraint("version >= 1", name="version_positive"),
        # Whatever code writes it, a dish shows only once it's signed off, and
        # never by itself at a time.
        CheckConstraint("status <> 'published' OR signed_off_at IS NOT NULL", name="signed_off"),
        CheckConstraint("status <> 'scheduled'", name="never_scheduled"),
        CheckConstraint(
            "signed_off_by IS NULL OR signed_off_at IS NOT NULL", name="sign_off_dated"
        ),
        Index("ix_dishes_dish_position", "position"),
        Index("ix_dishes_dish_updated_at", "updated_at"),
        Index("ix_dishes_dish_signed_off_by", "signed_off_by"),
        *lifecycle.table_args("dishes_dish"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    #: The row's edits: one more on each save, sent back with the next so two never cross.
    version: Mapped[int] = mapped_column(Integer, default=1)
    name: Mapped[str] = mapped_column(String(MAX_NAME))
    #: Where the site shows it: /dishes/<slug>. Fixed once it has been published.
    slug: Mapped[str] = mapped_column(String(MAX_SLUG), unique=True)
    tagline: Mapped[str] = mapped_column(String(MAX_TAGLINE), default="", server_default="")
    summary: Mapped[str] = mapped_column(Text, default="", server_default="")
    allergens: Mapped[str] = mapped_column(Text, default="", server_default="")
    #: Its picture: a render the site's code names by this key, or the media
    #: library's image, with a second frame of its own.
    render: Mapped[str | None] = mapped_column(String(MAX_KEY))
    image_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    blink_image_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    #: The key of a colour, and of a home page place, the site's code names.
    color: Mapped[str | None] = mapped_column(String(MAX_KEY))
    home: Mapped[str | None] = mapped_column(String(MAX_KEY))
    #: Its place in the list, from 0; ties by name.
    position: Mapped[int] = mapped_column(SmallInteger, default=0)
    #: Who approved what's showing now, and when. The name goes with their
    #: account, and the date stays.
    signed_off_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("auth_user.id", ondelete="SET NULL")
    )
    signed_off_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class Part(Base):
    """One thing a dish is made of, and the job it does, at `position` from 0."""

    __tablename__ = "dishes_part"
    __table_args__ = (
        PrimaryKeyConstraint("dish_id", "position"),
        CheckConstraint("btrim(name) <> ''", name="named"),
        CheckConstraint(ONE_PICTURE, name="one_picture"),
        CheckConstraint(BLINK_WITH_PHOTO, name="blink_with_photo"),
        CheckConstraint("position >= 0", name="position_positive"),
    )

    dish_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("dishes_dish.id", ondelete="CASCADE")
    )
    position: Mapped[int] = mapped_column(SmallInteger, autoincrement=False)
    name: Mapped[str] = mapped_column(String(MAX_NAME))
    job: Mapped[str] = mapped_column(String(MAX_JOB), default="", server_default="")
    render: Mapped[str | None] = mapped_column(String(MAX_KEY))
    image_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    blink_image_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))


class Version(Base):
    """One version of a dish that exists, at `position` from 0. Its id stays
    through every save, since other modules point at it (`refs.py`)."""

    __tablename__ = "dishes_version"
    __table_args__ = (
        UniqueConstraint(
            "dish_id",
            "position",
            name="uq_dishes_version_position",
            deferrable=True,
            initially="DEFERRED",
        ),
        CheckConstraint("btrim(name) <> ''", name="named"),
        CheckConstraint("position >= 0", name="position_positive"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    dish_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("dishes_dish.id", ondelete="CASCADE")
    )
    position: Mapped[int] = mapped_column(SmallInteger)
    name: Mapped[str] = mapped_column(String(MAX_NAME))
    change: Mapped[str] = mapped_column(String(MAX_CHANGE), default="", server_default="")

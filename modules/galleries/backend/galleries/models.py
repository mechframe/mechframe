"""galleries' tables (`dev plans/contracts/galleries.md` §3).

`galleries_album` is one album: its title, its address under /photos (its
slug), the day it happened, the place, who took the photos, a few words, the
photo that stands for it and the kernel's lifecycle. `galleries_photo` is one
photo of one album: the media library's image (its id, no foreign key across
modules), once an album, its caption, and its place, from 1 with no gaps. Its
places are kept under the album's row lock, and the unique constraint on them
is checked at the commit, so many can move at once.
"""

from __future__ import annotations

import uuid
from datetime import date as Day
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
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
MAX_TITLE = 200
MAX_PLACE = 120
MAX_CREDIT = 120
#: The words about an album, their line breaks kept.
MAX_ABOUT = 2000
MAX_CAPTION = 300
#: The most photos an album holds.
MAX_PHOTOS = 500


class Album(lifecycle.Publishable, Base):
    __tablename__ = "galleries_album"
    __content_type__ = "galleries.album"
    __table_args__ = (
        CheckConstraint(f"slug ~ '{SLUG_PATTERN}'", name="slug_rule"),
        CheckConstraint("btrim(title) <> ''", name="titled"),
        CheckConstraint(f"char_length(about) <= {MAX_ABOUT}", name="about_length"),
        CheckConstraint("version >= 1", name="version_positive"),
        Index("ix_galleries_album_live", "status", "date"),
        Index("ix_galleries_album_updated_at", "updated_at"),
        *lifecycle.table_args("galleries_album"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    #: The saves of the album's words: one more on each, sent back with the next
    #: so two never cross. Its photos change without it.
    version: Mapped[int] = mapped_column(Integer, default=1)
    title: Mapped[str] = mapped_column(String(MAX_TITLE))
    #: Where the site shows it: /photos/<slug>.
    slug: Mapped[str] = mapped_column(String(MAX_SLUG), unique=True)
    #: The day it happened, which the lists are ordered by.
    date: Mapped[Day] = mapped_column(Date)
    place: Mapped[str] = mapped_column(String(MAX_PLACE), default="", server_default="")
    #: Who took the photos: "Photos by <credit>".
    credit: Mapped[str] = mapped_column(String(MAX_CREDIT), default="", server_default="")
    #: A few words about it, plain text.
    about: Mapped[str] = mapped_column(Text, default="", server_default="")
    #: The photo that stands for it, one of its own; none, its first.
    cover_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class Photo(Base):
    __tablename__ = "galleries_photo"
    __table_args__ = (
        CheckConstraint("position >= 1", name="position_from_one"),
        UniqueConstraint("album_id", "image_id", name="uq_galleries_photo_image"),
        UniqueConstraint(
            "album_id",
            "position",
            name="uq_galleries_photo_position",
            deferrable=True,
            initially="DEFERRED",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    album_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("galleries_album.id", ondelete="CASCADE")
    )
    #: The media library's image (`media.public`).
    image_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    caption: Mapped[str] = mapped_column(String(MAX_CAPTION), default="", server_default="")
    #: Its place in the album, from 1.
    position: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

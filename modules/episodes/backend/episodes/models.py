"""episodes' table (`dev plans/contracts/episodes.md` §3).

`episodes_episode` is one episode: its title, its address under /episodes (its
slug), its YouTube video's id, the day it came out, a summary, the thing it's
about (a content type and an id, no foreign key across modules), its picture
(media's image id, the same way) and the kernel's lifecycle.
"""

from __future__ import annotations

import uuid
from datetime import date as Day
from datetime import datetime

from sqlalchemy import CheckConstraint, Date, DateTime, Index, Integer, String, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from kernel import Base, lifecycle, refs

#: A slug: lowercase letters and digits, single hyphens between them (blog's and portfolio's).
SLUG_PATTERN = r"^[a-z0-9]+(-[a-z0-9]+)*$"
MAX_SLUG = 120
MAX_TITLE = 200
#: The words about an episode, its line breaks kept.
MAX_SUMMARY = 2000
MAX_VIDEO_URL = 500
#: A YouTube video's id.
VIDEO_ID_PATTERN = r"^[A-Za-z0-9_-]{11}$"


class Episode(lifecycle.Publishable, Base):
    __tablename__ = "episodes_episode"
    __content_type__ = "episodes.episode"
    __table_args__ = (
        CheckConstraint(f"slug ~ '{SLUG_PATTERN}'", name="slug_rule"),
        CheckConstraint("btrim(title) <> ''", name="titled"),
        CheckConstraint(f"char_length(summary) <= {MAX_SUMMARY}", name="summary_length"),
        CheckConstraint(f"video_id ~ '{VIDEO_ID_PATTERN}'", name="video_id_shape"),
        CheckConstraint("(about_type IS NULL) = (about_id IS NULL)", name="about_whole"),
        CheckConstraint("version >= 1", name="version_positive"),
        Index("ix_episodes_episode_live", "status", "date"),
        Index("ix_episodes_episode_about", "about_type", "about_id"),
        Index("ix_episodes_episode_updated_at", "updated_at"),
        *lifecycle.table_args("episodes_episode"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    #: The row's edits: one more on each save, sent back with the next so two never cross.
    version: Mapped[int] = mapped_column(Integer, default=1)
    title: Mapped[str] = mapped_column(String(MAX_TITLE))
    #: Where the site shows it: /episodes/<slug>.
    slug: Mapped[str] = mapped_column(String(MAX_SLUG), unique=True)
    #: The YouTube video: its address is https://www.youtube.com/watch?v=<id>.
    video_id: Mapped[str] = mapped_column(String(11))
    #: The day it came out, which the lists are ordered by.
    date: Mapped[Day] = mapped_column(Date)
    #: A few words about it, plain text.
    summary: Mapped[str] = mapped_column(Text, default="", server_default="")
    #: What it's about, as `kernel.refs` names it: both or neither.
    about_type: Mapped[str | None] = mapped_column(String(refs.MAX_TYPE))
    about_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    #: The picture shown before Play, the media library's image (`media.public`), or none.
    image_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

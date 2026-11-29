"""roster's tables (`dev plans/contracts/roster.md` §3).

`roster_profile` is one member's page: their name, its address under
/collective (its slug), what they do (its line), a bio, a badge, a photo (the
media library's image id, no foreign key across modules), up to eight links,
the account linked to it, whether it's shown and on the homepage ring, and
its place in the order. Its disciplines are the kernel's taxonomy
(`roster_discipline`), not a column. `roster_work` is the member's work as
item references (hook 11), in their order. `roster_slug_move` is a slug a
shown profile left, sending visitors on to it (blog's moves).
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    Boolean,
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
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from kernel import Base

#: A slug: lowercase letters and digits, single hyphens between them (blog's and portfolio's).
SLUG_PATTERN = r"^[a-z0-9]+(-[a-z0-9]+)*$"
MAX_SLUG = 120
MAX_NAME = 120
#: What a member does, the boards' [Role]: "MC, producer and poet".
MAX_LINE = 80
#: A member's own words, line breaks kept.
MAX_BIO = 2000
#: A pill on the card and the page: "Solo work".
MAX_BADGE = 30
#: The links a profile holds, and the longest one.
MAX_LINKS = 8
MAX_LINK = 500
#: The work a profile points at, and the longest type `kernel.refs` names.
MAX_WORK = 48
MAX_TYPE = 80


def slug_rule(column: str) -> str:
    return f"{column} ~ '{SLUG_PATTERN}'"


class Profile(Base):
    __tablename__ = "roster_profile"
    __table_args__ = (
        CheckConstraint(slug_rule("slug"), name="slug_rule"),
        CheckConstraint("btrim(name) <> ''", name="named"),
        CheckConstraint(f"char_length(bio) <= {MAX_BIO}", name="bio_length"),
        CheckConstraint("jsonb_typeof(links) = 'array'", name="links_list"),
        CheckConstraint("position >= 0", name="position_positive"),
        CheckConstraint("version >= 1", name="version_positive"),
        Index("ix_roster_profile_position", "position"),
        Index("ix_roster_profile_updated_at", "updated_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    #: The row's edits: one more on each save, sent back with the next so two never cross.
    version: Mapped[int] = mapped_column(Integer, default=1)
    name: Mapped[str] = mapped_column(String(MAX_NAME))
    #: Where the site shows it: /collective/<slug>.
    slug: Mapped[str] = mapped_column(String(MAX_SLUG), unique=True)
    line: Mapped[str] = mapped_column(String(MAX_LINE), default="", server_default="")
    bio: Mapped[str] = mapped_column(Text, default="", server_default="")
    badge: Mapped[str] = mapped_column(String(MAX_BADGE), default="", server_default="")
    #: The media library's image (`media.public`), or none yet.
    photo_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    #: The https addresses, in order; each one's service is read from its host.
    links: Mapped[list[Any]] = mapped_column(JSONB, default=list, server_default="[]")
    #: The account whose profile this is; cleared when the account goes, and
    #: the page stays the collective's.
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("auth_user.id", ondelete="SET NULL"), unique=True
    )
    #: Whether the page is public; a hidden one answers 404.
    shown: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    on_ring: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    #: Its place on the Collective page and the ring, from 0; ties by name.
    position: Mapped[int] = mapped_column(SmallInteger, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class Work(Base):
    """One thing of another module's a profile points at (`{ref_type, ref_id}`,
    no foreign key across modules), at `position` from 0."""

    __tablename__ = "roster_work"
    __table_args__ = (
        PrimaryKeyConstraint("profile_id", "position"),
        UniqueConstraint("profile_id", "ref_type", "ref_id", name="uq_roster_work_ref"),
        CheckConstraint("position >= 0", name="position_positive"),
        Index("ix_roster_work_ref", "ref_type", "ref_id"),
    )

    profile_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("roster_profile.id", ondelete="CASCADE")
    )
    position: Mapped[int] = mapped_column(SmallInteger)
    ref_type: Mapped[str] = mapped_column(String(MAX_TYPE))
    ref_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))


class SlugMove(Base):
    """A slug a shown profile left, sending visitors on to it. A profile at the
    same slug wins; the profile's own slug is never one."""

    __tablename__ = "roster_slug_move"
    __table_args__ = (CheckConstraint(slug_rule("slug"), name="slug_rule"),)

    slug: Mapped[str] = mapped_column(String(MAX_SLUG), primary_key=True)
    profile_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("roster_profile.id", ondelete="CASCADE"), index=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

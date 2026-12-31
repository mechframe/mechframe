"""seo's tables (`dev plans/contracts/seo.md` §3). Nothing in them is about a
person, and none keeps a page's words: only its head, some counts and what's
missing.

- `seo_page`: a row for each page the sitemap lists, as the last look found it.
  A page that's gone leaves with the next look.
- `seo_picture`: each share picture made. A page has one in use at most; one
  replaced or taken off keeps its file a while, for the links already shared.
- `seo_look`: one row, when the site was last looked at and how it went.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Index,
    Integer,
    String,
    Text,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from kernel import Base, one_row_only

#: The longest address looked at. A longer one is counted as left out.
MAX_PATH = 500


class SeoPage(Base):
    __tablename__ = "seo_page"
    __table_args__ = (
        CheckConstraint(
            "kind IN ('page', 'file', 'closed', 'moved', 'none', 'failed')", name="kind_known"
        ),
        CheckConstraint(
            "image_from IS NULL OR image_from IN ('page', 'made', 'site')", name="image_from_known"
        ),
        Index("ix_seo_page_weight", text("weight DESC"), "path"),
        Index("ix_seo_page_title", text("lower(title)")),
        Index("ix_seo_page_description", text("md5(lower(description))")),
    )

    path: Mapped[str] = mapped_column(String(MAX_PATH), primary_key=True)
    #: Whose page it is: a module's id, `site` or `kernel`, and what that's called.
    owner: Mapped[str] = mapped_column(String(64))
    owner_name: Mapped[str] = mapped_column(String(200))
    #: What the site answers there (`server_copy.Read.kind`), and its status.
    kind: Mapped[str] = mapped_column(String(10))
    status: Mapped[int] = mapped_column(Integer)
    moved_to: Mapped[str | None] = mapped_column(Text)
    url: Mapped[str | None] = mapped_column(Text)
    title: Mapped[str | None] = mapped_column(Text)
    description: Mapped[str | None] = mapped_column(Text)
    image: Mapped[str | None] = mapped_column(Text)
    image_from: Mapped[str | None] = mapped_column(String(5))
    #: How many words it has under its headings, and how many pictures among them say nothing.
    words: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    unsaid: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    #: What a picture of it would say: its title and the line under it. None when the
    #: picture's typeface has no letters for it.
    says: Mapped[str | None] = mapped_column(Text)
    #: What's wrong with the page by itself (`faults.FAULTS`), and against the others.
    faults: Mapped[list[str]] = mapped_column(ARRAY(String(20)), server_default=text("'{}'"))
    same_title: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    same_description: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    #: How much it needs a look: 0 for a page that's ready.
    weight: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    #: Staff took its picture off, so the rule makes it no other.
    no_picture: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    looked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class SeoPicture(Base):
    __tablename__ = "seo_picture"
    __table_args__ = (
        Index(
            "uq_seo_picture_in_use",
            "path",
            unique=True,
            postgresql_where=text("replaced_at IS NULL"),
        ),
        Index("ix_seo_picture_replaced_at", "replaced_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    path: Mapped[str] = mapped_column(String(MAX_PATH))
    #: Its file in the public bucket: a new one each time, since the places a link
    #: is shared keep a picture by its address.
    storage_key: Mapped[str] = mapped_column(String(200))
    #: What it says, and the colours it was drawn in.
    says: Mapped[str] = mapped_column(Text)
    colours: Mapped[dict[str, Any]] = mapped_column(JSONB)
    #: Made by the rule for every page with none, not by someone for this one.
    by_rule: Mapped[bool] = mapped_column(Boolean)
    made_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    #: When a look last found its page.
    seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    #: When another took its place, or it was taken off. None while it's in use.
    replaced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class SeoLook(Base):
    __tablename__ = "seo_look"
    __table_args__ = (
        one_row_only("seo_look"),
        CheckConstraint("failed IS NULL OR failed IN ('not_served', 'error')", name="failed_known"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    #: Asked for, begun and ended, each the newest.
    asked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    #: The last one that got through the whole site.
    looked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    #: Pages the sitemap lists past the ones a look takes.
    left_out: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    #: Why the newest one didn't.
    failed: Mapped[str | None] = mapped_column(String(10))

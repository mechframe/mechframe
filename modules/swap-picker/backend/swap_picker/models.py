"""swap-picker's tables (`dev plans/contracts/swap-picker.md` §3).

`swap_picker_picker` is one picker for one place the site's code names, with
the kernel's lifecycle. `swap_picker_choice` is one of its choices, its id
kept from save to save. What a choice is, such as a dish's version, is a
content type and an id, with no foreign key across modules. No column holds
an amount or a ratio.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from kernel import Base, lifecycle, refs

MAX_TITLE = 120
MAX_LEAD = 300
MAX_NAME = 60
MAX_HEADING = 40
MAX_NOTE = 160
MAX_NOTES = 2
#: What someone with an allergy must know, in the site's own words.
MAX_ALLERGENS = 500
#: The choices a picker on the site has, and the most a draft holds.
MIN_CHOICES = 2
MAX_CHOICES = 6
#: A key of the site's options: a place's, a render's or a colour's.
MAX_KEY = 80


class Picker(lifecycle.Publishable, Base):
    __tablename__ = "swap_picker_picker"
    __content_type__ = "swap-picker.picker"
    __table_args__ = (
        CheckConstraint("version >= 1", name="version_positive"),
        CheckConstraint("status <> 'scheduled'", name="never_scheduled"),
        *lifecycle.table_args("swap_picker_picker"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    #: The place's key in the site's code.
    place: Mapped[str] = mapped_column(String(MAX_KEY), unique=True)
    #: The row's edits: one more on each save, sent back with the next so two never cross.
    version: Mapped[int] = mapped_column(Integer, default=1)
    title: Mapped[str] = mapped_column(String(MAX_TITLE), default="", server_default="")
    lead: Mapped[str] = mapped_column(String(MAX_LEAD), default="", server_default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class Choice(Base):
    """One choice, at `position` from 0; the first is the one picked as the page opens."""

    __tablename__ = "swap_picker_choice"
    __table_args__ = (
        UniqueConstraint(
            "picker_id",
            "position",
            name="uq_swap_picker_choice_position",
            deferrable=True,
            initially="DEFERRED",
        ),
        CheckConstraint("btrim(name) <> ''", name="named"),
        CheckConstraint(f"char_length(allergens) <= {MAX_ALLERGENS}", name="allergens_length"),
        CheckConstraint("render IS NULL OR image_id IS NULL", name="one_picture"),
        CheckConstraint("blink_image_id IS NULL OR image_id IS NOT NULL", name="blink_with_photo"),
        CheckConstraint("position >= 0", name="position_positive"),
        CheckConstraint("jsonb_typeof(notes) = 'array'", name="notes_list"),
        CheckConstraint("(about_type IS NULL) = (about_id IS NULL)", name="about_whole"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    picker_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("swap_picker_picker.id", ondelete="CASCADE")
    )
    position: Mapped[int] = mapped_column(SmallInteger)
    name: Mapped[str] = mapped_column(String(MAX_NAME))
    #: Its picture: a render the site's code names, or the media library's
    #: image with a second frame of its own.
    render: Mapped[str | None] = mapped_column(String(MAX_KEY))
    image_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    blink_image_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    color: Mapped[str | None] = mapped_column(String(MAX_KEY))
    #: Up to two of `{heading, text}`.
    notes: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)
    allergens_heading: Mapped[str] = mapped_column(
        String(MAX_HEADING), default="", server_default=""
    )
    allergens: Mapped[str] = mapped_column(Text, default="", server_default="")
    #: The thing it is, as `kernel.refs` names it, or none.
    about_type: Mapped[str | None] = mapped_column(String(refs.MAX_TYPE))
    about_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    #: That thing's `changed` on the screen of whoever last approved the choice.
    about_seen: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

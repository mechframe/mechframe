"""nutrition-facts' table (`dev plans/contracts/nutrition-facts.md` §3).

`nutrition_facts_panel` is one panel: the thing it's for (a content type and
an id, no foreign key across modules), its serving, its sources, the amount of
each nutrient entered and the kernel's lifecycle. No column is an ingredient,
an amount of one, a yield or a method.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import CheckConstraint, DateTime, Integer, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from kernel import Base, lifecycle, refs

MAX_SERVING = 80
MAX_SOURCES = 2
MAX_SOURCE_NAME = 200
MAX_SOURCE_URL = 500
#: More than any serving holds of anything here: what's above is a slip of the finger.
MAX_AMOUNT = 100_000


class Panel(lifecycle.Publishable, Base):
    __tablename__ = "nutrition_facts_panel"
    __content_type__ = "nutrition-facts.panel"
    __table_args__ = (
        UniqueConstraint("about_type", "about_id", name="uq_nutrition_facts_panel_about"),
        CheckConstraint("jsonb_typeof(sources) = 'array'", name="sources_list"),
        CheckConstraint("jsonb_typeof(amounts) = 'object'", name="amounts_object"),
        CheckConstraint("version >= 1", name="version_positive"),
        *lifecycle.table_args("nutrition_facts_panel"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    #: The row's edits: one more on each save, sent back with the next so two never cross.
    version: Mapped[int] = mapped_column(Integer, default=1)
    #: What it's for, as `kernel.refs` names it.
    about_type: Mapped[str] = mapped_column(String(refs.MAX_TYPE))
    about_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    #: The thing's `changed` on the screen of whoever last said the numbers are right.
    about_seen: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    #: "1 slice (45 g)", or empty while nobody has said.
    serving: Mapped[str] = mapped_column(String(MAX_SERVING), default="", server_default="")
    #: One or two of `{kind, name, url, date}`.
    sources: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)
    #: `{nutrient: {amount, estimated}}`, each exactly as typed. One left out was never entered.
    amounts: Mapped[dict[str, dict[str, Any]]] = mapped_column(JSONB, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

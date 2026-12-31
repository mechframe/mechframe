"""redirects' tables (`dev plans/contracts/redirects.md` §4). Nothing in them is
about a person.

- `redirects_redirect`: each old address and where it goes.
- `redirects_missed`: each address asked for that leads nowhere, and how often.
"""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, Index, Integer, String, Text, func, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from kernel import Base

#: The longest old address, in letters: what an index can hold of any alphabet.
MAX_PATH = 500
#: The longest address one goes to.
MAX_TO = 2000


class Redirect(Base):
    __tablename__ = "redirects_redirect"
    __table_args__ = (
        Index("uq_redirects_redirect_key", "key", unique=True),
        Index("ix_redirects_redirect_made_at", "made_at", "id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    #: The old address as it was written, decoded: `/About Us`.
    old: Mapped[str] = mapped_column(String(MAX_PATH))
    #: The same as it's matched (`addresses.key`): `/about us`.
    key: Mapped[str] = mapped_column(String(MAX_PATH))
    #: Everything under it goes too, and `rest`: with what came after it.
    under: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    rest: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    #: A path on this site, or another site's whole https address.
    to: Mapped[str] = mapped_column(Text)
    #: Visits it was used for, a person's or a search engine's.
    used: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    version: Mapped[int] = mapped_column(Integer, server_default=text("1"))
    made_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Missed(Base):
    __tablename__ = "redirects_missed"

    #: As it's matched, so `/About/` and `/about` are one.
    path: Mapped[str] = mapped_column(String(MAX_PATH), primary_key=True)
    people: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    searches: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    first_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    last_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    #: How often since `week_from`, which starts again once it's a week old.
    week: Mapped[int] = mapped_column(Integer, server_default=text("1"))
    week_from: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    #: Staff left it: it's counted, and not said again.
    left: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))

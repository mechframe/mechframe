"""chargebacks' tables (`dev plans/contracts/chargebacks.md` §5). The disputes
themselves are payments'.

- `chargebacks_case`: what the owner wrote about one, what was put in Stripe
  and which notices went.
- `chargebacks_state`: one row, whether Stripe tells this site about chargebacks.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text, text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from kernel import Base, one_row_only

#: The most the owner's own words hold. Stripe takes 20,000 in the field they
#: share with what happened, which needs the rest.
MAX_WORDS = 8_000
MAX_EMAIL = 320


class Case(Base):
    __tablename__ = "chargebacks_case"

    #: payments' own id for the dispute.
    dispute_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    #: The owner's own words, and how many times they were saved.
    words: Mapped[str] = mapped_column(Text, server_default=text("''"))
    version: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    #: What was bought, as the list says it.
    sold: Mapped[str | None] = mapped_column(Text)
    #: Whose sale it was, as its seller had it: how a guest's is found again to be
    #: exported or erased, since payments knows a buyer by their account alone.
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("auth_user.id", ondelete="SET NULL"), index=True
    )
    #: In lower case, as it's compared.
    email: Mapped[str | None] = mapped_column(String(MAX_EMAIL))
    #: When the proof was last put in Stripe, and with which words.
    staged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    staged_version: Mapped[int | None] = mapped_column(Integer)
    #: The state the owner was last told of, and when they were reminded.
    told_state: Mapped[str | None] = mapped_column(String(10))
    reminded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Telling(Base):
    __tablename__ = "chargebacks_state"
    __table_args__ = (one_row_only("chargebacks_state"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    asked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    #: Stripe's notices its endpoint here doesn't send: none is good, null when it couldn't be told.
    unheard: Mapped[Any | None] = mapped_column(JSONB(none_as_null=True))

"""docs' table (`dev plans/contracts/docs.md` §3).

`docs_page` is what the database knows of a guide, and none of its words: an id
for site search to hold it by, the address it answers at, a mark of the file as
it was last seen, and when that changed. The job `docs.sync` keeps it."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import DateTime, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from kernel import Base

MAX_ADDRESS = 500


class DocsPage(Base):
    __tablename__ = "docs_page"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    #: /docs/install
    address: Mapped[str] = mapped_column(String(MAX_ADDRESS), unique=True)
    #: The file's SHA-256.
    digest: Mapped[str] = mapped_column(String(64))
    changed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

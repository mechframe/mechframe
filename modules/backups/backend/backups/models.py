"""backups' tables (`dev plans/contracts/backups.md` §3, decision 0127). They're
for the page and for knowing what's new: when the database is what's lost, the
second store's own names and manifests say the same.

- `backups_copy`: one try at a copy of the database: how it went, whether a
  test restored it, and whether every file the site had was in the store by
  then. One row may be `running`, which is how two never run at once.
- `backups_file`: one file of the site's as it was last copied: what the
  bucket said it was (`etag`, `size`), where its copy is and the hash of what
  was copied, and since when the site no longer has it.
- `backups_erased`: an account erased, by its id alone, so a copy from before
  it can erase it again. It goes once no copy is as old as it.
- `backups_health`: one row, since when copying has been failing, so each
  change is mailed once.
"""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    Index,
    PrimaryKeyConstraint,
    SmallInteger,
    String,
    Text,
    and_,
    or_,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from kernel import Base

#: `store`'s copy names: `20291229T081500000000Z-1a2b3c4d`.
MAX_NAME = 40
MAX_REASON = 300
#: Names in the store, in the order the store lists them.
BYTES = "C"


class Copy(Base):
    __tablename__ = "backups_copy"
    __table_args__ = (
        CheckConstraint("state IN ('running', 'done', 'failed')", name="state_known"),
        CheckConstraint(
            "test_state IN ('running', 'passed', 'failed', 'unable')", name="test_state_known"
        ),
        Index(
            "uq_backups_copy_running",
            "state",
            unique=True,
            postgresql_where=text("state = 'running'"),
        ),
        Index("ix_backups_copy_started_at", "started_at", "id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    #: The first try's copy, on each try after it: whose job this is.
    again_of: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    #: Its folder in the second store.
    name: Mapped[str] = mapped_column(String(MAX_NAME), unique=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    state: Mapped[str] = mapped_column(String(10))
    #: Why it failed, for the page.
    reason: Mapped[str | None] = mapped_column(String(MAX_REASON))
    #: The size of the database's copy, as the store holds it.
    bytes: Mapped[int | None] = mapped_column(BigInteger)
    #: When the test ended; while one is `running`, when it was asked for.
    tested_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    test_state: Mapped[str | None] = mapped_column(String(10))
    #: Why it failed or couldn't be run; while one is `running`, why the one before failed.
    test_reason: Mapped[str | None] = mapped_column(String(MAX_REASON))
    #: When every file the site had was in the store too; None until then.
    files_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    #: Why some aren't.
    files_reason: Mapped[str | None] = mapped_column(String(MAX_REASON))

    @property
    def doubted(self) -> bool:
        """Its last test failed, though it may be being tested again (`DOUBTED`)."""
        again = self.test_state == "running" and self.test_reason is not None
        return self.test_state == "failed" or again


#: `Copy.doubted`, for a query.
DOUBTED = or_(
    Copy.test_state == "failed",
    and_(Copy.test_state == "running", Copy.test_reason.is_not(None)),
)


class CopiedFile(Base):
    __tablename__ = "backups_file"
    __table_args__ = (
        PrimaryKeyConstraint("bucket", "key"),
        CheckConstraint("bucket IN ('private', 'public')", name="bucket_known"),
        CheckConstraint("size >= 0", name="size_positive"),
    )

    bucket: Mapped[str] = mapped_column(String(7))
    #: The file's own name in the site's bucket.
    key: Mapped[str] = mapped_column(Text(collation=BYTES))
    etag: Mapped[str] = mapped_column(Text)
    size: Mapped[int] = mapped_column(BigInteger)
    copied_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    #: Its copy's name in the second store.
    stored_as: Mapped[str] = mapped_column(Text(collation=BYTES), unique=True)
    #: The SHA-256 of its content, as it was copied.
    sha256: Mapped[str] = mapped_column(String(64))
    missing_since: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Erased(Base):
    __tablename__ = "backups_erased"

    #: The account that was erased. No foreign key: the account is gone.
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    erased_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    #: When the second store had it too; None until then.
    stored_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Health(Base):
    __tablename__ = "backups_health"
    __table_args__ = (CheckConstraint("id = 1", name="one_row"),)

    id: Mapped[int] = mapped_column(SmallInteger, primary_key=True, autoincrement=False, default=1)
    #: None while it works.
    failing_since: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

"""The kernel's own tables: module switches and settings (K1), the jobs
queue and its schedule (K3, decision 0035), and the audit log every module
writes to (K3, decision 0037). Auth's are in `kernel.auth.models`. Events have
no table: their deliveries are jobs (decision 0036).

`updated_by_id` and `saved_by_id` hold an `auth_user` id, set to NULL when
that account is deleted (migration kernel_0002 adds the foreign keys).
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Computed,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, INET, JSONB, REGCONFIG, TSVECTOR, UUID
from sqlalchemy.dialects.postgresql import base as postgresql_types
from sqlalchemy.orm import Mapped, mapped_column

from kernel.db import Base, one_row_only


class ModuleState(Base):
    """A module the admin switched on or off (the Features page). A module
    with no row is on, as far as MODULES allows it."""

    __tablename__ = "kernel_module_state"

    module_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    enabled: Mapped[bool] = mapped_column(Boolean, server_default=text("true"))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
    updated_by_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("auth_user.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )


class Setting(Base):
    """A module's settings as they stand: one row per module, made on its
    first save. Secret fields are sealed (`kernel.crypto`)."""

    __tablename__ = "kernel_setting"

    module_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    values: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))
    version: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
    updated_by_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("auth_user.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )


class SettingVersion(Base):
    """One saved version of a module's settings, kept for good: what the
    admin's form showed after the save, a secret only as whether one is kept
    and how many times it has changed. Number 0 is the defaults, never stored."""

    __tablename__ = "kernel_setting_version"
    __table_args__ = (UniqueConstraint("module_id", "number"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    module_id: Mapped[str] = mapped_column(String(64))
    number: Mapped[int] = mapped_column(Integer)
    values: Mapped[dict[str, Any]] = mapped_column(JSONB)
    changed: Mapped[list[str]] = mapped_column(JSONB)
    #: How it was saved: "form", "assistant", "setup", "cli".
    via: Mapped[str] = mapped_column(String(20))
    saved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    saved_by_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("auth_user.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )


#: A job is queued until a worker claims it, running while that worker's lease
#: lasts, then done or dead (kernel.jobs).
JOB_STATES = ("queued", "running", "done", "dead")


class Job(Base):
    """One job: a handler's name, its payload and where it stands. A sealed
    payload is `crypto.seal`ed JSON, wiped when the job ends. `key` makes an
    enqueue a no-op while a job of that name and key is queued or running.
    `last_error` holds an exception's type name, never a value, or why a job
    that's done sent nothing (`jobs.Skipped`)."""

    __tablename__ = "kernel_job"
    __table_args__ = (
        CheckConstraint("state IN ('queued', 'running', 'done', 'dead')", name="state_known"),
        Index(
            "uq_kernel_job_live_key",
            "name",
            "key",
            unique=True,
            postgresql_where=text("state IN ('queued', 'running')"),
        ),
        Index("ix_kernel_job_due", "run_at", postgresql_where=text("state = 'queued'")),
        Index("ix_kernel_job_lease", "locked_until", postgresql_where=text("state = 'running'")),
        Index(
            "ix_kernel_job_finished",
            "finished_at",
            postgresql_where=text("finished_at IS NOT NULL"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(130))
    #: `kernel` or the module's id: a switched-off module's jobs wait.
    module: Mapped[str] = mapped_column(String(64))
    payload: Mapped[str | None] = mapped_column(Text)
    sealed: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    key: Mapped[str | None] = mapped_column(String(200))
    state: Mapped[str] = mapped_column(String(8), server_default=text("'queued'"))
    run_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    tries: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_error: Mapped[str | None] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class JobSchedule(Base):
    """Each scheduled job's newest slot enqueued, so every scheduler, in any
    worker, enqueues a slot once (kernel.worker's scheduler)."""

    __tablename__ = "kernel_job_schedule"

    name: Mapped[str] = mapped_column(String(130), primary_key=True)
    last_slot: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class AuditEvent(Base):
    """The append-only audit log (14.10; `kernel.audit`): auth's rows and
    every module's. The actor and subject are kept as plain ids, so a deleted
    account's history stays, pseudonymous. Postgres refuses an UPDATE, and a
    DELETE but the pruning's (migration kernel_0008)."""

    __tablename__ = "kernel_audit_event"
    __table_args__ = (
        Index("ix_kernel_audit_event_subject", "subject_id", "at"),
        Index("ix_kernel_audit_event_at", "at"),
        Index("ix_kernel_audit_event_actor", "actor_id", "at"),
        Index("ix_kernel_audit_event_target", "target_type", "target_id", "at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    actor_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    subject_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    action: Mapped[str] = mapped_column(String(64))
    result: Mapped[str] = mapped_column(String(16))
    #: `<owner>.<entity>` and the thing's id as text, such as `blog.post`, `42`.
    target_type: Mapped[str | None] = mapped_column(String(64))
    target_id: Mapped[str | None] = mapped_column(String(64))
    ip: Mapped[str | None] = mapped_column(INET)
    user_agent: Mapped[str] = mapped_column(String(300), server_default=text("''"))
    details: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))


class Notification(Base):
    """A notice in the site's list for one person (kernel.notifications,
    decision 0038): its title is its email template's subject, rendered.
    Kept 90 days after it's read and a year at most (`kernel.prune_notifications`)."""

    __tablename__ = "kernel_notification"
    __table_args__ = (
        Index("ix_kernel_notification_user", "user_id", "created_at"),
        Index(
            "ix_kernel_notification_unread",
            "user_id",
            postgresql_where=text("read_at IS NULL"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("auth_user.id", ondelete="CASCADE")
    )
    key: Mapped[str] = mapped_column(String(100))
    title: Mapped[str] = mapped_column(String(255))
    link: Mapped[str | None] = mapped_column(String(500))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class NotificationPreference(Base):
    """A person's choice for one key, once it differs from the module's
    default (kernel.notifications)."""

    __tablename__ = "kernel_notification_preference"

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("auth_user.id", ondelete="CASCADE"), primary_key=True
    )
    key: Mapped[str] = mapped_column(String(100), primary_key=True)
    in_site: Mapped[bool] = mapped_column(Boolean)
    email: Mapped[bool] = mapped_column(Boolean)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class ModerationCase(Base):
    """One reported thing (kernel.moderation, decision 0039): open until staff
    act on it, with the excerpt as it was when first reported. At most one
    case per thing is open. People's ids stay plain, as in the audit log.
    Closed cases go after AUDIT_KEEP_DAYS (`kernel.prune_moderation`)."""

    __tablename__ = "kernel_moderation_case"
    __table_args__ = (
        Index(
            "ux_kernel_moderation_case_open",
            "target_type",
            "target_id",
            unique=True,
            postgresql_where=text("status = 'open'"),
        ),
        Index("ix_kernel_moderation_case_queue", "status", "last_report_at"),
        Index("ix_kernel_moderation_case_author", "author_id", "opened_at"),
        Index("ix_kernel_moderation_case_closed", "closed_at"),
        CheckConstraint("source IN ('report', 'filter')", name="source_known"),
        CheckConstraint("status IN ('open', 'actioned', 'dismissed')", name="status_known"),
        CheckConstraint(
            "outcome IN ('dismiss', 'hide', 'delete', 'time_out', 'ban')", name="outcome_known"
        ),
        CheckConstraint(
            "(status = 'open') = (closed_at IS NULL AND outcome IS NULL)",
            name="closed_when_decided",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    #: `<owner>.<entity>` and the thing's id as text: a kind a module declares.
    target_type: Mapped[str] = mapped_column(String(64))
    target_id: Mapped[str] = mapped_column(String(64))
    #: `report` (a person reported it) or `filter` (the filters held it).
    source: Mapped[str] = mapped_column(String(8))
    status: Mapped[str] = mapped_column(String(16), server_default=text("'open'"))
    author_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    excerpt: Mapped[str] = mapped_column(String(1000))
    link: Mapped[str | None] = mapped_column(String(500))
    #: The thing in words, as its module said when the case opened: "A comment
    #: on Catalyst" (decision 0078).
    what: Mapped[str | None] = mapped_column(String(200))
    #: A name for an author with no account, such as a guest's (decision 0078).
    author_name: Mapped[str | None] = mapped_column(String(120))
    report_count: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    opened_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    last_report_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    closed_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    #: The action taken: dismiss, hide, delete, time_out or ban.
    outcome: Mapped[str | None] = mapped_column(String(16))


class ModerationReport(Base):
    """One person's report on a case, or the filters' (no reporter). A person
    reports a case once."""

    __tablename__ = "kernel_moderation_report"
    __table_args__ = (
        UniqueConstraint("case_id", "reporter_id"),
        CheckConstraint(
            "reason IN ('spam', 'harassment', 'hate', 'sexual', 'violence', 'self_harm', "
            "'illegal', 'other', 'filter')",
            name="reason_known",
        ),
        CheckConstraint(
            "(reason = 'filter') = (reporter_id IS NULL)", name="filter_has_no_reporter"
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    case_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("kernel_moderation_case.id", ondelete="CASCADE")
    )
    reporter_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    reason: Mapped[str] = mapped_column(String(16))
    note: Mapped[str | None] = mapped_column(String(1000))
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class TaxonomyVocabulary(Base):
    """A list of terms that modules declare in their manifests (kernel.taxonomy,
    decision 0052, hook 2). Its row is made the first time it's used, and its
    label and `hierarchical` are kept in step with the manifests."""

    __tablename__ = "kernel_vocabulary"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    key: Mapped[str] = mapped_column(String(40), unique=True)
    label: Mapped[str] = mapped_column(String(60))
    hierarchical: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))


class TaxonomyTerm(Base):
    """One term of a vocabulary, its slug unique in it. A term with children
    isn't deleted: they're moved or deleted first."""

    __tablename__ = "kernel_term"
    __table_args__ = (
        UniqueConstraint("vocabulary_id", "slug"),
        Index("ix_kernel_term_parent_id", "parent_id"),
        CheckConstraint("parent_id IS DISTINCT FROM id", name="not_its_own_parent"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    vocabulary_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("kernel_vocabulary.id", ondelete="CASCADE")
    )
    parent_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("kernel_term.id")
    )
    slug: Mapped[str] = mapped_column(String(80))
    label: Mapped[str] = mapped_column(String(80))
    position: Mapped[int] = mapped_column(Integer, server_default=text("0"))


class TaxonomyTermLink(Base):
    """A term on one thing of a module's. No foreign key to the module's row:
    the module calls `taxonomy.untag_all` when it deletes one."""

    __tablename__ = "kernel_term_link"
    __table_args__ = (Index("ix_kernel_term_link_content", "content_type", "content_id"),)

    term_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("kernel_term.id", ondelete="CASCADE"), primary_key=True
    )
    #: `<id>.<entity>`, a content type the module's manifest lists.
    content_type: Mapped[str] = mapped_column(String(64), primary_key=True)
    content_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)


#: SQLAlchemy reads `regconfig` back from the database as no type at all, and
#: warns: Alembic's checks and the migrations' snapshot need it known.
postgresql_types.ischema_names.setdefault("regconfig", REGCONFIG)

#: The words a document is found by: its title weighted A, its body B, in its
#: language. Postgres keeps it (a stored generated column).
SEARCH_WORDS = (
    "setweight(to_tsvector(language, title), 'A') || setweight(to_tsvector(language, body), 'B')"
)


class SearchDocument(Base):
    """One public thing of a module's, as site search finds it (kernel.search,
    decision 0052, hook 3). No foreign key to the module's row: the kernel
    fills it from the module's `search.py` as the thing is published and
    unpublished, and the module calls `search.index` and `search.remove`
    for content without lifecycle."""

    __tablename__ = "kernel_search_document"
    __table_args__ = (Index("ix_kernel_search_document_tsv", "tsv", postgresql_using="gin"),)

    #: `<id>.<entity>`, a content type the module's manifest lists with `search`.
    content_type: Mapped[str] = mapped_column(String(64), primary_key=True)
    content_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    title: Mapped[str] = mapped_column(String(300))
    body: Mapped[str] = mapped_column(Text, server_default=text("''"))
    #: Where it's shown on the site, such as /blog/jazz.
    path: Mapped[str] = mapped_column(String(500))
    #: The text search configuration its words were read in: SEARCH_LANGUAGE.
    language: Mapped[str] = mapped_column(REGCONFIG)
    tsv: Mapped[Any] = mapped_column(TSVECTOR, Computed(SEARCH_WORDS, persisted=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class Export(Base):
    """A copy of an account's data (hook 7, decision 0052; `kernel.auth.exports`):
    asked for (`queued`), made by the job `kernel.privacy_export` into private
    storage at `storage_key` (`ready`), or given up on its last try
    (`failed`); removed with its file once `expires_at` passes. An account
    deleted meanwhile leaves the row, its `user_id` null, so the prune still
    finds the file (CodeRabbit on #109)."""

    __tablename__ = "kernel_export"
    __table_args__ = (
        CheckConstraint("status IN ('queued', 'ready', 'failed')", name="status_known"),
        Index("ix_kernel_export_user_id", "user_id"),
        Index("ix_kernel_export_expires_at", "expires_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("auth_user.id", ondelete="SET NULL")
    )
    status: Mapped[str] = mapped_column(String(16))
    storage_key: Mapped[str | None] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    #: Seven days after it's asked for, and again after it's made.
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class WritingStyle(Base):
    """A voice the AI's writing help can be asked to write in (decision 0058,
    `kernel.writing`): a name unique in any case, a short description, voice
    rules, phrases to avoid (one a line) and up to three samples. Nothing
    points at a style, so a delete is a delete; the accounts that made and
    last changed it are cleared when they're deleted, and the style stays."""

    __tablename__ = "kernel_writing_style"
    __table_args__ = (
        # Written as Alembic reads Postgres' definition back, so its check sees no change.
        Index("uq_kernel_writing_style_name", text("lower(name::text)"), unique=True),
        Index("ix_kernel_writing_style_created_by_id", "created_by_id"),
        Index("ix_kernel_writing_style_updated_by_id", "updated_by_id"),
        CheckConstraint("char_length(voice_rules) <= 6000", name="voice_rules_fit"),
        CheckConstraint("char_length(avoid) <= 13000", name="avoid_fits"),
        CheckConstraint("cardinality(samples) <= 3", name="samples_fit"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    #: Counted from 1, one more each save that changes something: a save sent
    #: from an older one is refused.
    version: Mapped[int] = mapped_column(Integer)
    name: Mapped[str] = mapped_column(String(80))
    description: Mapped[str] = mapped_column(String(200))
    voice_rules: Mapped[str] = mapped_column(Text)
    #: One phrase a line, trimmed, without blanks or repeats in any case.
    avoid: Mapped[str] = mapped_column(Text)
    #: In the order they were given, each at most 8,000 characters.
    samples: Mapped[list[str]] = mapped_column(ARRAY(Text))
    created_by_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("auth_user.id", ondelete="SET NULL")
    )
    updated_by_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("auth_user.id", ondelete="SET NULL")
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


# Auth's tables live in kernel.auth.models; importing them here puts every
# kernel table in Base.metadata for Alembic and the model checks. Last, since
# auth's models import the audit log's from here.
from kernel.auth import models as _auth_models  # noqa: E402, F401


class Upload(Base):
    """A file a browser is sending straight to the bucket (decision 0080,
    `kernel.uploads`): which module's, for which key, of what type and size,
    in which bucket, by whom, and until when its ticket holds. The browser's
    PUT lands on the ticket's own key (`uploads.holding_key`); `finish` copies
    it to `key` and spends the ticket (`finished_at`), as `cancel` does. A big
    file may go in parts of `part_size` bytes instead (decision 0115), which
    `finish` joins at `key`. The ticket stays until `expires_at`, as its link may still be used, and
    `kernel.prune_uploads` then deletes it and whatever its own key holds. An
    account deleted meanwhile leaves the ticket, its owner null, so the prune
    still finds the file."""

    __tablename__ = "kernel_upload"
    __table_args__ = (
        CheckConstraint("size > 0", name="size_positive"),
        CheckConstraint(
            "(parts_id IS NULL AND part_size IS NULL)"
            " OR (parts_id IS NOT NULL AND part_size IS NOT NULL AND part_size > 0)",
            name="parts_whole",
        ),
        Index("ix_kernel_upload_expires_at", "expires_at"),
        Index("ix_kernel_upload_uploaded_by", "uploaded_by"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    module: Mapped[str] = mapped_column(String(40))
    key: Mapped[str] = mapped_column(String(512), unique=True)
    content_type: Mapped[str] = mapped_column(String(127))
    size: Mapped[int] = mapped_column(BigInteger)
    public: Mapped[bool] = mapped_column(Boolean)
    uploaded_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("auth_user.id", ondelete="SET NULL")
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    #: The store's id for a file sent in parts, and each part's size but the
    #: last's; both null for one PUT.
    parts_id: Mapped[str | None] = mapped_column(Text, default=None)
    part_size: Mapped[int | None] = mapped_column(Integer, default=None)
    #: When `finish` or `cancel` spent it: no more finishing, and its link's
    #: file is the prune's.
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)


class Revision(Base):
    """A thing staff wrote as one save left it (kernel.revisions, decision
    0134, hook 15): its type and id, a number of its own from 1, and the
    fields its editor saves. `fields` is null for a version too big to keep.
    `live` says whether the site showed it when it was saved; `owner_id` is
    the account the thing was, such as a profile's member, whose erasure
    takes its versions with it."""

    __tablename__ = "kernel_revision"
    __table_args__ = (
        UniqueConstraint("type", "thing_id", "number"),
        CheckConstraint("number > 0", name="number_positive"),
        Index("ix_kernel_revision_owner_id", "owner_id"),
        Index("ix_kernel_revision_by_id", "by_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    #: `<module id>.<name>`, as `blog.post`.
    type: Mapped[str] = mapped_column(String(80))
    thing_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    number: Mapped[int] = mapped_column(Integer)
    title: Mapped[str] = mapped_column(String(300))
    #: none_as_null: too big to keep is SQL's NULL, never JSON's null.
    fields: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True))
    live: Mapped[bool] = mapped_column(Boolean)
    owner_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("auth_user.id", ondelete="SET NULL")
    )
    #: Who saved it: null for what stood before anyone was asked, and once
    #: that account is gone.
    by_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("auth_user.id", ondelete="SET NULL")
    )
    #: Its first save, from which one person's saves are one version for 10
    #: minutes, and its last. The first is null once no later save may join it:
    #: it was brought back, or the site has shown it.
    began_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class Trash(Base):
    """A thing staff deleted, held until `until` (kernel.revisions, decision
    0134, hook 15). Its module's rows are gone; `fields` is what its editor
    saved and `aside` what else making it again needs (when it first went
    live), so nothing that reads the module's tables has to know. `holds`
    names it and each thing in it another module may keep something about,
    as `<type>:<id>`: a release and its tracks."""

    __tablename__ = "kernel_trash"
    __table_args__ = (
        UniqueConstraint("type", "thing_id"),
        Index("ix_kernel_trash_until", "until"),
        Index("ix_kernel_trash_at", "at", "id"),
        Index("ix_kernel_trash_holds", "holds", postgresql_using="gin"),
        Index("ix_kernel_trash_owner_id", "owner_id"),
        Index("ix_kernel_trash_by_id", "by_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    type: Mapped[str] = mapped_column(String(80))
    thing_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    title: Mapped[str] = mapped_column(String(300))
    fields: Mapped[dict[str, Any]] = mapped_column(JSONB)
    aside: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))
    holds: Mapped[list[str]] = mapped_column(ARRAY(Text))
    #: Whether the site showed it when it was deleted.
    live: Mapped[bool] = mapped_column(Boolean)
    owner_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("auth_user.id", ondelete="SET NULL")
    )
    by_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("auth_user.id", ondelete="SET NULL")
    )
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    until: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class CopyMark(Base):
    """What makes a database a test copy's (decision 0168, `kernel.copies`): one row, in a
    copy alone. It came with the data, so a copy knows what it is whatever its host's
    variables say."""

    __tablename__ = "kernel_copy_mark"
    __table_args__ = (one_row_only("kernel_copy_mark"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    #: The live site's own host, such as `example.com`.
    of: Mapped[str] = mapped_column(String(255))
    made_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    #: The live site's buckets, each as `copies.bucket` makes it: never its name.
    buckets: Mapped[list[str]] = mapped_column(ARRAY(String(64)))

"""The media library's tables (`dev plans/contracts/media.md` §3).

`media_image` is one image of the library: its file is in the kernel's public
bucket at `media/<id>/<file_version>.<ext>`, with its smaller copies beside it
(`pictures.WIDTHS`), and the row says what it is and what it means. A replace
gives it a new `version` under the same id, so every page that places it shows
the new file. `media_use` is where a module placed one (`public.use`): the
image can't be deleted while any is left.
"""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (
    CHAR,
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Sequence,
    String,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from kernel import Base

#: Each replace's file version, never one given before, even by a try that
#: rolled back: its cleanup can't take a later try's files (CodeRabbit on #116).
FILE_VERSIONS = Sequence("media_file_version_seq", start=2, metadata=Base.metadata)
#: The longest alt text, as VybeSite's library has it.
MAX_ALT = 250
#: The longest file name kept as a label.
MAX_FILENAME = 150
#: The longest use key, label and link a module may record.
MAX_OWNER = 200
MAX_LABEL = 200
MAX_LINK = 500


class MediaImage(Base):
    __tablename__ = "media_image"
    __table_args__ = (
        CheckConstraint(
            "content_type IN ('image/png', 'image/jpeg', 'image/webp')", name="content_type_known"
        ),
        # Read aloud: one line, no control character. The line breaks above
        # U+007F by number, since only some databases' ctype counts them.
        CheckConstraint(
            "alt !~ '[[:cntrl:]]' AND strpos(alt, chr(133)) = 0 AND strpos(alt, chr(8232)) = 0 "
            "AND strpos(alt, chr(8233)) = 0",
            name="alt_one_line",
        ),
        # A picture that is only decoration says nothing.
        CheckConstraint(
            "NOT decorative OR alt IS NULL OR btrim(alt) = ''", name="decorative_unsaid"
        ),
        CheckConstraint("version >= 1 AND file_version >= 1", name="versions_positive"),
        Index("ix_media_image_created_at", "created_at"),
        Index("ix_media_image_uploaded_by", "uploaded_by"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    #: The row's edits: one more on each change, sent back with the next so two never cross.
    version: Mapped[int] = mapped_column(Integer, default=1)
    #: Which file is the image's now, in its keys: 1, then one more on each replace.
    file_version: Mapped[int] = mapped_column(Integer, default=1)
    content_type: Mapped[str] = mapped_column(String(20))
    #: Of our encoding: the same image uploaded again is found by this, not stored twice.
    sha256: Mapped[str] = mapped_column(String(64), unique=True)
    width: Mapped[int] = mapped_column(Integer)
    height: Mapped[int] = mapped_column(Integer)
    #: The length of the stored file. Not `bytes`, which would hide the builtin.
    byte_count: Mapped[int] = mapped_column("bytes", Integer)
    #: The name it was uploaded with, cleaned: a label for people, never part of a key.
    filename: Mapped[str] = mapped_column(String(MAX_FILENAME))
    #: What a screen reader says of it, wherever it's placed; none until typed.
    alt: Mapped[str | None] = mapped_column(String(MAX_ALT))
    #: Only decoration: drawn with empty alt text, so screen readers skip it.
    decorative: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    #: Who uploaded it; cleared when their account goes, and the image stays the site's.
    uploaded_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("auth_user.id", ondelete="SET NULL")
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class MediaUse(Base):
    """Where a module placed an image: `owner` is the using thing's key,
    `<module>.<type>:<id>`, `label` names it for people and `link` goes to it."""

    __tablename__ = "media_use"
    __table_args__ = (UniqueConstraint("image_id", "owner", name="uq_media_use_image_id_owner"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    image_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("media_image.id", ondelete="RESTRICT")
    )
    owner: Mapped[str] = mapped_column(String(MAX_OWNER), index=True)
    label: Mapped[str] = mapped_column(String(MAX_LABEL))
    link: Mapped[str] = mapped_column(String(MAX_LINK))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


#: The video types taken, by their content type: (extension, name for people).
VIDEO_TYPES = {"video/mp4": ("mp4", "MP4"), "video/webm": ("webm", "WebM")}
#: The longest title a video may have.
MAX_TITLE = 200
#: A YouTube link as an admin may type it, and its video's id.
MAX_YOUTUBE_URL = 500


class MediaVideo(Base):
    """One uploaded video (`dev plans/contracts/video-and-players.md` §3): its
    file in the public bucket at `media/videos/<id>/<uuid>.<mp4|webm>` (a
    replaced one's name starts `replace-`), its
    first frame beside it as `frame-<n>-<width>.webp` with smaller copies,
    and its captions as `text/vtt`. A poster picked from Images is a use of
    that image (`media_use`), so the image can't go while the video shows it."""

    __tablename__ = "media_video"
    __table_args__ = (
        CheckConstraint("content_type IN ('video/mp4', 'video/webm')", name="content_type_known"),
        CheckConstraint("version >= 1", name="version_positive"),
        CheckConstraint(
            "duration_ms > 0 AND width > 0 AND height > 0 AND bytes > 0", name="measures_positive"
        ),
        CheckConstraint("char_length(btrim(title)) BETWEEN 1 AND 200", name="title_given"),
        CheckConstraint("(youtube_url IS NULL) = (youtube_id IS NULL)", name="youtube_link_and_id"),
        CheckConstraint(
            "frame_version IS NULL OR frame_version >= 1", name="frame_version_positive"
        ),
        Index("ix_media_video_created_at", "created_at"),
        Index("ix_media_video_uploaded_by", "uploaded_by"),
        Index("ix_media_video_poster_image_id", "poster_image_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    #: The row's edits: one more on each change, sent back with the next so two never cross.
    version: Mapped[int] = mapped_column(Integer, default=1)
    #: Where its file is in the public bucket.
    key: Mapped[str] = mapped_column(String(512), unique=True)
    content_type: Mapped[str] = mapped_column(String(20))
    #: The length of the file. Not `bytes`, which would hide the builtin.
    byte_count: Mapped[int] = mapped_column("bytes", BigInteger)
    duration_ms: Mapped[int] = mapped_column(Integer)
    width: Mapped[int] = mapped_column(Integer)
    height: Mapped[int] = mapped_column(Integer)
    #: The name it was uploaded with, cleaned: a label for people, never part of a key.
    filename: Mapped[str] = mapped_column(String(MAX_FILENAME))
    title: Mapped[str] = mapped_column(String(MAX_TITLE))
    #: A picture from Images shown before it plays, instead of its first frame.
    poster_image_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("media_image.id", ondelete="RESTRICT")
    )
    #: Which first frame is the video's now, in its keys; None while it has none.
    frame_version: Mapped[int | None] = mapped_column(Integer)
    captions_key: Mapped[str | None] = mapped_column(String(512))
    #: YouTube's watch address for the same video, and its id: both or neither.
    youtube_url: Mapped[str | None] = mapped_column(String(MAX_YOUTUBE_URL))
    youtube_id: Mapped[str | None] = mapped_column(CHAR(11))
    #: Who uploaded it; cleared when their account goes, and the video stays the site's.
    uploaded_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("auth_user.id", ondelete="SET NULL")
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

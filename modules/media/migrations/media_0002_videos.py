"""media 0.2.0's videos (`dev plans/contracts/video-and-players.md` §3, decision
0083): `media_video`, one row per uploaded video, its file, first frame and
captions in the kernel's public bucket. Admins and editors are granted
`media.video.upload` and `media.video.manage`; an owner holds every permission.

Revision ID: media_0002
Revises: media_0001
Create Date: 2026-11-30
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "media_0002"
down_revision: str | Sequence[str] | None = "media_0001"
branch_labels: str | Sequence[str] | None = None
# The kernel's upload tickets (decision 0080), which a video's upload is finished from.
depends_on: str | Sequence[str] | None = "kernel_0017"

# True when this migration drops or rewrites data: the CLI asks before running it
# (SPEC.md section 10). Upgrading adds one empty table and two grants.
destructive = False

PERMISSIONS = ("media.video.upload", "media.video.manage")
ROLES = ("admin", "editor")

_grants = sa.table(
    "auth_role_permission", sa.column("role_id", sa.String), sa.column("permission", sa.String)
)


def upgrade() -> None:
    op.create_table(
        "media_video",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("key", sa.String(length=512), nullable=False),
        sa.Column("content_type", sa.String(length=20), nullable=False),
        sa.Column("bytes", sa.BigInteger(), nullable=False),
        sa.Column("duration_ms", sa.Integer(), nullable=False),
        sa.Column("width", sa.Integer(), nullable=False),
        sa.Column("height", sa.Integer(), nullable=False),
        sa.Column("filename", sa.String(length=150), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("poster_image_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("frame_version", sa.Integer(), nullable=True),
        sa.Column("captions_key", sa.String(length=512), nullable=True),
        sa.Column("youtube_url", sa.String(length=500), nullable=True),
        sa.Column("youtube_id", sa.CHAR(length=11), nullable=True),
        sa.Column("uploaded_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "content_type IN ('video/mp4', 'video/webm')",
            name=op.f("ck_media_video_content_type_known"),
        ),
        sa.CheckConstraint("version >= 1", name=op.f("ck_media_video_version_positive")),
        sa.CheckConstraint(
            "duration_ms > 0 AND width > 0 AND height > 0 AND bytes > 0",
            name=op.f("ck_media_video_measures_positive"),
        ),
        sa.CheckConstraint(
            "char_length(btrim(title)) BETWEEN 1 AND 200", name=op.f("ck_media_video_title_given")
        ),
        sa.CheckConstraint(
            "(youtube_url IS NULL) = (youtube_id IS NULL)",
            name=op.f("ck_media_video_youtube_link_and_id"),
        ),
        sa.CheckConstraint(
            "frame_version IS NULL OR frame_version >= 1",
            name=op.f("ck_media_video_frame_version_positive"),
        ),
        sa.ForeignKeyConstraint(
            ["poster_image_id"],
            ["media_image.id"],
            name=op.f("fk_media_video_poster_image_id_media_image"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["uploaded_by"],
            ["auth_user.id"],
            name=op.f("fk_media_video_uploaded_by_auth_user"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_media_video")),
        sa.UniqueConstraint("key", name=op.f("uq_media_video_key")),
    )
    op.create_index("ix_media_video_created_at", "media_video", ["created_at"])
    op.create_index("ix_media_video_uploaded_by", "media_video", ["uploaded_by"])
    op.create_index("ix_media_video_poster_image_id", "media_video", ["poster_image_id"])
    op.bulk_insert(
        _grants,
        [{"role_id": role, "permission": key} for key in PERMISSIONS for role in ROLES],
    )


def downgrade() -> None:
    op.execute(sa.delete(_grants).where(_grants.c.permission.in_(PERMISSIONS)))
    op.drop_index("ix_media_video_poster_image_id", table_name="media_video")
    op.drop_index("ix_media_video_uploaded_by", table_name="media_video")
    op.drop_index("ix_media_video_created_at", table_name="media_video")
    op.drop_table("media_video")

"""licensing (`dev plans/contracts/licensing.md` §3 and §4, decision 0118): beats
with the kernel's lifecycle columns, their files, prices and shares; the
versioned licenses and agreements; what was sold; and the licenses asked for.
The owner's three licenses (2026-12-28) are here to start from, with no cap on
use, and the two agreements as skeletons a lawyer finishes: neither is active,
so nothing sells. Admins are granted all five permissions, editors
`licensing.work.manage` and `licensing.request.manage`; an owner holds all.

Revision ID: licensing_0001
Revises:
Create Date: 2026-12-28
"""

from collections.abc import Sequence
from datetime import UTC, datetime

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "licensing_0001"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = ("licensing",)
#: payments (its checkouts) and media (a cover's use), and through them the
#: kernel's taxonomy and search: the downgrade takes back what beats left there.
depends_on: str | Sequence[str] | None = ("payments_0001", "media_0002")

# True when this migration drops or rewrites data: the CLI asks before running it
# (SPEC.md section 10). Upgrading adds tables, five starting rows and grants.
destructive = False

GRANTS = (
    ("licensing.work.manage", "admin"),
    ("licensing.work.manage", "editor"),
    ("licensing.tier.manage", "admin"),
    ("licensing.license.manage", "admin"),
    ("licensing.request.manage", "admin"),
    ("licensing.request.manage", "editor"),
    ("licensing.license.read", "admin"),
)
PERMISSIONS = (
    "licensing.work.add",
    "licensing.work.manage",
    "licensing.tier.manage",
    "licensing.license.read",
    "licensing.license.manage",
    "licensing.request.manage",
)

LEASE = """## Parties
This agreement is between {{ licensor }} ("Licensor") and {{ licensee_name }}, performing as {{ artist_name }} ("Licensee").

## Work
"{{ work_title }}", produced by {{ producers }}.

## License
{{ tier }}, {{ exclusive }}. Files: {{ files }}. Price: {{ price }}.
[LAWYER: the non-exclusive grant, which stands if an exclusive license is sold later.]

## Use
This license sets no limit on streams, copies sold, music videos or performances.
Film, television, advertising and games need a license of their own: ask through the request form.
[LAWYER: confirm these two lines, and word the restrictions: resale of the beat, samples, Content ID.]

## Term
[LAWYER: the term. The licenses are sold with no end date.]

## Credit
The Licensee credits the work as "{{ credit_line }}".

## Ownership and publishing
Writing shares: {{ splits }}.
[LAWYER: who owns the master and the composition, and how the shares are registered.]

## Refunds and ending
[LAWYER: a refund in full ends this license. Word that, and any other way it ends.]

## Law
[LAWYER: the governing law and where disputes are heard.]
"""

EXCLUSIVE = """## Parties
This agreement is between {{ licensor }} ("Licensor") and {{ licensee_name }}, performing as {{ artist_name }} ("Licensee").

## Work
"{{ work_title }}", produced by {{ producers }}.

## License
{{ tier }}, {{ exclusive }}. Files: {{ files }}. Price: {{ price }}.
[LAWYER: the exclusive grant. Licenses sold before this one stand, and this agreement must say so.]

## Use
This license sets no limit on streams, copies sold, music videos or performances.
Film, television, advertising and games need a license of their own: ask through the request form.
[LAWYER: confirm these two lines, and word the restrictions: resale of the beat, samples, Content ID.]

## Term
[LAWYER: the term. The licenses are sold with no end date.]

## Credit
The Licensee credits the work as "{{ credit_line }}".

## Ownership and publishing
Writing shares: {{ splits }}.
[LAWYER: who owns the master and the composition, and how the shares are registered.]

## Refunds and ending
[LAWYER: a refund in full ends this license. Word that, and any other way it ends.]

## Law
[LAWYER: the governing law and where disputes are heard.]
"""

#: (id, key, name, price, per_work, files, exclusive, template, position)
TIERS = (
    (
        "6c1c0e52-0118-4000-8000-000000000001",
        "basic",
        "Basic",
        4999,
        False,
        ["wav"],
        False,
        "lease",
        0,
    ),
    (
        "6c1c0e52-0118-4000-8000-000000000002",
        "premium",
        "Premium",
        9999,
        False,
        ["wav", "stems"],
        False,
        "lease",
        1,
    ),
    (
        "6c1c0e52-0118-4000-8000-000000000003",
        "exclusive",
        "Exclusive",
        49900,
        True,
        ["wav", "stems", "mp3"],
        True,
        "exclusive",
        2,
    ),
)
TEMPLATES = (
    ("6c1c0e52-0118-4000-8000-000000000011", "lease", LEASE),
    ("6c1c0e52-0118-4000-8000-000000000012", "exclusive", EXCLUSIVE),
)
SEEDED = datetime(2026, 12, 28, tzinfo=UTC)

_grants = sa.table(
    "auth_role_permission", sa.column("role_id", sa.String), sa.column("permission", sa.String)
)
_tier = sa.table(
    "licensing_tier",
    sa.column("id", sa.UUID),
    sa.column("key", sa.String),
    sa.column("version", sa.Integer),
    sa.column("name", sa.String),
    sa.column("price", sa.Integer),
    sa.column("per_work", sa.Boolean),
    sa.column("files", postgresql.ARRAY(sa.String)),
    sa.column("exclusive", sa.Boolean),
    sa.column("buyer_share", sa.SmallInteger),
    sa.column("template_key", sa.String),
    sa.column("position", sa.SmallInteger),
    sa.column("active", sa.Boolean),
    sa.column("created_at", sa.DateTime(timezone=True)),
)
_template = sa.table(
    "licensing_template",
    sa.column("id", sa.UUID),
    sa.column("key", sa.String),
    sa.column("version", sa.Integer),
    sa.column("body", sa.Text),
    sa.column("active", sa.Boolean),
    sa.column("created_at", sa.DateTime(timezone=True)),
)


def upgrade() -> None:
    op.create_table(
        "licensing_template",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("key", sa.String(length=40), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False),
        sa.Column("created_by", sa.UUID(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "char_length(body) <= 60000", name=op.f("ck_licensing_template_body_length")
        ),
        sa.CheckConstraint("version >= 1", name=op.f("ck_licensing_template_version_positive")),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["auth_user.id"],
            name=op.f("fk_licensing_template_created_by_auth_user"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_licensing_template")),
        sa.UniqueConstraint("key", "version", name=op.f("uq_licensing_template_key")),
    )
    op.create_index(
        "ix_licensing_template_created_by", "licensing_template", ["created_by"], unique=False
    )
    op.create_index(
        "uq_licensing_template_active",
        "licensing_template",
        ["key"],
        unique=True,
        postgresql_where=sa.text("active"),
    )
    op.create_table(
        "licensing_tier",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("key", sa.String(length=40), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=60), nullable=False),
        sa.Column("price", sa.Integer(), nullable=False),
        sa.Column("per_work", sa.Boolean(), nullable=False),
        sa.Column("files", postgresql.ARRAY(sa.String(length=10)), nullable=False),
        sa.Column("exclusive", sa.Boolean(), nullable=False),
        sa.Column("buyer_share", sa.SmallInteger(), nullable=False),
        sa.Column("template_key", sa.String(length=40), nullable=False),
        sa.Column("position", sa.SmallInteger(), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False),
        sa.Column("created_by", sa.UUID(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "buyer_share BETWEEN 0 AND 100", name=op.f("ck_licensing_tier_buyer_share_range")
        ),
        sa.CheckConstraint("cardinality(files) >= 1", name=op.f("ck_licensing_tier_has_files")),
        sa.CheckConstraint(
            "price BETWEEN 1 AND 99999999", name=op.f("ck_licensing_tier_price_range")
        ),
        sa.CheckConstraint("version >= 1", name=op.f("ck_licensing_tier_version_positive")),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["auth_user.id"],
            name=op.f("fk_licensing_tier_created_by_auth_user"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_licensing_tier")),
        sa.UniqueConstraint("key", "version", name=op.f("uq_licensing_tier_key")),
    )
    op.create_index("ix_licensing_tier_created_by", "licensing_tier", ["created_by"], unique=False)
    op.create_index(
        "uq_licensing_tier_active",
        "licensing_tier",
        ["key"],
        unique=True,
        postgresql_where=sa.text("active"),
    )
    op.create_table(
        "licensing_work",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("slug", sa.String(length=120), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("bpm", sa.SmallInteger(), nullable=True),
        sa.Column("key", sa.String(length=20), nullable=True),
        sa.Column("cover_id", sa.UUID(), nullable=True),
        sa.Column("owner_id", sa.UUID(), nullable=True),
        sa.Column("sold_exclusive_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("held_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("held_by", sa.UUID(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(length=16), server_default="draft", nullable=False),
        sa.Column("publish_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("btrim(title) <> ''", name=op.f("ck_licensing_work_titled")),
        sa.CheckConstraint(
            "slug ~ '^[a-z0-9]+(-[a-z0-9]+)*$'", name=op.f("ck_licensing_work_slug_rule")
        ),
        sa.CheckConstraint(
            "status IN ('draft', 'scheduled', 'published') AND (status <> 'scheduled' OR publish_at IS NOT NULL) AND (status <> 'published' OR published_at IS NOT NULL)",
            name=op.f("ck_licensing_work_lifecycle"),
        ),
        sa.CheckConstraint(
            "(held_until IS NULL) = (held_by IS NULL)", name=op.f("ck_licensing_work_hold_whole")
        ),
        sa.CheckConstraint("bpm BETWEEN 20 AND 400", name=op.f("ck_licensing_work_bpm_range")),
        sa.CheckConstraint("version >= 1", name=op.f("ck_licensing_work_version_positive")),
        sa.ForeignKeyConstraint(
            ["owner_id"],
            ["auth_user.id"],
            name=op.f("fk_licensing_work_owner_id_auth_user"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_licensing_work")),
        sa.UniqueConstraint("slug", name=op.f("uq_licensing_work_slug")),
    )
    op.create_index(
        "ix_licensing_work_due",
        "licensing_work",
        ["publish_at"],
        unique=False,
        postgresql_where=sa.text("status = 'scheduled'"),
    )
    op.create_index(
        "ix_licensing_work_live", "licensing_work", ["status", "published_at"], unique=False
    )
    op.create_index("ix_licensing_work_owner_id", "licensing_work", ["owner_id"], unique=False)
    op.create_table(
        "licensing_file",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("work_id", sa.UUID(), nullable=False),
        sa.Column("format", sa.String(length=10), nullable=False),
        sa.Column("storage_key", sa.String(length=512), nullable=False),
        sa.Column("filename", sa.String(length=150), nullable=False),
        sa.Column("content_type", sa.String(length=255), nullable=False),
        sa.Column("bytes", sa.BigInteger(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "format IN ('preview', 'wav', 'stems', 'mp3')",
            name=op.f("ck_licensing_file_format_known"),
        ),
        sa.CheckConstraint(
            "bytes BETWEEN 1 AND 2147483648", name=op.f("ck_licensing_file_bytes_range")
        ),
        sa.ForeignKeyConstraint(
            ["work_id"],
            ["licensing_work.id"],
            name=op.f("fk_licensing_file_work_id_licensing_work"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_licensing_file")),
        sa.UniqueConstraint("storage_key", name=op.f("uq_licensing_file_storage_key")),
        sa.UniqueConstraint("work_id", "format", name=op.f("uq_licensing_file_work_id")),
    )
    op.create_table(
        "licensing_price",
        sa.Column("work_id", sa.UUID(), nullable=False),
        sa.Column("tier_key", sa.String(length=40), nullable=False),
        sa.Column("amount", sa.Integer(), nullable=False),
        sa.CheckConstraint(
            "amount BETWEEN 1 AND 99999999", name=op.f("ck_licensing_price_amount_range")
        ),
        sa.ForeignKeyConstraint(
            ["work_id"],
            ["licensing_work.id"],
            name=op.f("fk_licensing_price_work_id_licensing_work"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("work_id", "tier_key", name=op.f("pk_licensing_price")),
    )
    op.create_table(
        "licensing_request",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("work_id", sa.UUID(), nullable=True),
        sa.Column("work_title", sa.String(length=200), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("email", sa.String(length=320), nullable=False),
        sa.Column("company", sa.String(length=200), server_default="", nullable=False),
        sa.Column("use", sa.String(length=10), nullable=False),
        sa.Column("project", sa.String(length=200), server_default="", nullable=False),
        sa.Column("budget", sa.String(length=100), server_default="", nullable=False),
        sa.Column("message", sa.Text(), server_default="", nullable=False),
        sa.Column("status", sa.String(length=10), server_default="new", nullable=False),
        sa.Column("held", sa.String(length=40), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "status IN ('new', 'answered', 'closed')",
            name=op.f("ck_licensing_request_status_known"),
        ),
        sa.CheckConstraint(
            "use IN ('film', 'tv', 'ad', 'game', 'other')",
            name=op.f("ck_licensing_request_use_known"),
        ),
        sa.CheckConstraint(
            "char_length(message) <= 5000", name=op.f("ck_licensing_request_message_length")
        ),
        sa.ForeignKeyConstraint(
            ["work_id"],
            ["licensing_work.id"],
            name=op.f("fk_licensing_request_work_id_licensing_work"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_licensing_request")),
    )
    op.create_index("ix_licensing_request_email", "licensing_request", ["email"], unique=False)
    op.create_index(
        "ix_licensing_request_status", "licensing_request", ["status", "created_at"], unique=False
    )
    op.create_index("ix_licensing_request_work_id", "licensing_request", ["work_id"], unique=False)
    op.create_table(
        "licensing_sale",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("status", sa.String(length=10), nullable=False),
        sa.Column("checkout_id", sa.UUID(), nullable=False),
        sa.Column("back_hash", sa.String(length=64), nullable=False),
        sa.Column("work_id", sa.UUID(), nullable=False),
        sa.Column("tier_id", sa.UUID(), nullable=False),
        sa.Column("template_id", sa.UUID(), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=True),
        sa.Column("email", sa.String(length=320), nullable=True),
        sa.Column("legal_name", sa.String(length=200), nullable=True),
        sa.Column("artist_name", sa.String(length=200), nullable=True),
        sa.Column("amount", sa.Integer(), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("live", sa.Boolean(), nullable=False),
        sa.Column("body", sa.Text(), nullable=True),
        sa.Column("body_hash", sa.String(length=64), nullable=False),
        sa.Column("terms", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("accepted_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("accepted_ip", sa.String(length=64), nullable=True),
        sa.Column("accepted_agent", sa.String(length=400), nullable=True),
        sa.Column("forgotten_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "status IN ('pending', 'issued', 'expired', 'lost', 'refunded')",
            name=op.f("ck_licensing_sale_status_known"),
        ),
        sa.ForeignKeyConstraint(
            ["template_id"],
            ["licensing_template.id"],
            name=op.f("fk_licensing_sale_template_id_licensing_template"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tier_id"],
            ["licensing_tier.id"],
            name=op.f("fk_licensing_sale_tier_id_licensing_tier"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["auth_user.id"],
            name=op.f("fk_licensing_sale_user_id_auth_user"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["work_id"],
            ["licensing_work.id"],
            name=op.f("fk_licensing_sale_work_id_licensing_work"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_licensing_sale")),
        sa.UniqueConstraint("back_hash", name=op.f("uq_licensing_sale_back_hash")),
        sa.UniqueConstraint("checkout_id", name=op.f("uq_licensing_sale_checkout_id")),
    )
    op.create_index("ix_licensing_sale_email", "licensing_sale", ["email"], unique=False)
    op.create_index(
        "ix_licensing_sale_template_id", "licensing_sale", ["template_id"], unique=False
    )
    op.create_index("ix_licensing_sale_tier_id", "licensing_sale", ["tier_id"], unique=False)
    op.create_index("ix_licensing_sale_user_id", "licensing_sale", ["user_id"], unique=False)
    op.create_index("ix_licensing_sale_work_id", "licensing_sale", ["work_id"], unique=False)
    op.create_table(
        "licensing_split",
        sa.Column("work_id", sa.UUID(), nullable=False),
        sa.Column("position", sa.SmallInteger(), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("share", sa.SmallInteger(), nullable=False),
        sa.CheckConstraint("btrim(name) <> ''", name=op.f("ck_licensing_split_named")),
        sa.CheckConstraint("share BETWEEN 1 AND 100", name=op.f("ck_licensing_split_share_range")),
        sa.ForeignKeyConstraint(
            ["work_id"],
            ["licensing_work.id"],
            name=op.f("fk_licensing_split_work_id_licensing_work"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("work_id", "position", name=op.f("pk_licensing_split")),
    )
    op.create_table(
        "licensing_license",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("public_id", sa.String(length=24), nullable=False),
        sa.Column("sale_id", sa.UUID(), nullable=False),
        sa.Column("work_id", sa.UUID(), nullable=False),
        sa.Column("work_title", sa.String(length=200), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=True),
        sa.Column("email", sa.String(length=320), nullable=True),
        sa.Column("legal_name", sa.String(length=200), nullable=True),
        sa.Column("artist_name", sa.String(length=200), nullable=True),
        sa.Column("terms", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("files", postgresql.ARRAY(sa.String(length=10)), nullable=False),
        sa.Column("exclusive", sa.Boolean(), nullable=False),
        sa.Column("body", sa.Text(), nullable=True),
        sa.Column("body_hash", sa.String(length=64), nullable=False),
        sa.Column("pdf_key", sa.String(length=512), nullable=True),
        sa.Column("key_hash", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=10), nullable=False),
        sa.Column("issued_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "status IN ('active', 'revoked')", name=op.f("ck_licensing_license_status_known")
        ),
        sa.ForeignKeyConstraint(
            ["sale_id"],
            ["licensing_sale.id"],
            name=op.f("fk_licensing_license_sale_id_licensing_sale"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["auth_user.id"],
            name=op.f("fk_licensing_license_user_id_auth_user"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["work_id"],
            ["licensing_work.id"],
            name=op.f("fk_licensing_license_work_id_licensing_work"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_licensing_license")),
        sa.UniqueConstraint("key_hash", name=op.f("uq_licensing_license_key_hash")),
        sa.UniqueConstraint("public_id", name=op.f("uq_licensing_license_public_id")),
        sa.UniqueConstraint("sale_id", name=op.f("uq_licensing_license_sale_id")),
    )
    op.create_index("ix_licensing_license_email", "licensing_license", ["email"], unique=False)
    op.create_index(
        "ix_licensing_license_issued_at", "licensing_license", ["issued_at"], unique=False
    )
    op.create_index("ix_licensing_license_user_id", "licensing_license", ["user_id"], unique=False)
    op.create_index(
        "uq_licensing_license_one_exclusive",
        "licensing_license",
        ["work_id"],
        unique=True,
        postgresql_where=sa.text("exclusive AND status = 'active'"),
    )

    op.bulk_insert(
        _tier,
        [
            {
                "id": ident,
                "key": key,
                "version": 1,
                "name": name,
                "price": price,
                "per_work": per_work,
                "files": files,
                "exclusive": exclusive,
                "buyer_share": 50,
                "template_key": template,
                "position": position,
                "active": True,
                "created_at": SEEDED,
            }
            for ident, key, name, price, per_work, files, exclusive, template, position in TIERS
        ],
    )
    op.bulk_insert(
        _template,
        [
            {
                "id": ident,
                "key": key,
                "version": 1,
                "body": body,
                "active": False,
                "created_at": SEEDED,
            }
            for ident, key, body in TEMPLATES
        ],
    )
    op.bulk_insert(_grants, [{"role_id": role, "permission": key} for key, role in GRANTS])


def downgrade() -> None:
    # Every grant of them goes, a custom role's too: without the module, nothing declares them.
    op.execute(sa.delete(_grants).where(_grants.c.permission.in_(PERMISSIONS)))
    # What the beats left in the kernel's tables and media's, which hold no
    # foreign key to them.
    op.execute("DELETE FROM kernel_term_link WHERE content_type = 'licensing.work'")
    op.execute("DELETE FROM kernel_search_document WHERE content_type = 'licensing.work'")
    op.execute("DELETE FROM media_use WHERE owner LIKE 'licensing.work:%'")
    op.drop_index(
        "uq_licensing_license_one_exclusive",
        table_name="licensing_license",
        postgresql_where=sa.text("exclusive AND status = 'active'"),
    )
    op.drop_index("ix_licensing_license_user_id", table_name="licensing_license")
    op.drop_index("ix_licensing_license_issued_at", table_name="licensing_license")
    op.drop_index("ix_licensing_license_email", table_name="licensing_license")
    op.drop_table("licensing_license")
    op.drop_table("licensing_split")
    op.drop_index("ix_licensing_sale_work_id", table_name="licensing_sale")
    op.drop_index("ix_licensing_sale_user_id", table_name="licensing_sale")
    op.drop_index("ix_licensing_sale_tier_id", table_name="licensing_sale")
    op.drop_index("ix_licensing_sale_template_id", table_name="licensing_sale")
    op.drop_index("ix_licensing_sale_email", table_name="licensing_sale")
    op.drop_table("licensing_sale")
    op.drop_index("ix_licensing_request_work_id", table_name="licensing_request")
    op.drop_index("ix_licensing_request_status", table_name="licensing_request")
    op.drop_index("ix_licensing_request_email", table_name="licensing_request")
    op.drop_table("licensing_request")
    op.drop_table("licensing_price")
    op.drop_table("licensing_file")
    op.drop_index("ix_licensing_work_owner_id", table_name="licensing_work")
    op.drop_index("ix_licensing_work_live", table_name="licensing_work")
    op.drop_index(
        "ix_licensing_work_due",
        table_name="licensing_work",
        postgresql_where=sa.text("status = 'scheduled'"),
    )
    op.drop_table("licensing_work")
    op.drop_index(
        "uq_licensing_tier_active", table_name="licensing_tier", postgresql_where=sa.text("active")
    )
    op.drop_index("ix_licensing_tier_created_by", table_name="licensing_tier")
    op.drop_table("licensing_tier")
    op.drop_index(
        "uq_licensing_template_active",
        table_name="licensing_template",
        postgresql_where=sa.text("active"),
    )
    op.drop_index("ix_licensing_template_created_by", table_name="licensing_template")
    op.drop_table("licensing_template")

"""shop (`dev plans/contracts/marketplace.md` §3, decision 0087): products with
the kernel's lifecycle columns, their variants, pictures and shipping rates,
and orders with their lines. Categories, tags, search documents and the
pictures' uses live in the kernel's tables and media's, and an order's
checkout in payments', so this depends on them. Admins and editors are
granted `shop.product.manage`, admins `shop.order.manage`; an owner holds
every permission.

Revision ID: shop_0001
Revises:
Create Date: 2026-12-04
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

from kernel import lifecycle

revision: str = "shop_0001"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = ("shop",)
#: payments (its checkouts) and media (the pictures' uses), and through them the
#: kernel's taxonomy and search: the downgrade takes back what products left there.
depends_on: str | Sequence[str] | None = ("payments_0001", "media_0002")

# True when this migration drops or rewrites data: the CLI asks before running it
# (SPEC.md section 10). Upgrading adds empty tables, a sequence and three grants.
destructive = False

GRANTS = (
    ("shop.product.manage", "admin"),
    ("shop.product.manage", "editor"),
    ("shop.order.manage", "admin"),
)
PERMISSIONS = ("shop.product.manage", "shop.order.manage")
SLUG_RULE = "~ '^[a-z0-9]+(-[a-z0-9]+)*$'"

_grants = sa.table(
    "auth_role_permission", sa.column("role_id", sa.String), sa.column("permission", sa.String)
)


def upgrade() -> None:
    op.create_table(
        "shop_product",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("slug", sa.String(length=120), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("line", sa.String(length=200), server_default="", nullable=False),
        sa.Column("description_md", sa.Text(), server_default="", nullable=False),
        sa.Column("description_html", sa.Text(), server_default="", nullable=False),
        sa.Column("about_type", sa.String(length=80), nullable=True),
        sa.Column("about_id", sa.UUID(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        *lifecycle.columns(),
        sa.CheckConstraint(f"slug {SLUG_RULE}", name=op.f("ck_shop_product_slug_rule")),
        sa.CheckConstraint("btrim(title) <> ''", name=op.f("ck_shop_product_titled")),
        sa.CheckConstraint(
            "char_length(description_md) <= 20000",
            name=op.f("ck_shop_product_description_length"),
        ),
        sa.CheckConstraint(
            "(about_type IS NULL) = (about_id IS NULL)", name=op.f("ck_shop_product_about_whole")
        ),
        sa.CheckConstraint("version >= 1", name=op.f("ck_shop_product_version_positive")),
        sa.CheckConstraint(lifecycle.RULE, name=op.f("ck_shop_product_lifecycle")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_shop_product")),
        sa.UniqueConstraint("slug", name=op.f("uq_shop_product_slug")),
    )
    op.create_index("ix_shop_product_live", "shop_product", ["status", "published_at"])
    op.create_index("ix_shop_product_updated_at", "shop_product", ["updated_at"])
    op.create_index("ix_shop_product_about", "shop_product", ["about_type", "about_id"])
    op.create_index(
        "ix_shop_product_due",
        "shop_product",
        ["publish_at"],
        postgresql_where=sa.text("status = 'scheduled'"),
    )

    op.create_table(
        "shop_variant",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("product_id", sa.UUID(), nullable=False),
        sa.Column("label", sa.String(length=120), nullable=False),
        sa.Column("price", sa.Integer(), nullable=False),
        sa.Column("stock", sa.Integer(), nullable=True),
        sa.Column("held", sa.Integer(), server_default="0", nullable=False),
        sa.Column("preorder", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("ships", sa.Boolean(), server_default="true", nullable=False),
        sa.Column(
            "delivers", postgresql.JSONB(astext_type=sa.Text()), server_default="[]", nullable=False
        ),
        sa.Column("position", sa.SmallInteger(), nullable=False),
        sa.CheckConstraint("btrim(label) <> ''", name=op.f("ck_shop_variant_labelled")),
        sa.CheckConstraint(
            "price > 0 AND price <= 99999999", name=op.f("ck_shop_variant_price_range")
        ),
        sa.CheckConstraint(
            "stock IS NULL OR stock BETWEEN 0 AND 1000000", name=op.f("ck_shop_variant_stock_range")
        ),
        sa.CheckConstraint("held >= 0", name=op.f("ck_shop_variant_held_positive")),
        sa.CheckConstraint(
            "stock IS NULL OR held <= stock", name=op.f("ck_shop_variant_held_in_stock")
        ),
        sa.CheckConstraint(
            "jsonb_typeof(delivers) = 'array' AND jsonb_array_length(delivers) <= 10",
            name=op.f("ck_shop_variant_delivers_list"),
        ),
        sa.ForeignKeyConstraint(
            ["product_id"],
            ["shop_product.id"],
            name=op.f("fk_shop_variant_product_id_shop_product"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_shop_variant")),
    )
    op.create_index("ix_shop_variant_product_id", "shop_variant", ["product_id", "position"])

    op.create_table(
        "shop_product_image",
        sa.Column("product_id", sa.UUID(), nullable=False),
        sa.Column("image_id", sa.UUID(), nullable=False),
        sa.Column("position", sa.SmallInteger(), nullable=False),
        sa.ForeignKeyConstraint(
            ["product_id"],
            ["shop_product.id"],
            name=op.f("fk_shop_product_image_product_id_shop_product"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("product_id", "image_id", name=op.f("pk_shop_product_image")),
    )

    op.create_table(
        "shop_rate",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("label", sa.String(length=120), nullable=False),
        sa.Column("amount", sa.Integer(), nullable=False),
        sa.Column("countries", postgresql.ARRAY(sa.String(length=2)), nullable=False),
        sa.Column("min_days", sa.SmallInteger(), nullable=False),
        sa.Column("max_days", sa.SmallInteger(), nullable=False),
        sa.Column("position", sa.SmallInteger(), nullable=False),
        sa.CheckConstraint("btrim(label) <> ''", name=op.f("ck_shop_rate_labelled")),
        sa.CheckConstraint("amount BETWEEN 0 AND 99999999", name=op.f("ck_shop_rate_amount_range")),
        sa.CheckConstraint("cardinality(countries) >= 1", name=op.f("ck_shop_rate_somewhere")),
        sa.CheckConstraint(
            "min_days BETWEEN 1 AND 90 AND max_days BETWEEN min_days AND 90",
            name=op.f("ck_shop_rate_days_range"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_shop_rate")),
    )

    op.execute("CREATE SEQUENCE shop_order_number START WITH 1001")
    op.create_table(
        "shop_order",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column(
            "number",
            sa.Integer(),
            server_default=sa.text("nextval('shop_order_number')"),
            nullable=False,
        ),
        sa.Column("view_hash", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("fulfilment", sa.String(length=16), nullable=False),
        sa.Column("checkout_id", sa.UUID(), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=True),
        sa.Column("email", sa.String(length=320), nullable=True),
        sa.Column("name", sa.String(length=200), nullable=True),
        sa.Column("address", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("rate_label", sa.String(length=120), nullable=True),
        sa.Column("card_last4", sa.String(length=4), nullable=True),
        sa.Column("country", sa.String(length=2), nullable=True),
        sa.Column("live", sa.Boolean(), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("subtotal", sa.Integer(), nullable=True),
        sa.Column("shipping", sa.Integer(), nullable=True),
        sa.Column("tax", sa.Integer(), nullable=True),
        sa.Column("total", sa.Integer(), nullable=True),
        sa.Column("tracking", sa.String(length=200), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("paid_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("receipt_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("shipped_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("refunded_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("refund_asked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("forgotten_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "status IN ('pending', 'paid', 'expired', 'refunded')",
            name=op.f("ck_shop_order_status_known"),
        ),
        sa.CheckConstraint(
            "fulfilment IN ('none', 'to_ship', 'shipped')",
            name=op.f("ck_shop_order_fulfilment_known"),
        ),
        sa.CheckConstraint(
            "(status IN ('pending', 'expired')) = (paid_at IS NULL)",
            name=op.f("ck_shop_order_paid_when_paid"),
        ),
        sa.CheckConstraint(
            "(fulfilment = 'shipped') = (shipped_at IS NOT NULL)",
            name=op.f("ck_shop_order_shipped_when"),
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["auth_user.id"],
            name=op.f("fk_shop_order_user_id_auth_user"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_shop_order")),
        sa.UniqueConstraint("number", name=op.f("uq_shop_order_number")),
        sa.UniqueConstraint("view_hash", name=op.f("uq_shop_order_view_hash")),
        sa.UniqueConstraint("checkout_id", name=op.f("uq_shop_order_checkout_id")),
    )
    op.execute("ALTER SEQUENCE shop_order_number OWNED BY shop_order.number")
    op.create_index("ix_shop_order_listed", "shop_order", ["status", "fulfilment", "created_at"])
    op.create_index("ix_shop_order_user_id", "shop_order", ["user_id"])
    op.create_index("ix_shop_order_email", "shop_order", ["email"])

    op.create_table(
        "shop_order_line",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("order_id", sa.UUID(), nullable=False),
        sa.Column("variant_id", sa.UUID(), nullable=True),
        sa.Column("product_title", sa.String(length=200), nullable=False),
        sa.Column("variant_label", sa.String(length=120), nullable=False),
        sa.Column("unit_price", sa.Integer(), nullable=False),
        sa.Column("quantity", sa.SmallInteger(), nullable=False),
        sa.Column("ships", sa.Boolean(), nullable=False),
        sa.Column("held", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("taken", sa.Integer(), server_default="0", nullable=False),
        sa.Column(
            "delivers", postgresql.JSONB(astext_type=sa.Text()), server_default="[]", nullable=False
        ),
        sa.Column("position", sa.SmallInteger(), nullable=False),
        sa.CheckConstraint(
            "quantity BETWEEN 1 AND 10", name=op.f("ck_shop_order_line_quantity_range")
        ),
        sa.CheckConstraint("unit_price > 0", name=op.f("ck_shop_order_line_price_positive")),
        sa.ForeignKeyConstraint(
            ["order_id"],
            ["shop_order.id"],
            name=op.f("fk_shop_order_line_order_id_shop_order"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["variant_id"],
            ["shop_variant.id"],
            name=op.f("fk_shop_order_line_variant_id_shop_variant"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_shop_order_line")),
    )
    op.create_index("ix_shop_order_line_order_id", "shop_order_line", ["order_id"])
    op.create_index("ix_shop_order_line_variant_id", "shop_order_line", ["variant_id"])

    op.bulk_insert(_grants, [{"role_id": role, "permission": key} for key, role in GRANTS])


def downgrade() -> None:
    # Every grant of them goes, a custom role's too: without the module, nothing declares them.
    op.execute(sa.delete(_grants).where(_grants.c.permission.in_(PERMISSIONS)))
    # What the products left in the kernel's tables and media's, which hold no
    # foreign key to them: their terms, their search documents and their
    # pictures' uses.
    op.execute("DELETE FROM kernel_term_link WHERE content_type = 'shop.product'")
    op.execute("DELETE FROM kernel_search_document WHERE content_type = 'shop.product'")
    op.execute("DELETE FROM media_use WHERE owner LIKE 'shop.product:%'")
    op.drop_index("ix_shop_order_line_variant_id", table_name="shop_order_line")
    op.drop_index("ix_shop_order_line_order_id", table_name="shop_order_line")
    op.drop_table("shop_order_line")
    op.drop_index("ix_shop_order_email", table_name="shop_order")
    op.drop_index("ix_shop_order_user_id", table_name="shop_order")
    op.drop_index("ix_shop_order_listed", table_name="shop_order")
    op.drop_table("shop_order")  # its sequence goes with the column that owns it
    op.drop_table("shop_rate")
    op.drop_table("shop_product_image")
    op.drop_index("ix_shop_variant_product_id", table_name="shop_variant")
    op.drop_table("shop_variant")
    op.drop_index("ix_shop_product_due", table_name="shop_product")
    op.drop_index("ix_shop_product_about", table_name="shop_product")
    op.drop_index("ix_shop_product_updated_at", table_name="shop_product")
    op.drop_index("ix_shop_product_live", table_name="shop_product")
    op.drop_table("shop_product")

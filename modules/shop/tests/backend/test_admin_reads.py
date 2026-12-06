"""shop 0.1.1's admin reads, for VM Website's AdminProducts and AdminOrders
boards (`dev plans/contracts/marketplace.md` §2 B): a product's row says who
handles it, whether it ships, its pre-order and its stock; an order's row says
its items in words and whether a member bought it; the list names the oldest
order waiting to ship, for "Ship the oldest"; and an order shows its first
product's picture, as the board's panel draws it."""

from __future__ import annotations

import uuid
from datetime import timedelta
from typing import Any

import pytest
from shop import service
from shop.models import Order, OrderLine, Product, ProductImage, Variant
from sqlalchemy import text

from kernel import Database, Problem, clock

pytestmark = pytest.mark.db


async def _product(database: Database, title: str, *variants: dict[str, Any]) -> uuid.UUID:
    """A draft named `title` with `variants`, each a CD that ships unless it says."""
    now = clock.now() - timedelta(minutes=1)
    product_id = uuid.uuid4()
    async with database.sessions() as db:
        db.add(
            Product(
                id=product_id,
                version=1,
                slug=f"p-{uuid.uuid4().hex[:12]}",
                title=title,
                created_at=now,
                updated_at=now,
                status="draft",
            )
        )
        await db.flush()
        for position, given in enumerate(variants):
            db.add(
                Variant(
                    id=uuid.uuid4(),
                    product_id=product_id,
                    position=position,
                    **{
                        "label": "CD",
                        "price": 1500,
                        "stock": 10,
                        "held": 0,
                        "preorder": False,
                        "ships": True,
                        "delivers": [],
                        **given,
                    },
                )
            )
        await db.commit()
    return product_id


async def _row(database: Database, title: str) -> dict[str, Any]:
    async with database.sessions() as db:
        found = await service.admin_list(db, q=title, category=None, cursor=None, limit=5)
    (row,) = found["items"]
    return row


async def test_a_product_row_says_who_handles_it_whether_it_ships_and_its_stock(
    database: Database, installed: None
) -> None:
    file = {"type": "downloads.file", "id": str(uuid.uuid4())}
    both = f"Both {uuid.uuid4().hex[:8]}"
    await _product(
        database,
        both,
        {"label": "CD", "stock": 3, "held": 1},
        {"label": "Video", "stock": None, "ships": False, "delivers": [file]},
    )
    row = await _row(database, both)
    assert row["handled_by"] == ["shop", "downloads"]
    assert row["ships"] is True
    assert row["preorder"] is False
    assert row["stock"] is None  # the video has no limit
    assert row["available"] is None

    vinyl = f"Vinyl {uuid.uuid4().hex[:8]}"
    await _product(
        database,
        vinyl,
        {"label": "Black", "stock": 5, "held": 2, "preorder": True},
        {"label": "Splatter", "stock": 1},
    )
    row = await _row(database, vinyl)
    assert row["handled_by"] == ["shop"]
    assert row["preorder"] is True
    assert row["stock"] == 6
    assert row["available"] == 4

    video = f"Video {uuid.uuid4().hex[:8]}"
    await _product(
        database, video, {"label": "Download", "stock": None, "ships": False, "delivers": [file]}
    )
    row = await _row(database, video)
    assert row["handled_by"] == ["downloads"]
    assert row["ships"] is False


async def _order(
    database: Database,
    lines: list[tuple[str, str, int, bool]],
    *,
    user_id: uuid.UUID | None = None,
    paid_ago: timedelta | None = timedelta(hours=1),
    fulfilment: str = "to_ship",
    refund_asked: bool = False,
) -> Order:
    """A paid order of `lines` (title, variant's label, quantity, ships)."""
    now = clock.now()
    async with database.sessions() as db:
        order = Order(
            id=uuid.uuid4(),
            view_hash=uuid.uuid4().hex * 2,
            status="paid" if paid_ago is not None else "pending",
            fulfilment=fulfilment,
            checkout_id=uuid.uuid4(),
            user_id=user_id,
            name="Ada Buyer",
            email=f"ada-{uuid.uuid4().hex[:8]}@example.test",
            live=False,
            currency="usd",
            total=4000,
            created_at=now - (paid_ago or timedelta()) - timedelta(minutes=5),
            paid_at=now - paid_ago if paid_ago is not None else None,
            refund_asked_at=now if refund_asked else None,
        )
        db.add(order)
        await db.flush()
        for position, (title, label, quantity, ships) in enumerate(lines):
            db.add(
                OrderLine(
                    id=uuid.uuid4(),
                    order_id=order.id,
                    variant_id=None,
                    product_title=title,
                    variant_label=label,
                    unit_price=1500,
                    quantity=quantity,
                    ships=ships,
                    delivers=[],
                    position=position,
                )
            )
        await db.commit()
        await db.refresh(order)  # its number is the sequence's
        return order


async def _member(database: Database) -> uuid.UUID:
    person = uuid.uuid4()
    async with database.sessions() as db:
        email = f"shop-{person.hex[:12]}@example.test"
        await db.execute(
            text(
                "INSERT INTO auth_user (id, email, email_normal, display_name, created_at)"
                " VALUES (:id, :email, :email, 'Ada', now())"
            ),
            {"id": person, "email": email},
        )
        await db.commit()
    return person


async def _listed(database: Database, order: Order) -> dict[str, Any]:
    async with database.sessions() as db:
        found = await service.orders_page(db, view=None, q=str(order.number), cursor=None, limit=5)
    (row,) = [each for each in found["items"] if each["id"] == str(order.id)]
    return row


async def test_an_order_row_says_its_items_and_whether_a_member_bought_it(
    database: Database, installed: None
) -> None:
    member = await _member(database)
    theirs = await _order(
        database,
        # One line ships and one doesn't: the order ships.
        [("Unified Vibration", "CD", 1, True), ("Badge tee", "M", 2, False)],
        user_id=member,
    )
    row = await _listed(database, theirs)
    assert row["summary"] == "Unified Vibration, CD; 2 \N{MULTIPLICATION SIGN} Badge tee, M"
    assert row["member"] is True
    assert row["refund_asked"] is False
    # Whether it ships, kept once a refund leaves nothing to ship: "Not shipped", not "Withdrawn".
    assert row["ships"] is True

    guest = await _order(database, [("Night Drive", "Download", 1, False)], refund_asked=True)
    row = await _listed(database, guest)
    assert row["summary"] == "Night Drive, Download"
    assert row["member"] is False
    assert row["refund_asked"] is True
    assert row["ships"] is False


async def test_the_list_names_the_oldest_order_waiting_to_ship(
    database: Database, installed: None
) -> None:
    """Paid, to ship and no refund asked: an older order being refunded isn't it."""
    long_ago = timedelta(days=4000)
    await _order(
        database,
        [("Catalyst", "CD", 1, True)],
        paid_ago=long_ago + timedelta(days=2),
        refund_asked=True,
    )
    oldest = await _order(database, [("Catalyst", "CD", 1, True)], paid_ago=long_ago)
    await _order(database, [("Catalyst", "CD", 1, True)], paid_ago=long_ago - timedelta(days=1))
    async with database.sessions() as db:
        found = await service.orders_page(db, view=None, q=None, cursor=None, limit=1)
    waiting = found["oldest_to_ship"]
    assert waiting is not None
    assert waiting["id"] == str(oldest.id)
    assert waiting["number"] == oldest.number
    assert oldest.paid_at is not None
    assert waiting["paid_at"] == oldest.paid_at.isoformat()


async def test_an_order_shows_its_first_product_s_first_picture(
    database: Database, installed: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    product = await _product(database, f"Pictured {uuid.uuid4().hex[:8]}", {"label": "CD"})
    first, second = uuid.uuid4(), uuid.uuid4()
    async with database.sessions() as db:
        variant = (await service._variants_of(db, [product]))[product][0]
        db.add(ProductImage(product_id=product, image_id=second, position=1))
        db.add(ProductImage(product_id=product, image_id=first, position=0))
        await db.commit()

    async def pictures(db: Any, ids: Any) -> dict[uuid.UUID, Any]:
        return {
            each: service.media.Picture(
                id=each,
                url=f"/media/{each}.webp",
                srcset="",
                width=600,
                height=600,
                alt="The cover",
                decorative=False,
            )
            for each in ids
        }

    monkeypatch.setattr(service.media, "pictures", pictures)
    order = await _order(database, [("Pictured", "CD", 1, True)])
    async with database.sessions() as db:
        await db.execute(
            text("UPDATE shop_order_line SET variant_id = :variant WHERE order_id = :order"),
            {"variant": variant.id, "order": order.id},
        )
        await db.commit()
        shown = await service.order_view(db, await service.get_order(db, order.id))
    assert shown["picture"] is not None
    assert shown["picture"]["id"] == str(first)

    bare = await _order(database, [("Gone", "CD", 1, True)])
    async with database.sessions() as db:
        assert (await service.order_view(db, await service.get_order(db, bare.id)))[
            "picture"
        ] is None


async def test_an_order_opens_without_its_picture_while_public_storage_is_off(
    database: Database, installed: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    # CodeRabbit on #222: media answers 503 `media.storage_off` for a picture's address
    # while public storage is off; the order's panel, ship and refund mustn't fail on it.
    product = await _product(database, f"Unstored {uuid.uuid4().hex[:8]}", {"label": "CD"})
    async with database.sessions() as db:
        variant = (await service._variants_of(db, [product]))[product][0]
        db.add(ProductImage(product_id=product, image_id=uuid.uuid4(), position=0))
        await db.commit()

    async def pictures(db: Any, ids: Any) -> dict[uuid.UUID, Any]:
        raise Problem("media.storage_off", 503, "Public storage is off.")

    monkeypatch.setattr(service.media, "pictures", pictures)
    order = await _order(database, [("Unstored", "CD", 1, True)])
    async with database.sessions() as db:
        await db.execute(
            text("UPDATE shop_order_line SET variant_id = :variant WHERE order_id = :order"),
            {"variant": variant.id, "order": order.id},
        )
        await db.commit()
        shown = await service.order_view(db, await service.get_order(db, order.id))
    assert shown["picture"] is None
    assert shown["number"] == order.number

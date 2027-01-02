"""shop's holds and payments' events, on the service (`dev plans/contracts/marketplace.md`
§2 B and §7, decision 0087).

**A real race.** Two checkouts for a painting's last one: the second reads the
variant before the first commits (so its own read says there's one left),
then waits on the first's row, and once the first commits finds it held:
409 `shop.sold_out`. A wait past `LOCK_WAIT` is 503 `shop.busy`.

**Events heard twice and in any order.** payments' completed and refunded
each reach shop as a job of its own, at least once: a payment heard twice is
paid once (one receipt, one `shop.order.paid`), and a refund heard first
settles the payment, then refunds it, with the stock where it should be.
"""

from __future__ import annotations

import asyncio
import hashlib
import uuid
from typing import Any

import pytest
from shop import privacy as shop_privacy
from shop import service
from shop.models import Order, OrderKey, Variant
from sqlalchemy import func, select, update

from kernel import Database, Problem, clock, privacy, proof
from kernel.models import AuditEvent
from kernel.models import Job as JobRow

from .conftest import painting, pending_order

pytestmark = pytest.mark.db


def _lines(variant: uuid.UUID, quantity: int = 1) -> list[dict[str, Any]]:
    return [{"variant_id": str(variant), "quantity": quantity}]


async def _stock(database: Database, variant: uuid.UUID) -> tuple[int | None, int]:
    async with database.sessions() as db:
        row = (
            await db.execute(select(Variant.stock, Variant.held).where(Variant.id == variant))
        ).one()
        return row[0], row[1]


async def _order(database: Database, order_id: uuid.UUID) -> Order:
    async with database.sessions() as db:
        found = await db.scalar(select(Order).where(Order.id == order_id))
        assert found is not None
        return found


async def _jobs(database: Database, name: str, order_id: uuid.UUID) -> int:
    async with database.sessions() as db:
        found = await db.scalar(
            select(func.count()).where(JobRow.name == name, JobRow.payload.contains(str(order_id)))
        )
        return int(found or 0)


async def _audited(database: Database, event: str, order_id: uuid.UUID) -> int:
    async with database.sessions() as db:
        found = await db.scalar(
            select(func.count()).where(
                AuditEvent.action == event, AuditEvent.target_id == str(order_id)
            )
        )
        return int(found or 0)


async def test_the_second_hold_waits_for_the_first_and_finds_it_sold(
    database: Database, installed: None
) -> None:
    variant = await painting(database, stock=1)
    async with database.sessions() as first, database.sessions() as second:
        await service._hold(first, await service._cart(first, _lines(variant)))
        cart = await service._cart(second, _lines(variant))
        assert not cart[0].short  # read before the first commits: one left, it says
        waiting = asyncio.create_task(service._hold(second, cart))
        await asyncio.sleep(0.5)
        assert not waiting.done()  # on the first's row
        await first.commit()
        with pytest.raises(Problem) as refused:
            await waiting
        assert refused.value.code == "shop.sold_out"
        await second.rollback()
    assert await _stock(database, variant) == (1, 1)


async def test_a_hold_that_waits_too_long_is_busy(
    database: Database, installed: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(service, "LOCK_WAIT", "200ms")
    variant = await painting(database, stock=5)
    async with database.sessions() as first, database.sessions() as second:
        await service._hold(first, await service._cart(first, _lines(variant)))
        with pytest.raises(Problem) as refused:
            await service._hold(second, await service._cart(second, _lines(variant)))
        assert (refused.value.code, refused.value.status) == ("shop.busy", 503)
        await second.rollback()
        await first.rollback()
    assert await _stock(database, variant) == (5, 0)


async def test_a_payment_heard_twice_is_paid_once(
    database: Database, installed: None, paid_as: Any
) -> None:
    email = f"twice-{uuid.uuid4().hex[:8]}@example.test"
    paid_as(email)
    variant = await painting(database, stock=3, held=2)
    order = await pending_order(database, variant, quantity=2)
    purpose = f"shop.order:{order.id}"
    for _ in range(2):
        async with database.sessions() as db:
            await service.paid(db, str(order.checkout_id), purpose)
            await db.commit()
    found = await _order(database, order.id)
    assert (found.status, found.fulfilment, found.total) == ("paid", "to_ship", 90500)
    assert (found.email, found.card_last4) == (email, "4242")
    assert await _stock(database, variant) == (1, 0)
    assert await _jobs(database, "probe-delivery.paid", order.id) == 1


async def test_a_refund_heard_before_its_payment_settles_it_then_refunds_it(
    database: Database, installed: None, paid_as: Any
) -> None:
    paid_as(f"early-{uuid.uuid4().hex[:8]}@example.test")
    variant = await painting(database, stock=3, held=1)
    order = await pending_order(database, variant)
    purpose = f"shop.order:{order.id}"
    async with database.sessions() as db:
        await service.refunded(db, str(order.checkout_id), purpose, full=True)
        await db.commit()
    async with database.sessions() as db:
        await service.paid(db, str(order.checkout_id), purpose)  # heard after: nothing
        await db.commit()
    found = await _order(database, order.id)
    assert (found.status, found.fulfilment) == ("refunded", "none")
    assert found.paid_at is not None
    assert found.refunded_at is not None
    assert await _stock(database, variant) == (3, 0)
    assert await _jobs(database, "probe-delivery.paid", order.id) == 1
    assert await _jobs(database, "probe-delivery.refunded", order.id) == 1


async def test_a_lapse_heard_twice_gives_the_hold_back_once(
    database: Database, installed: None
) -> None:
    variant = await painting(database, stock=2, held=2)
    order = await pending_order(database, variant)
    for _ in range(2):
        async with database.sessions() as db:
            await service.lapsed(db, f"shop.order:{order.id}")
            await db.commit()
    assert (await _order(database, order.id)).status == "expired"
    assert await _stock(database, variant) == (2, 1)


async def test_a_part_refunded_in_stripe_changes_nothing_here(
    database: Database, installed: None, paid_as: Any
) -> None:
    paid_as(f"part-{uuid.uuid4().hex[:8]}@example.test")
    variant = await painting(database, stock=3, held=1)
    order = await pending_order(database, variant)
    purpose = f"shop.order:{order.id}"
    async with database.sessions() as db:
        await service.paid(db, str(order.checkout_id), purpose)
        await service.refunded(db, str(order.checkout_id), purpose, full=False)
        await db.commit()
    assert (await _order(database, order.id)).status == "paid"
    assert await _stock(database, variant) == (2, 0)


async def test_another_module_s_purpose_is_none_of_shop_s(
    database: Database, installed: None
) -> None:
    async with database.sessions() as db:
        await service.paid(db, str(uuid.uuid4()), "probe-buyer.order:abc")
        await service.lapsed(db, "shop.order:not-an-id")
        await service.refunded(db, str(uuid.uuid4()), f"shop.order:{uuid.uuid4()}", full=True)
        await db.commit()


async def test_an_erased_guest_s_mailed_links_stop_and_no_one_else_s(
    database: Database, installed: None, paid_as: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """`dev plans/contracts/shop-guest-link.md` §3; only a key's hash is kept."""
    links: dict[str, str] = {}

    async def queued(_db: Any, template: str, to: str, values: dict[str, Any], **_: Any) -> None:
        if template == "shop.receipt":
            links[to] = values["link"].partition("?order=")[2]

    monkeypatch.setattr(service.email, "queue", queued)
    buyers = [f"{who}-{uuid.uuid4().hex[:8]}@example.test" for who in ("erased", "kept")]
    for buyer in buyers:
        paid_as(buyer)
        order = await pending_order(database, await painting(database, stock=3, held=1))
        async with database.sessions() as db:
            await service.paid(db, str(order.checkout_id), f"shop.order:{order.id}")
            await db.commit()
    erased, kept = (links[buyer] for buyer in buyers)
    assert len(erased) >= 32
    async with database.sessions() as db:
        assert (await service.by_key(db, erased))["status"] == "paid"
        stored = set(await db.scalars(select(OrderKey.key_hash)))
        assert {hashlib.sha256(key.encode()).hexdigest() for key in (erased, kept)} <= stored
        assert not {erased, kept} & stored
        await shop_privacy.delete_user_data(db, privacy.Subject(uuid.uuid4(), buyers[0]))
        await db.commit()
    async with database.sessions() as db:
        with pytest.raises(Problem) as gone:
            await service.by_key(db, erased)
        assert (gone.value.code, gone.value.status) == ("shop.order_not_found", 404)
        assert (await service.by_key(db, kept))["status"] == "paid"


async def test_a_mailed_key_never_counts_as_the_browser_s_own(
    database: Database, installed: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A mail goes once its order is paid. Were its key on one still at Stripe,
    it would end nothing and claim none of the hold: the browser's key does both."""

    async def ended(*_: Any) -> bool:
        return True

    monkeypatch.setattr(service.payments, "end", ended)
    own, mailed = uuid.uuid4().hex, uuid.uuid4().hex
    variant = await painting(database, stock=1, held=1)
    order = await pending_order(database, variant)
    async with database.sessions() as db:
        await db.execute(
            update(Order).where(Order.id == order.id).values(view_hash=service._key_hash(own))
        )
        db.add(
            OrderKey(key_hash=service._key_hash(mailed), order_id=order.id, created_at=clock.now())
        )
        await db.commit()
    lines = [{"variant_id": str(variant), "quantity": 1}]
    async with database.sessions() as db:
        assert (await service.by_key(db, mailed))["status"] == "pending"
        assert [line.own for line in await service._cart(db, lines, mailed)] == [0]
        assert [line.own for line in await service._cart(db, lines, own)] == [1]
        assert await service.end_checkout(db, mailed) is False
        await db.commit()
        assert (await service.by_key(db, own))["status"] == "pending"
        assert await db.scalar(select(Variant.held).where(Variant.id == variant)) == 1
        assert await service.end_checkout(db, own) is True
        await db.rollback()


async def test_an_erased_buyer_s_orders_keep_their_amounts_and_lose_who_they_were(
    database: Database, installed: None, paid_as: Any
) -> None:
    email = f"erased-{uuid.uuid4().hex[:8]}@example.test"
    paid_as(email)
    variant = await painting(database, stock=3, held=1)
    order = await pending_order(database, variant)
    async with database.sessions() as db:
        await service.paid(db, str(order.checkout_id), f"shop.order:{order.id}")
        await db.commit()
    subject = privacy.Subject(uuid.uuid4(), email)
    async with database.sessions() as db:
        exported = await shop_privacy.export_user_data(db, subject)
        await shop_privacy.delete_user_data(db, subject)
        await db.commit()
    (mine,) = exported["shop_orders"]
    assert mine["email"] == email
    assert mine["address"]["city"] == "Boston"
    found = await _order(database, order.id)
    assert (found.email, found.name, found.address, found.card_last4) == (None, None, None, None)
    assert found.total == 90500


# --- a buyer's bank (`dev plans/contracts/chargebacks.md` §2, decision 0153) -------------------


async def test_a_dispute_heard_before_its_payment_settles_it_then_holds_it(
    database: Database, installed: None, paid_as: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    paid_as(f"bank-{uuid.uuid4().hex[:8]}@example.test")
    order = await pending_order(database, await painting(database))
    purpose = f"shop.order:{order.id}"
    says = {"held": True}

    async def held(db: Any, checkout_id: str) -> bool:
        assert checkout_id == str(order.checkout_id)
        return says["held"]

    monkeypatch.setattr(service.payments, "held", held)
    for _ in range(2):
        async with database.sessions() as db:
            await service.held(db, str(order.checkout_id), purpose)
            await db.commit()
    found = await _order(database, order.id)
    assert found.status == "paid"
    assert found.held_at is not None
    # Held still is said again: the bank may have decided since (decision 0164).
    assert await _jobs(database, "probe-delivery.held", order.id) == 2
    assert await _audited(database, "shop.order.held", order.id) == 1
    # What payments says now stands, whichever notice's job runs last.
    says["held"] = False
    async with database.sessions() as db:
        await service.held(db, str(order.checkout_id), purpose)
        await db.commit()
    assert (await _order(database, order.id)).held_at is None
    assert await _jobs(database, "probe-delivery.held", order.id) == 3


async def test_another_module_s_dispute_is_none_of_shop_s(
    database: Database, installed: None
) -> None:
    async with database.sessions() as db:
        await service.held(db, str(uuid.uuid4()), "probe-buyer.order:abc")
        await service.held(db, str(uuid.uuid4()), "shop.order:not-an-id")
        await service.held(db, str(uuid.uuid4()), f"shop.order:{uuid.uuid4()}")
        await db.commit()


# --- the proof of a sale (hook 16) -----------------------------------------------------------


async def test_the_proof_of_an_order_is_what_was_bought_and_where_it_went(
    database: Database, installed: None, paid_as: Any
) -> None:
    from shop.proof import PROOF

    buyer = f"proof-{uuid.uuid4().hex[:8]}@example.test"
    paid_as(buyer)
    order = await pending_order(database, await painting(database, stock=3, held=2), quantity=2)
    purpose = f"shop.order:{order.id}"
    async with database.sessions() as db:
        assert await PROOF(db, purpose) is None  # nothing was sold yet
        await service.paid(db, str(order.checkout_id), purpose)
        await db.commit()
        paid = await PROOF(db, purpose)
        assert paid is not None
        assert paid.sold == ("2 x Original, Canvas",)
        assert paid.gaps == ("The parcel hasn't been sent",)
        number = await db.scalar(select(Order.number).where(Order.id == order.id))
        # The email is only queued here: whether it went isn't shop's to say to a bank.
        assert [each.words for each in paid.delivered] == [
            f"Order {number} paid",
            "The receipt was queued to be emailed",
        ]
        assert paid.buyer == proof.Buyer(None, buyer)
        assert paid.address == {"line1": "1 Harbour Street", "city": "Boston", "country": "US"}
        assert paid.link == f"/admin/shop/orders/{order.id}"
        await service.ship(db, order.id, "USPS 9400", by=None)  # type: ignore[arg-type]
        sent = await PROOF(db, purpose)
        assert sent is not None
        assert (sent.tracking, sent.delivered[-1].words) == ("USPS 9400", "The parcel was sent")
        assert sent.shipped_at == sent.delivered[-1].at
        assert await PROOF(db, "licensing.sale:1") is None
        await db.rollback()

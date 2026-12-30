"""A product's versions and the trash (`shop.revisions`, hook 15, decision 0134):
a version brought back with its prices but never its stock, what stays when it
can't come, a variant orders name, and a deleted product back as it was, a draft
with the stock it had."""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from datetime import timedelta
from typing import Any

import pytest
from shop import service
from shop.models import Product, Variant
from sqlalchemy import select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from harness import probe_delivery
from kernel import Database, Problem, clock, revisions, storage, taxonomy
from kernel.models import Revision, Trash

from ..conftest import make_image, make_person, unique
from .conftest import pending_order

pytestmark = [pytest.mark.db, pytest.mark.usefixtures("installed")]

TYPE = service.CONTENT_TYPE
FILE = "probe-delivery.file"
#: Each term `_term` made, by its slug.
TERMS: dict[str, uuid.UUID] = {}


@pytest.fixture(autouse=True)
def addresses(monkeypatch: pytest.MonkeyPatch) -> None:
    """The media library's files have addresses, as on a site with storage."""
    monkeypatch.setattr(storage, "public_url", lambda key: f"https://files.shop.test/{key}")


@pytest.fixture
def later(monkeypatch: pytest.MonkeyPatch) -> Any:
    """`later(minutes)`: the clock that much on, past the ten minutes that make
    one person's saves one version."""
    ahead = timedelta(0)
    real = clock.now

    def move(minutes: float) -> None:
        nonlocal ahead
        ahead += timedelta(minutes=minutes)

    monkeypatch.setattr(clock, "now", lambda: real() + ahead)
    return move


@pytest.fixture
def files() -> Iterator[Any]:
    """`files(title)`: a file a variant can deliver, or a product be about; gone after the test."""
    made: list[uuid.UUID] = []

    def make(title: str) -> dict[str, str]:
        ident = uuid.uuid4()
        made.append(ident)
        probe_delivery.FILES[ident] = title
        return {"type": FILE, "id": str(ident)}

    yield make
    for each in made:
        probe_delivery.FILES.pop(each, None)


def _lose(thing: dict[str, str]) -> None:
    probe_delivery.FILES.pop(uuid.UUID(thing["id"]))


def _cd(**fields: Any) -> dict[str, Any]:
    return {"label": "CD", "price": 1500, "stock": 10, **fields}


async def _new(db: AsyncSession, by: uuid.UUID, **fields: Any) -> Product:
    product = await service.create(
        db, {"title": "Night Drive", "slug": unique("night"), "variants": [_cd()], **fields}, by=by
    )
    await db.commit()
    return product


async def _save(db: AsyncSession, product: Product, by: uuid.UUID, **fields: Any) -> Product:
    now = await service.get(db, product.id)
    saved = await service.change(db, now.id, now.version, fields, by=by)
    await db.commit()
    return saved


async def _variants(db: AsyncSession, product: Product) -> list[Variant]:
    return (await service.variants_of(db, [product.id]))[product.id]


def _sent(row: Variant, **fields: Any) -> dict[str, Any]:
    """A variant as the editor sends it back, with `fields` changed."""
    return {
        "id": str(row.id),
        "label": row.label,
        "price": row.price,
        "stock": row.stock,
        "preorder": row.preorder,
        "ships": row.ships,
        "delivers": row.delivers,
        **fields,
    }


async def _version(db: AsyncSession, product: Product, number: int) -> uuid.UUID:
    found = await db.scalar(
        select(Revision.id).where(
            Revision.type == TYPE, Revision.thing_id == product.id, Revision.number == number
        )
    )
    assert found is not None
    return found


async def _bring_back(
    db: AsyncSession, by: uuid.UUID, product: Product, number: int
) -> tuple[Product, list[str]]:
    now = await service.get(db, product.id)
    restored = await revisions.bring_back(
        db, by, await _version(db, product, number), version=now.version
    )
    await db.commit()
    back = await service.get(db, product.id)
    assert restored.version == back.version
    return back, list(restored.left_out)


async def _delete(db: AsyncSession, by: uuid.UUID, product: Product) -> uuid.UUID:
    """Deletes the product, and gives its row in the trash."""
    await service.remove(db, product.id, by=by)
    await db.commit()
    found = await db.scalar(
        select(Trash.id).where(Trash.type == TYPE, Trash.thing_id == product.id)
    )
    assert found is not None
    return found


async def _restore(
    db: AsyncSession, by: uuid.UUID, trash_id: uuid.UUID
) -> tuple[Product, list[str]]:
    row, _, restored = await revisions.restore(db, by, trash_id)
    await db.commit()
    return await service.get(db, row.thing_id), list(restored.left_out)


async def _uses(db: AsyncSession, product: Product) -> set[uuid.UUID]:
    found = await db.scalars(
        text("SELECT image_id FROM media_use WHERE owner = :owner"),
        {"owner": service.owner(product.id)},
    )
    return set(found)


async def _term(db: AsyncSession, by: uuid.UUID, vocabulary: str, label: str) -> str:
    """A category or tag of the test's own, committed: its slug."""
    found = taxonomy.vocabulary(vocabulary)
    assert found is not None
    slug = unique("t")
    term = await taxonomy.create(
        db, found, slug=slug, label=label, parent_id=None, position=0, actor=by
    )
    await db.commit()
    TERMS[slug] = term.id
    return slug


async def _drop_term(db: AsyncSession, by: uuid.UUID, slug: str) -> None:
    await taxonomy.remove(db, TERMS[slug], actor=by)
    await db.commit()


# --- a version -------------------------------------------------------------------------------


async def test_a_version_shows_what_changed_and_comes_back_with_todays_stock(
    db: AsyncSession, later: Any, files: Any
) -> None:
    ana = await make_person(db)
    cds = await _term(db, ana, "shop_category", "CDs")
    signed = await _term(db, ana, "shop_tag", "Signed")
    front, back_cover = await make_image(db, "Front"), await make_image(db, "Back")
    release, bonus = files("Night Drive, the release"), files("Bonus tracks")
    product = await _new(
        db,
        ana,
        line="300 pressed",
        description="The first pressing.",
        category=cds,
        tags=[signed],
        images=[str(front), str(back_cover)],
        about=release,
        variants=[_cd(delivers=[bonus]), _cd(label="Download", price=900, stock=None, ships=False)],
    )
    old = product.slug
    cd, download = await _variants(db, product)
    later(11)
    new = unique("again")
    await _save(
        db,
        product,
        ana,
        title="Night Drive, again",
        slug=new,
        line="",
        description="",
        category=None,
        tags=[],
        images=[str(back_cover)],
        about=None,
        variants=[
            _sent(download, price=1000),
            _sent(cd, price=2000, preorder=True, delivers=[], stock=4),
        ],
    )

    _, changes, _ = await revisions.shown(db, ana, await _version(db, product, 1))
    assert [(each.label, each.then, each.now) for each in changes] == [
        ("Title", "Night Drive", "Night Drive, again"),
        ("One line", "300 pressed", ""),
        ("Description", "The first pressing.", ""),
        (
            "Variants",
            "CD at $15.00, ships, delivers Bonus tracks\nDownload at $9.00, nothing ships",
            "Download at $10.00, nothing ships\nCD at $20.00, pre-order, ships",
        ),
        ("Address", service.path_of(old), service.path_of(new)),
        ("Category", "CDs", ""),
        ("Tags", "Signed", ""),
        ("Pictures", "Front (cd.png)\nBack (cd.png)", "Back (cd.png)"),
        ("About", "Night Drive, the release", ""),
    ]

    back, left = await _bring_back(db, ana, product, 1)
    assert left == []
    assert (back.title, back.slug, back.line, back.description_md) == (
        "Night Drive",
        old,
        "300 pressed",
        "The first pressing.",
    )
    assert (back.about_type, str(back.about_id)) == (release["type"], release["id"])
    category, tags = (await service.terms_of(db, [back.id]))[back.id]
    assert (category, tags) == (
        {"slug": cds, "label": "CDs"},
        [{"slug": signed, "label": "Signed"}],
    )
    assert (await service.image_ids(db, [back.id]))[back.id] == [front, back_cover]
    assert await _uses(db, back) == {front, back_cover}
    assert [
        (row.id, row.price, row.stock, row.preorder, row.delivers)
        for row in await _variants(db, back)
    ] == [
        (cd.id, 1500, 4, False, [bonus]),
        (download.id, 900, None, False, []),
    ]


async def test_a_stock_alone_changed_makes_no_version(db: AsyncSession, later: Any) -> None:
    ana = await make_person(db)
    product = await _new(db, ana)
    (cd,) = await _variants(db, product)
    later(11)
    await _save(db, product, ana, variants=[_sent(cd, stock=3)])
    kept = await db.scalars(select(Revision.number).where(Revision.thing_id == product.id))
    assert list(kept) == [1]


async def test_what_cant_come_stays_as_it_is_and_is_named(
    db: AsyncSession, later: Any, files: Any
) -> None:
    ana = await make_person(db)
    cds = await _term(db, ana, "shop_category", "CDs")
    vinyl = await _term(db, ana, "shop_category", "Vinyl")
    signed = await _term(db, ana, "shop_tag", "Signed")
    rare = await _term(db, ana, "shop_tag", "Rare")
    front, side = await make_image(db, "Front"), await make_image(db, "Side")
    release, bonus = files("The release"), files("Bonus tracks")
    product = await _new(
        db,
        ana,
        category=cds,
        tags=[signed, rare],
        images=[str(front), str(side)],
        about=release,
        variants=[_cd(delivers=[bonus])],
    )
    old = product.slug
    (cd,) = await _variants(db, product)
    later(11)
    now, other = unique("now"), files("Another release")
    await _save(
        db,
        product,
        ana,
        slug=now,
        category=vinyl,
        tags=[],
        images=[str(side)],
        about=other,
        variants=[_sent(cd, delivers=[], price=2000)],
    )
    await _new(db, ana, slug=old)
    await _drop_term(db, ana, cds)
    await _drop_term(db, ana, rare)
    await db.execute(text("DELETE FROM media_image WHERE id = :id"), {"id": front})
    await db.commit()
    _lose(release)
    _lose(bonus)

    _, changes, _ = await revisions.shown(db, ana, await _version(db, product, 1))
    then = {each.label: each.then for each in changes}
    assert (then["Category"], then["Tags"], then["Pictures"], then["About"]) == (
        "A deleted category",
        "Signed\nA deleted tag",
        "A deleted picture\nSide (cd.png)",
        "something deleted since",
    )
    assert then["Variants"] == "CD at $15.00, ships, delivers something deleted since"

    back, left = await _bring_back(db, ana, product, 1)
    assert left == [
        f"the address {service.path_of(old)}",
        "the category",
        "a tag",
        "a picture",
        "what it's about",
        "something CD delivered",
    ]
    assert (back.slug, str(back.about_id)) == (now, other["id"])
    category, tags = (await service.terms_of(db, [back.id]))[back.id]
    assert (category, [tag["slug"] for tag in tags]) == (
        {"slug": vinyl, "label": "Vinyl"},
        [signed],
    )
    assert (await service.image_ids(db, [back.id]))[back.id] == [side]
    (row,) = await _variants(db, back)
    assert (row.price, row.stock, row.delivers) == (1500, 10, [])


async def test_a_variant_taken_off_comes_back_with_no_stock_and_one_sold_stays(
    db: AsyncSession, database: Database, later: Any
) -> None:
    ana = await make_person(db)
    product = await _new(db, ana, variants=[_cd(), _cd(label="Cassette", price=800, stock=5)])
    cd, cassette = await _variants(db, product)
    later(11)
    await _save(
        db,
        product,
        ana,
        variants=[_sent(cd), _cd(label="Vinyl", price=3000), _cd(label="Shirt", price=2500)],
    )
    _, vinyl, _ = await _variants(db, product)
    await pending_order(database, vinyl.id, held=False)

    back, left = await _bring_back(db, ana, product, 1)
    assert left == [
        "the stock of Cassette, which is 0 until you set it",
        "taking off Vinyl, which orders name",
    ]
    assert [(row.id, row.label, row.stock) for row in await _variants(db, back)] == [
        (cd.id, "CD", 10),
        (cassette.id, "Cassette", 0),
        (vinyl.id, "Vinyl", 10),
    ]


async def test_an_order_paid_since_keeps_the_stock_it_took(db: AsyncSession, later: Any) -> None:
    ana = await make_person(db)
    product = await _new(db, ana)
    (cd,) = await _variants(db, product)
    later(11)
    await _save(db, product, ana, variants=[_sent(cd, price=2000)])
    await db.execute(update(Variant).where(Variant.id == cd.id).values(stock=1, held=1))
    await db.commit()
    back, left = await _bring_back(db, ana, product, 1)
    (row,) = await _variants(db, back)
    assert (row.price, row.stock, row.held, left) == (1500, 1, 1, [])


async def test_only_staff_who_manage_products_see_or_bring_back_one(db: AsyncSession) -> None:
    ana, member = await make_person(db), await make_person(db, "member")
    product = await _new(db, ana)
    version = await _version(db, product, 1)
    for ask in (
        revisions.shown(db, member, version),
        revisions.bring_back(db, member, version, version=product.version),
    ):
        with pytest.raises(Problem) as refused:
            await ask
        assert refused.value.status == 403


# --- the trash -------------------------------------------------------------------------------


async def test_a_deleted_product_comes_back_as_it_was_a_draft(db: AsyncSession, files: Any) -> None:
    ana = await make_person(db)
    cds = await _term(db, ana, "shop_category", "CDs")
    signed = await _term(db, ana, "shop_tag", "Signed")
    front, back_cover = await make_image(db, "Front"), await make_image(db, "Back")
    product = await _new(
        db,
        ana,
        line="300 pressed",
        description="The **first** pressing.",
        category=cds,
        tags=[signed],
        images=[str(front), str(back_cover)],
        about=files("The release"),
        variants=[
            _cd(stock=7, preorder=True, delivers=[files("Bonus tracks")]),
            _cd(label="Download", price=900, stock=None, ships=False),
        ],
    )
    await service.publish(db, product.id, None, by=ana)
    await db.commit()
    was = await service.admin_view(db, product)
    html = product.description_html
    trashed = await _delete(db, ana, product)
    assert await service.live(db, was["slug"]) is None
    assert await _uses(db, product) == {front, back_cover}, "the library keeps them meanwhile"

    back, left = await _restore(db, ana, trashed)
    assert left == []
    now = await service.admin_view(db, back)
    moved = {"status", "version", "updated_at"}
    assert {key: now[key] for key in now if key not in moved} == {
        key: was[key] for key in was if key not in moved
    }
    assert (now["status"], now["version"], back.description_html) == (
        "draft",
        was["version"] + 1,
        html,
    )
    assert await _uses(db, back) == {front, back_cover}


async def test_a_restored_product_takes_the_next_address_and_goes_without_what_left(
    db: AsyncSession, files: Any
) -> None:
    ana = await make_person(db)
    cds = await _term(db, ana, "shop_category", "CDs")
    signed = await _term(db, ana, "shop_tag", "Signed")
    front, release = await make_image(db, "Front"), files("The release")
    one, two = files("One"), files("Two")
    product = await _new(
        db,
        ana,
        category=cds,
        tags=[signed],
        images=[str(front)],
        about=release,
        variants=[_cd(delivers=[one, two])],
    )
    old = product.slug
    trashed = await _delete(db, ana, product)
    await _new(db, ana, slug=old)
    await _drop_term(db, ana, cds)
    await _drop_term(db, ana, signed)
    await db.execute(text("DELETE FROM media_use WHERE image_id = :id"), {"id": front})
    await db.execute(text("DELETE FROM media_image WHERE id = :id"), {"id": front})
    await db.commit()
    for each in (release, one, two):
        _lose(each)

    back, left = await _restore(db, ana, trashed)
    assert back.slug == f"{old}-2"
    assert left == [
        f"the address {service.path_of(old)}",
        "the category",
        "a tag",
        "a picture",
        "what it's about",
        "2 things CD delivered",
    ]
    assert (back.about_id, (await service.terms_of(db, [back.id]))[back.id]) == (None, (None, []))
    (row,) = await _variants(db, back)
    assert (row.stock, row.delivers) == (10, [])


async def test_a_product_orders_name_never_reaches_the_trash(
    db: AsyncSession, database: Database
) -> None:
    ana = await make_person(db)
    product = await _new(db, ana)
    (cd,) = await _variants(db, product)
    await pending_order(database, cd.id, held=False)
    with pytest.raises(Problem) as refused:
        await service.remove(db, product.id, by=ana)
    assert refused.value.code == "shop.in_use"
    await db.commit()
    assert await db.scalar(select(Trash.id).where(Trash.thing_id == product.id)) is None


async def test_let_go_its_pictures_are_free(db: AsyncSession) -> None:
    ana = await make_person(db)
    product = await _new(db, ana, images=[str(await make_image(db, "Front"))])
    trashed = await _delete(db, ana, product)
    await revisions.delete_forever(db, ana, trashed)
    await db.commit()
    assert await _uses(db, product) == set()

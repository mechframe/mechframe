"""shop's bodies and answers (`dev plans/contracts/marketplace.md` §2 B, decision 0087).

shop has no settings: what an owner sets is its products and its shipping
rates, on their own pages, and where its pages are is the site's code's
(`Options`). Money is integer minor units of payments' currency.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from kernel import Answer, Id, When
from shop.models import (
    MAX_AMOUNT,
    MAX_DELIVERS,
    MAX_LABEL,
    MAX_LINE,
    MAX_QUANTITY,
    MAX_SLUG,
    MAX_STOCK,
    MAX_TITLE,
    MAX_TRACKING,
)

UUID_PATTERN = r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$"
#: Another module's type of thing (hook 11): `<module id>.<name>`.
TYPE_PATTERN = r"^[a-z][a-z0-9-]*\.[a-z][a-z0-9_]*$"
SLUG_PATTERN = r"^[a-z0-9]+(-[a-z0-9]+)*$"
TERM_PATTERN = r"^[a-z0-9]+(-[a-z0-9]+)*$"
COUNTRY_PATTERN = r"^[A-Z]{2}$"
#: An order's key, as checkout answers it and Stripe's addresses carry it.
KEY_PATTERN = r"^[A-Za-z0-9_-]{16,64}$"
MAX_DESCRIPTION_SENT = 20_000
MAX_TAGS = 20
MAX_IMAGES = 20
MAX_VARIANTS = 50
MAX_LINES = 25
MAX_RATES = 10
#: Stripe shows at most 5 shipping rates on its page: so does a country here.
MAX_RATES_A_COUNTRY = 5

Status = Literal["pending", "paid", "expired", "refunded"]
Fulfilment = Literal["none", "to_ship", "shipped"]
View = Literal["to_ship", "shipped", "digital", "refunded"]


class _Body(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")


# --- what's sent ---------------------------------------------------------------------------


class ThingIn(_Body):
    """Another module's thing, as `kernel.refs` names it."""

    type: str = Field(pattern=TYPE_PATTERN, max_length=80)
    id: str = Field(pattern=UUID_PATTERN)


class VariantIn(_Body):
    """A variant as the editor sends it: with its `id` to keep one, without for a new one."""

    id: str | None = Field(default=None, pattern=UUID_PATTERN)
    label: str = Field(min_length=1, max_length=MAX_LABEL)
    price: int = Field(ge=1, le=MAX_AMOUNT)
    #: Null for no limit.
    stock: int | None = Field(default=None, ge=0, le=MAX_STOCK)
    preorder: bool = False
    ships: bool = True
    delivers: list[ThingIn] = Field(default_factory=list, max_length=MAX_DELIVERS)


class NewProduct(_Body):
    title: str = Field(min_length=1, max_length=MAX_TITLE)
    #: Left out, it's made from the title.
    slug: str | None = Field(default=None, max_length=MAX_SLUG, pattern=SLUG_PATTERN)
    line: str = Field(default="", max_length=MAX_LINE)
    #: Markdown.
    description: str = Field(default="", max_length=MAX_DESCRIPTION_SENT)
    category: str | None = Field(default=None, max_length=80, pattern=TERM_PATTERN)
    tags: list[str] = Field(default_factory=list, max_length=MAX_TAGS)
    images: list[str] = Field(default_factory=list, max_length=MAX_IMAGES)
    about: ThingIn | None = None
    variants: list[VariantIn] = Field(min_length=1, max_length=MAX_VARIANTS)


class ProductChange(_Body):
    """The fields sent change; `version` is the one the editor read."""

    version: int = Field(ge=1)
    title: str | None = Field(default=None, min_length=1, max_length=MAX_TITLE)
    slug: str | None = Field(default=None, max_length=MAX_SLUG, pattern=SLUG_PATTERN)
    line: str | None = Field(default=None, max_length=MAX_LINE)
    description: str | None = Field(default=None, max_length=MAX_DESCRIPTION_SENT)
    category: str | None = Field(default=None, max_length=80, pattern=TERM_PATTERN)
    tags: list[str] | None = Field(default=None, max_length=MAX_TAGS)
    images: list[str] | None = Field(default=None, max_length=MAX_IMAGES)
    about: ThingIn | None = None
    variants: list[VariantIn] | None = Field(default=None, min_length=1, max_length=MAX_VARIANTS)

    @model_validator(mode="after")
    def _null_clears_only_about_and_category(self) -> ProductChange:
        """A field left out keeps its value; `null` clears `about` and `category`
        and is refused for any other field, which has nothing to clear to."""
        for name in KEPT_UNLESS_SENT:
            if name in self.model_fields_set and getattr(self, name) is None:
                raise ValueError(f"{name} can't be null: leave it out to keep it.")
        return self


#: ProductChange's fields that `null` can't clear.
KEPT_UNLESS_SENT = ("title", "slug", "line", "description", "tags", "images", "variants")


class PublishProduct(_Body):
    """Publish now, or at `at`, a time with its zone still to come."""

    at: str | None = Field(default=None, max_length=40)


class RateIn(_Body):
    label: str = Field(min_length=1, max_length=MAX_LABEL)
    amount: int = Field(ge=0, le=MAX_AMOUNT)
    countries: list[str] = Field(min_length=1, max_length=250)
    min_days: int = Field(ge=1, le=90)
    max_days: int = Field(ge=1, le=90)


class RatesIn(_Body):
    """Every rate, in order: what's saved replaces what was, if the list is still at
    `version` (the one read)."""

    version: str = Field(min_length=1, max_length=64)
    rates: list[RateIn] = Field(max_length=MAX_RATES)


class LineIn(_Body):
    variant_id: str = Field(pattern=UUID_PATTERN)
    quantity: int = Field(ge=1, le=MAX_QUANTITY)


class QuoteIn(_Body):
    lines: list[LineIn] = Field(min_length=1, max_length=MAX_LINES)
    #: Where it ships, once the cart has asked ("Ships to").
    country: str | None = Field(default=None, pattern=COUNTRY_PATTERN)
    #: The key of this browser's last checkout: while that order is pending,
    #: what it holds counts as the buyer's own, and a checkout ends it first.
    replaces: str | None = Field(default=None, pattern=KEY_PATTERN)


class CheckoutIn(QuoteIn):
    pass


class EndIn(_Body):
    #: The order's key, from Stripe's Back link (`<path>/cart?back=<key>`).
    key: str = Field(pattern=KEY_PATTERN)


class ProductPreviewIn(_Body):
    #: Markdown, saved or not.
    description: str = Field(max_length=MAX_DESCRIPTION_SENT)


class ShipIn(_Body):
    tracking: str = Field(default="", max_length=MAX_TRACKING)


# --- the public's answers --------------------------------------------------------------------


class ShopStatus(Answer):
    """Whether anyone can check out (payments is connected and open), in which currency."""

    open: bool
    currency: str
    #: Where the site's shop pages are: `/shop`, or the site's own.
    path: str


class Term(Answer):
    slug: str
    label: str


class ProductPicture(Answer):
    id: Id
    url: str
    srcset: str
    width: int
    height: int
    #: Empty for decoration; null while nobody has written any.
    alt: str | None


class About(Answer):
    """The thing a product is about, as `kernel.refs` finds it."""

    type: str
    id: Id
    title: str
    line: str
    image: str | None
    #: Its page on the site, when it has one the public may see.
    path: str | None


class VariantShown(Answer):
    id: Id
    label: str
    price: int
    #: How many can be bought now; null for no limit.
    available: int | None
    preorder: bool
    ships: bool
    sold_out: bool


class ProductCard(Answer):
    id: Id
    slug: str
    title: str
    line: str
    #: Its page: <the shop's path>/product/<slug>.
    path: str
    #: Its cheapest variant's price.
    price: int
    #: Some variant costs more than `price`: a card says "From".
    price_varies: bool
    currency: str
    picture: ProductPicture | None
    category: Term | None
    tags: list[Term]
    #: Every variant sold out.
    sold_out: bool
    preorder: bool
    #: When the product last changed.
    updated_at: When


class ProductPage(Answer):
    items: list[ProductCard]
    next_cursor: str | None


class CategoryList(Answer):
    """The categories with a live product, in the order staff set."""

    items: list[Term]


class LiveProduct(ProductCard):
    """A live product as its page draws it."""

    description_html: str
    pictures: list[ProductPicture]
    variants: list[VariantShown]
    about: About | None


class RateShown(Answer):
    id: Id
    label: str
    amount: int
    countries: list[str]
    min_days: int
    max_days: int


class QuoteLine(Answer):
    variant_id: Id
    product_id: Id | None
    title: str
    variant_label: str
    path: str | None
    picture: ProductPicture | None
    #: Today's price; 0 for one that's gone.
    unit_price: int
    quantity: int
    available: int | None
    ships: bool
    #: Unpublished or deleted: it can't be bought.
    gone: bool
    #: More asked than there is: `available` says how many.
    short: bool
    #: How many of it other people's open checkouts hold now, back within half
    #: an hour if they don't pay; 0 when its stock has no limit.
    held: int


class Quote(Answer):
    lines: list[QuoteLine]
    currency: str
    subtotal: int
    #: Whether anything in it ships, so Stripe asks for an address.
    ships: bool
    #: Where it can ship; empty when nothing ships.
    countries: list[str]
    #: Whether the cart must ask where it ships first: the rates' regions differ.
    ask_country: bool
    #: The rates for `country`, or for every country when there's one region.
    rates: list[RateShown]
    #: Every line can be bought as asked, and it can ship where it must.
    ready: bool


class CheckoutStarted(Answer):
    """Where to send the buyer: Stripe's page."""

    url: str
    #: The order's key: the browser keeps it until the buyer is back, and sends
    #: it as `replaces` with the next quote and checkout.
    key: str


class OrderLineShown(Answer):
    id: Id
    title: str
    variant_label: str
    unit_price: int
    quantity: int
    ships: bool


class OrderShown(Answer):
    """An order as its buyer sees it."""

    id: Id
    number: int
    status: Status
    fulfilment: Fulfilment
    currency: str
    subtotal: int | None
    shipping: int | None
    tax: int | None
    total: int | None
    lines: list[OrderLineShown]
    tracking: str | None
    #: The buyer's bank has the payment, so what's bought waits. While `lost` is
    #: false it's still deciding.
    held: bool
    #: It's held, and the bank gave the buyer the money back: nothing is waited for.
    lost: bool
    created_at: When
    paid_at: When | None
    shipped_at: When | None


class MyOrders(Answer):
    items: list[OrderShown]
    next_cursor: str | None


# --- the admin's answers ---------------------------------------------------------------------


class AdminVariant(Answer):
    id: Id
    label: str
    price: int
    stock: int | None
    held: int
    preorder: bool
    ships: bool
    delivers: list[About]
    #: Sold in orders kept: it can't be taken off the product, only set to 0.
    sold: bool


class AdminProductRow(Answer):
    id: Id
    title: str
    slug: str
    status: Literal["draft", "scheduled", "published"]
    publish_at: When | None
    published_at: When | None
    price: int
    #: Every variant's stock less what's held; null when one has no limit.
    available: int | None
    #: Every variant's stock; null when one has no limit.
    stock: int | None
    variants: int
    #: A variant ships.
    ships: bool
    #: A variant is sold before it's out.
    preorder: bool
    #: Who sees it to its buyer: `shop` when it ships, then each module whose things it delivers.
    handled_by: list[str]
    category: Term | None
    picture: ProductPicture | None
    path: str
    updated_at: When


class AdminProductList(Answer):
    items: list[AdminProductRow]
    next_cursor: str | None


class AdminProduct(Answer):
    id: Id
    version: int
    title: str
    slug: str
    line: str
    description: str
    status: Literal["draft", "scheduled", "published"]
    publish_at: When | None
    published_at: When | None
    category: Term | None
    tags: list[Term]
    pictures: list[ProductPicture]
    about: About | None
    variants: list[AdminVariant]
    path: str
    #: Orders name it: it can be unpublished, not deleted.
    sold: bool
    created_at: When
    updated_at: When


class ProductPreview(Answer):
    """The HTML a product's page would draw for a description."""

    html: str


class ThingType(Answer):
    type: str
    label: str


class ThingTypes(Answer):
    items: list[ThingType]


class ThingPicked(Answer):
    type: str
    id: Id
    title: str
    line: str
    image: str | None
    live: bool


class ThingPage(Answer):
    items: list[ThingPicked]
    next_cursor: str | None


class Rates(Answer):
    items: list[RateShown]
    #: The list's version, sent back with a save.
    version: str


class AdminOrderRow(Answer):
    id: Id
    number: int
    status: Status
    fulfilment: Fulfilment
    name: str | None
    email: str | None
    items: int
    #: Its items in words: each line's title and variant, its quantity first when more than one.
    summary: str
    #: Whether a line ships, kept after a refund leaves nothing to ship.
    ships: bool
    #: Bought signed in, not as a guest.
    member: bool
    #: Staff asked payments to refund it; it turns refunded once Stripe says so.
    refund_asked: bool
    #: The buyer's bank has the payment back: it doesn't ship meanwhile.
    held: bool
    #: It's held, and the bank decided: the money is the buyer's.
    lost: bool
    total: int | None
    currency: str
    live: bool
    created_at: When
    paid_at: When | None


class OrderWaiting(Answer):
    """The order that has waited longest to ship."""

    id: Id
    number: int
    paid_at: When | None


class OrderCounts(Answer):
    to_ship: int
    shipped: int
    digital: int
    refunded: int


class AdminOrderList(Answer):
    items: list[AdminOrderRow]
    next_cursor: str | None
    counts: OrderCounts
    #: The order that has waited longest to ship, whatever the view; null when none waits.
    oldest_to_ship: OrderWaiting | None


class AdminOrderLine(Answer):
    id: Id
    variant_id: Id | None
    product_id: Id | None
    title: str
    variant_label: str
    unit_price: int
    quantity: int
    ships: bool
    delivers: list[ThingIn]


class AdminOrder(Answer):
    id: Id
    number: int
    status: Status
    fulfilment: Fulfilment
    name: str | None
    email: str | None
    address: dict[str, str | None] | None
    rate_label: str | None
    card_last4: str | None
    country: str | None
    live: bool
    currency: str
    subtotal: int | None
    shipping: int | None
    tax: int | None
    total: int | None
    tracking: str | None
    #: Its first product's first picture, while the product and the picture last.
    picture: ProductPicture | None
    lines: list[AdminOrderLine]
    #: The account it was bought from, when it was signed in.
    user_id: Id | None
    created_at: When
    paid_at: When | None
    receipt_at: When | None
    shipped_at: When | None
    refunded_at: When | None
    #: When staff asked payments to refund it; until payments' event, it isn't shipped.
    refund_asked_at: When | None
    #: Since when the buyer's bank has had the payment back; null when it hasn't.
    held_at: When | None
    #: It's held, and the bank decided: the money is the buyer's.
    lost: bool
    #: Refund is offered: paid, not shipped, not held, and no refund asked yet.
    refundable: bool


class OrdersExport(Answer):
    """The orders as CSV, for the browser to save as `filename`."""

    filename: str
    csv: str
